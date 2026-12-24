"""Offline structural and policy-contract tests; AWS IAM simulator is separate."""
import copy
import fnmatch
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "security/iam"), str(ROOT / "scripts/validation")]
import gate03_policy as p
import gate03_check as g
from core.identity import assert_role_session, assert_region, role_matches

ACCOUNT = "123456789012"
REGION = "us-east-1"
REVIEWER = f"arn:aws:iam::{ACCOUNT}:role/security/reviewer"
OPERATOR = f"arn:aws:iam::{ACCOUNT}:role/admin/operator"
MODEL = "approved.test-v1:0"


def configuration(model=MODEL, temporary=True):
    return p.compile_config(ACCOUNT, REGION, "heph-dev", REVIEWER, model,
                            OPERATOR if temporary else None,
                            "2027-01-01T00:00:00Z" if temporary else None)


def matches(pattern, candidate):
    patterns = pattern if isinstance(pattern, list) else [pattern]
    return any(fnmatch.fnmatchcase(candidate, x) for x in patterns)


def decision(document, action, resource, context):
    """Evaluator for *this contract's* tiny subset, NOT a general IAM engine."""
    effects = []
    for stmt in document["Statement"]:
        if "Action" in stmt and not matches(stmt["Action"], action):
            continue
        if "NotAction" in stmt and matches(stmt["NotAction"], action):
            continue
        if "Resource" in stmt and not matches(stmt["Resource"], resource):
            continue
        if "NotResource" in stmt and matches(stmt["NotResource"], resource):
            continue
        condition_ok = True
        for op, items in stmt.get("Condition", {}).items():
            for key, expected in items.items():
                expected = expected if isinstance(expected, list) else [expected]
                equal = context.get(key) in expected
                if op == "StringEquals":
                    condition_ok &= equal
                elif op == "StringNotEquals":
                    condition_ok &= not equal
                else:
                    raise AssertionError(f"unsupported test condition: {op}")
        if condition_ok:
            effects.append(stmt["Effect"])
    if "Deny" in effects:
        return "explicitDeny"
    return "allowed" if "Allow" in effects else "implicitDeny"


class Gate03Tests(unittest.TestCase):
    def test_all_matrix_cases_model_on_and_off(self):
        for config in (configuration(), configuration(model=None)):
            for role, action, resource, allowed, ctx in g.matrix(config):
                with self.subTest(role=role, action=action, resource=resource, context=ctx):
                    context = {"aws:RequestedRegion": ctx.get("region", REGION),
                               "s3:ResourceAccount": ctx.get("owner", ACCOUNT)}
                    if "prefix" in ctx:
                        context["s3:prefix"] = ctx["prefix"]
                    docs = config["policies"][role]
                    grant, boundary = [decision(docs[x], action, resource, context)
                                       for x in ("grants", "boundary")]
                    if allowed:
                        self.assertEqual((grant, boundary), ("allowed", "allowed"))
                    else:
                        self.assertEqual(boundary, "explicitDeny")

    def test_grant_boundary_policy_limits(self):
        config = configuration(model="a" * 200)
        for key, docs in config["policies"].items():
            self.assertLessEqual(len(json.dumps(docs["boundary"], separators=(",", ":"))), 6144)
            self.assertLessEqual(len(json.dumps(docs["grants"], separators=(",", ":"))), 10240)
            self.assertLessEqual(len(json.dumps(docs["trust"], separators=(",", ":"))), 2048)

    def test_untrusted_principals_and_wildcards_blocked(self):
        for untrusted in ("*", "arn:aws:iam::999999999999:role/outside",
                          f"arn:aws:iam::{ACCOUNT}:root", p.role_arn(ACCOUNT, "runtime"),
                          f"arn:aws:iam::{ACCOUNT}:role/heph-dev-fake",
                          f"arn:aws:iam::{ACCOUNT}:user/test"):
            with self.subTest(arn=untrusted), self.assertRaises(ValueError):
                p.compile_config(ACCOUNT, REGION, "heph-dev", untrusted)
        for model in ("*", "bad/model", "model?"):
            with self.subTest(model=model), self.assertRaises(ValueError):
                p.compile_config(ACCOUNT, REGION, "heph-dev", REVIEWER, model)

    def test_quarantine_has_no_allow(self):
        c = configuration()
        for key in ("trust", "boundary", "grants"):
            self.assertTrue(all(s["Effect"] == "Deny" for s in c["policies"]["deployment"][key]["Statement"]))

    def test_sealed_trust_has_exactly_one_runtime_principal(self):
        opened, sealed = configuration(), configuration(temporary=False)
        for r in ("discovery", "planner"):
            self.assertEqual(len(opened["policies"][r]["trust"]["Statement"]), 2)
            self.assertEqual(sealed["policies"][r]["trust"]["Statement"],
                             [p.trust("RuntimeOnly", {"AWS": p.role_arn(ACCOUNT, "runtime")})])
            self.assertEqual(opened["policies"][r]["boundary"], sealed["policies"][r]["boundary"])
            self.assertEqual(opened["policies"][r]["grants"], sealed["policies"][r]["grants"])
        for r in ("runtime", "verifier", "deployment"):
            self.assertEqual(opened["policies"][r], sealed["policies"][r])

    def test_test_trust_requires_expiry(self):
        with self.assertRaises(ValueError):
            p.compile_config(ACCOUNT, REGION, "heph-dev", REVIEWER, test_role=OPERATOR)

    def test_normalized_policy_detects_tampering(self):
        doc = configuration()["policies"]["planner"]["boundary"]
        reverse = copy.deepcopy(doc)
        reverse["Statement"].reverse()
        self.assertEqual(g.normalized(doc), g.normalized(reverse))
        reverse["Statement"][0]["Effect"] = "Allow"
        self.assertNotEqual(g.normalized(doc), g.normalized(reverse))

    def test_identity_contract(self):
        arn = f"arn:aws:sts::{ACCOUNT}:assumed-role/heph-dev-planner/abc"
        self.assertTrue(role_matches(arn, p.role_arn(ACCOUNT, "planner")))
        self.assertFalse(role_matches(arn, p.role_arn(ACCOUNT, "runtime")))
        self.assertEqual(assert_role_session({"Account": ACCOUNT, "Arn": arn}, ACCOUNT), arn)
        for identity in ({"Account": ACCOUNT, "Arn": f"arn:aws:iam::{ACCOUNT}:root"},
                         {"Account": "999999999999", "Arn": arn}):
            with self.assertRaises(ValueError):
                assert_role_session(identity, ACCOUNT)
        with self.assertRaises(ValueError):
            assert_region("us-west-2", REGION)

    def test_s3_missing_context_is_denied(self):
        docs = configuration()["policies"]["planner"]
        bucket = f"arn:aws:s3:::{p.bucket_name(ACCOUNT, REGION)}"
        for action, resource, ctx in (
            ("s3:ListBucket", bucket, {"aws:RequestedRegion": REGION, "s3:ResourceAccount": ACCOUNT}),
            ("s3:GetObject", f"{bucket}/{p.MANAGED_STATE}", {"aws:RequestedRegion": REGION}),
            ("s3:PutObject", f"{bucket}/{p.LOCK_KEY}", {"s3:ResourceAccount": ACCOUNT}),
        ):
            self.assertEqual(decision(docs["boundary"], action, resource, ctx), "explicitDeny")

    def test_live_mutation_check_does_not_execute_real_write(self):
        class FakeSession:
            def __init__(self):
                self.calls = []
            def invoke(self, service, operation, *args, **kwargs):
                self.calls.append((service, operation, args, kwargs))
                if operation == "get-caller-identity":
                    return {"Account": ACCOUNT, "Arn": f"arn:aws:sts::{ACCOUNT}:assumed-role/heph-dev-planner/test"}
                if operation == "describe-vpcs" and "expected_errors" not in kwargs:
                    return {"Vpcs": [{}, {}]}
                return None
            def close(self):
                pass
        sess = FakeSession()
        aws = g.AWS(ACCOUNT, REGION, "heph-dev")
        with patch.object(g, "get_session", return_value=sess):
            g.live_role(aws, "planner")
        mutations = [x for x in sess.calls if x[1] == "create-vpc"]
        self.assertEqual(len(mutations), 1)
        self.assertIn("--dry-run", mutations[0][2])
        self.assertEqual(mutations[0][3]["expected_errors"], ("UnauthorizedOperation",))
        self.assertFalse(any(x[1] in ("put-object", "delete-object", "get-object") for x in sess.calls))

    def test_exclusive_config_creation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "gate03.generated.json"
            g.create_exclusive(path, "original")
            with self.assertRaises(g.GateError):
                g.create_exclusive(path, "modified")
            self.assertEqual(path.read_text(), "original")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
