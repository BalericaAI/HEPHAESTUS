#!/usr/bin/env python3
"""Trusted human-only Gate 03 preparation, exact policy audit and sandbox tests."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "security" / "iam"))
import gate03_policy as p
from gate02_check import AWS, GateError, require, settings, verify_bucket
from core.identity import role_matches, assert_role_session

IDENTITY = ROOT / "infra/terraform/environments/dev/identity"
CONFIG = IDENTITY / "gate03.generated.json"
BACKEND = IDENTITY / "backend.hcl"


def text(config):
    return json.dumps(config, indent=2, sort_keys=True) + "\n"


def backend(aws):
    return (f"bucket              = {json.dumps(aws.bucket)}\n"
            f"key                 = {json.dumps(p.STATE_KEY)}\n"
            f"region              = {json.dumps(aws.region)}\n"
            f"profile             = {json.dumps(aws.profile)}\n"
            f"allowed_account_ids = [{json.dumps(aws.account)}]\n")


def live_identity(aws):
    return assert_role_session(aws.call("sts", "get-caller-identity"), aws.account)


def require_existing_role(aws, arn):
    require(p.approved_role(aws.account, arn), "Use the exact reviewed same-account non-HEPH IAM role ARN.")
    role = aws.call("iam", "get-role", "--role-name", arn.rsplit("/", 1)[-1])["Role"]
    require(role["Arn"] == arn, "Approved principal ARN differs from IAM.")


def create_exclusive(path, content):
    require(not path.exists() and not path.is_symlink(), f"{path.name} already exists; stop and review.")
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as f:
        f.write(content)


def prepare(aws, arn, reviewer, model_id, test):
    require(not CONFIG.exists() and not BACKEND.exists() and not CONFIG.is_symlink()
            and not BACKEND.is_symlink(), "Gate 03 configuration already exists; do not overwrite it.")
    verify_bucket(aws, state_objects=True)
    require_existing_role(aws, reviewer)
    expiry = None
    if test:
        require_existing_role(aws, test)
        require(role_matches(arn, test), "Run preparation from the approved temporary test/operator role.")
        expiry = (datetime.now(timezone.utc) + timedelta(hours=4)).strftime("%Y-%m-%dT%H:%M:%SZ")
    if model_id:
        p.model_arn(aws.account, aws.region, model_id)
        # Verify it is a foundation model ID in this region, not an inference profile.
        result = aws.call("bedrock", "get-foundation-model", "--model-identifier", model_id)
        model = result["modelDetails"]
        require(model["modelArn"] == p.model_arn(aws.account, aws.region, model_id),
                "Bedrock response differs from the approved direct model ARN.")
        require("ON_DEMAND" in model.get("inferenceTypesSupported", []),
                "Model is not listed as supporting direct on-demand inference; defer to Gate 04.")
    config = p.compile_config(aws.account, aws.region, aws.profile, reviewer, model_id, test, expiry)
    create_exclusive(CONFIG, text(config))
    create_exclusive(BACKEND, backend(aws))
    print("[PASS] Gate 03 operator configuration written; no AWS writes")
    print(f"[INFO] Temporary test trust: {'expires ' + expiry if expiry else 'disabled'}")
    print(f"[INFO] Bedrock direct model authorization: {'configured' if model_id else 'disabled'}")


def load_config(aws, reviewer_mode=False):
    require(CONFIG.is_file() and not CONFIG.is_symlink() and BACKEND.is_file()
            and not BACKEND.is_symlink(), "Run Gate 03 prepare first.")
    c = json.loads(CONFIG.read_text())
    require(c["account"] == aws.account and c["region"] == aws.region
            and (reviewer_mode or c["profile"] == aws.profile),
            "Generated configuration does not match the selected account/region/operator profile.")
    expected = p.compile_config(c["account"], c["region"], c["profile"],
                                c["reviewer_role_arn"], c["model_id"],
                                c["test_role_arn"], c["test_expires"])
    require(c == expected, "Generated IAM contract differs from canonical policy source; stop.")
    if not reviewer_mode:
        require(BACKEND.read_text() == backend(aws), "Backend config mismatch; stop.")
        metadata = IDENTITY / ".terraform" / "terraform.tfstate"
        if metadata.is_file():
            active = json.loads(metadata.read_text()).get("backend", {})
            b = active.get("config", {})
            require(active.get("type") == "s3" and b.get("bucket") == aws.bucket
                    and b.get("key") == p.STATE_KEY and b.get("region") == aws.region
                    and b.get("profile") == aws.profile
                    and b.get("allowed_account_ids") == [aws.account]
                    and b.get("encrypt") is True and b.get("use_lockfile") is True,
                    "Initialized Terraform backend metadata differs; stop and reconcile safely.")
    return c


def seal(aws, c, arn):
    require(c["test_role_arn"] and role_matches(arn, c["test_role_arn"]),
            "Seal must be performed by the authorized test/operator role with temporary trust configured.")
    sealed = p.compile_config(c["account"], c["region"], c["profile"],
                              c["reviewer_role_arn"], c["model_id"])
    # Only replace a canonical file previously verified by load_config.
    with tempfile.NamedTemporaryFile(mode="w", dir=IDENTITY, prefix="gate03.generated.json.",
                                     delete=False) as fh:
        fh.write(text(sealed))
        name = fh.name
    try:
        require(json.loads(CONFIG.read_text()) == c, "Configuration changed during seal.")
        os.replace(name, CONFIG)
    finally:
        if os.path.exists(name):
            os.unlink(name)
    print("[PASS] Local test-trust statements removed. Cloud trust NOT yet changed.")
    print("Review and apply the seal plan; wait for previous sessions to expire.")


def normalized(doc):
    if isinstance(doc, str):
        doc = json.loads(unquote(doc))
    def norm(v, key="", condition=False):
        if key == "Principal" and v == "*":
            return {"AWS": ["*"]}
        if isinstance(v, dict):
            return {k: norm(x, k, condition or k == "Condition") for k, x in v.items()}
        as_list = key in ("Action", "NotAction", "Resource", "NotResource", "AWS", "Service", "Federated") or condition
        if isinstance(v, list):
            items = [norm(x) if isinstance(x, (dict, list)) else x for x in v]
            return sorted(items, key=lambda x: json.dumps(x, sort_keys=True))
        if as_list:
            return [v]
        return v
    return norm(doc)


def verify_iam(aws, c):
    for key in p.ROLES:
        name = p.role_name(key)
        role = aws.call("iam", "get-role", "--role-name", name)["Role"]
        expected = c["policies"][key]
        require(role["Arn"] == p.role_arn(aws.account, key) and role["Path"] == p.PATH and
                role["MaxSessionDuration"] == 3600, f"{key}: role identity/path/session configuration differs.")
        require(normalized(role["AssumeRolePolicyDocument"]) == normalized(expected["trust"]),
                f"{key}: trust policy differs from canonical contract.")
        boundary = p.boundary_arn(aws.account, key)
        require(role.get("PermissionsBoundary", {}).get("PermissionsBoundaryArn") == boundary,
                f"{key}: permissions boundary missing or unexpected.")
        meta = aws.call("iam", "get-policy", "--policy-arn", boundary)["Policy"]
        version = aws.call("iam", "get-policy-version", "--policy-arn", boundary,
                           "--version-id", meta["DefaultVersionId"])["PolicyVersion"]["Document"]
        require(normalized(version) == normalized(expected["boundary"]),
                f"{key}: active permissions boundary differs.")
        inline = aws.call("iam", "list-role-policies", "--role-name", name)["PolicyNames"]
        attached = aws.call("iam", "list-attached-role-policies", "--role-name", name)["AttachedPolicies"]
        require(inline == [p.GRANT_NAME] and attached == [], f"{key}: unexpected grants or managed attachments.")
        grant = aws.call("iam", "get-role-policy", "--role-name", name,
                         "--policy-name", p.GRANT_NAME)["PolicyDocument"]
        require(normalized(grant) == normalized(expected["grants"]), f"{key}: inline grants differ.")
        profiles = aws.call("iam", "list-instance-profiles-for-role", "--role-name", name)["InstanceProfiles"]
        expect = [f"arn:aws:iam::{aws.account}:instance-profile{p.PATH}{p.role_name('runtime')}"] if key == "runtime" else []
        require([x["Arn"] for x in profiles] == expect, f"{key}: unexpected instance profile association.")
        print(f"[PASS] {key}: exact trust, boundary, grant and profile attachment")
    head = aws.s3("head-object", "--key", p.STATE_KEY)
    require(head.get("ServerSideEncryption") == "AES256" and
            head.get("VersionId") not in (None, "", "null"), "Identity state is not encrypted/versioned.")


def matrix(c):
    account, region = c["account"], c["region"]
    bucket = f"arn:aws:s3:::{p.bucket_name(account, region)}"
    obj = lambda x: f"{bucket}/{x}"
    deployment = p.role_arn(account, "deployment")
    different_region = "us-west-2" if region != "us-west-2" else "us-east-1"
    rows = []
    def row(role, action, resource="*", allow=False, **ctx):
        rows.append((role, action, resource, allow, ctx))
    for role in ("discovery", "planner", "verifier"):
        row(role, "ec2:DescribeVpcs", allow=True)
        row(role, "ec2:DescribeVpcs", region=different_region)
        row(role, "ec2:CreateVpc")
        row(role, "ec2:RunInstances")
        row(role, "ec2:TerminateInstances")
        row(role, "iam:PassRole", deployment)
        row(role, "sts:AssumeRole", deployment)
        row(role, "secretsmanager:GetSecretValue", f"arn:aws:secretsmanager:{region}:{account}:secret:synthetic")
    row("runtime", "sts:AssumeRole", p.role_arn(account, "discovery"), True)
    row("runtime", "sts:AssumeRole", p.role_arn(account, "planner"), True)
    row("runtime", "sts:AssumeRole", p.role_arn(account, "verifier"))
    row("runtime", "sts:AssumeRole", deployment)
    row("runtime", "sts:AssumeRole", c["reviewer_role_arn"])
    row("runtime", "ec2:CreateVpc")
    row("runtime", "ec2:RunInstances")
    row("runtime", "ec2:TerminateInstances")
    row("runtime", "iam:PutRolePolicy", p.role_arn(account, "runtime"))
    row("runtime", "iam:DeleteRolePermissionsBoundary", p.role_arn(account, "runtime"))
    row("runtime", "iam:AttachRolePolicy", p.role_arn(account, "runtime"))
    row("runtime", "iam:PassRole", deployment)
    row("runtime", "ssmmessages:OpenControlChannel", allow=True)
    row("runtime", "ssm:StartSession")
    row("runtime", "ssm:GetParameter")
    row("runtime", "s3:GetObject", obj(p.WORKLOAD_STATE))
    if c["model_id"]:
        row("runtime", "bedrock:InvokeModel", p.model_arn(account, region, c["model_id"]), True)
        row("runtime", "bedrock:InvokeModel", p.model_arn(account, region, c["model_id"]),
            region=different_region)
    row("runtime", "bedrock:InvokeModel", f"arn:aws:bedrock:{region}::foundation-model/unapproved.synthetic")
    row("planner", "s3:ListBucket", bucket, True, prefix=p.MANAGED_STATE)
    row("planner", "s3:ListBucket", bucket, True, prefix=p.WORKSPACE_PREFIX)
    row("planner", "s3:ListBucket", bucket, prefix="")
    row("planner", "s3:ListBucket", bucket, prefix="dev/")
    row("planner", "s3:GetBucketLocation", bucket, True)
    row("planner", "s3:GetObject", obj(p.MANAGED_STATE), True)
    row("planner", "s3:GetObject", obj(p.WORKLOAD_STATE), True)
    row("planner", "s3:GetObject", obj(p.MANAGEMENT_STATE))
    row("planner", "s3:GetObject", obj(p.STATE_KEY))
    row("planner", "s3:GetObject", obj(p.MANAGED_STATE), owner="999999999999" if account != "999999999999" else "888888888888")
    row("planner", "s3:GetObjectVersion", obj(p.MANAGED_STATE))
    row("planner", "s3:GetObject", obj(p.LOCK_KEY), True)
    row("planner", "s3:PutObject", obj(p.LOCK_KEY), True)
    row("planner", "s3:DeleteObject", obj(p.LOCK_KEY), True)
    row("planner", "s3:PutObject", obj(p.MANAGED_STATE))
    row("planner", "s3:DeleteObject", obj(p.MANAGED_STATE))
    row("planner", "s3:PutObject", obj(p.WORKLOAD_STATE + ".tflock"))
    row("planner", "s3:DeleteObjectVersion", obj(p.LOCK_KEY))
    row("discovery", "s3:GetObject", obj(p.WORKLOAD_STATE))
    row("verifier", "s3:GetObject", obj(p.WORKLOAD_STATE))
    row("deployment", "ec2:RunInstances")
    row("deployment", "s3:PutObject", obj(p.MANAGED_STATE))
    row("deployment", "sts:AssumeRole", p.role_arn(account, "runtime"))
    return rows


def simulate(aws, c):
    # Group tests with the same role, resource, context and expected decision.
    groups = {}
    for role, action, resource, allow, ctx in matrix(c):
        key = (role, resource, allow, tuple(sorted(ctx.items())))
        groups.setdefault(key, []).append(action)
    for (role, resource, allow, context), actions in groups.items():
        ctx = dict(context)
        entries = [{"ContextKeyName": "aws:RequestedRegion",
                    "ContextKeyValues": [ctx.get("region", aws.region)], "ContextKeyType": "string"}]
        if any(a.startswith("s3:") for a in actions):
            entries += [{"ContextKeyName": "s3:ResourceAccount", "ContextKeyValues": [ctx.get("owner", aws.account)],
                         "ContextKeyType": "string"}]
            if "prefix" in ctx:
                # A nonmatching explicit prefix tests the same fence without relying on a
                # simulator version accepting a zero-length ContextKeyValue.
                entries += [{"ContextKeyName": "s3:prefix", "ContextKeyValues": [ctx["prefix"] or "unapproved/"],
                             "ContextKeyType": "string"}]
        response = aws.call("iam", "simulate-principal-policy",
                            "--policy-source-arn", p.role_arn(aws.account, role),
                            "--action-names", *sorted(set(actions)),
                            "--resource-arns", resource, "--context-entries", json.dumps(entries))
        results = response["EvaluationResults"]
        require({x["EvalActionName"] for x in results} == set(actions), "Incomplete IAM simulator response.")
        for result in results:
            require(result.get("EvalResourceName") == resource, "IAM simulator returned unexpected resource.")
            verdict = result["EvalDecision"]
            require((verdict == "allowed" and not result.get("MissingContextValues")) if allow
                    else verdict in ("explicitDeny", "implicitDeny"),
                    f"{role} {result['EvalActionName']}: unexpected IAM simulation decision {verdict}.")
        print(f"[PASS] simulation {role}: {','.join(actions)} => {'allow' if allow else 'deny'}")
    print(f"[PASS] {len(matrix(c))} policy simulation cases; not a substitute for live authorization.")


class SessionAWS:
    """Explicit in-memory short-lived role credentials, never persisted or printed."""
    def __init__(self, operator, creds):
        self.env = dict(operator.env)
        for name in ("AWS_PROFILE", "AWS_DEFAULT_PROFILE"):
            self.env.pop(name, None)
        self.env.update(AWS_ACCESS_KEY_ID=creds["AccessKeyId"],
                        AWS_SECRET_ACCESS_KEY=creds["SecretAccessKey"],
                        AWS_SESSION_TOKEN=creds["SessionToken"],
                        AWS_DEFAULT_REGION=operator.region, AWS_REGION=operator.region,
                        AWS_STS_REGIONAL_ENDPOINTS="regional")
        self.aws = operator

    def close(self):
        self.env.clear()

    def invoke(self, service, operation, *args, expected_errors=(), region=None):
        cmd = ["aws", "--region", region or self.aws.region, "--no-cli-pager", "--no-cli-auto-prompt",
               "--output", "json", service, operation, *args]
        try:
            proc = subprocess.run(cmd, env=self.env, capture_output=True, text=True, timeout=90)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise GateError(f"Session {service} {operation}: {type(exc).__name__}") from exc
        error = re.search(r"An error occurred \(([^)]+)\)", proc.stderr)
        code = error.group(1) if error else "unknown"
        if expected_errors:
            require(proc.returncode != 0 and code in expected_errors,
                    f"{service} {operation}: expected denial; got {'success' if proc.returncode == 0 else code}.")
            return None
        require(proc.returncode == 0, f"{service} {operation}: {code}.")
        return json.loads(proc.stdout) if proc.stdout.strip() else {}


def get_session(aws, role):
    response = aws.call("sts", "assume-role", "--role-arn", p.role_arn(aws.account, role),
                        "--role-session-name", "heph-gate03-test", "--duration-seconds", "900")
    return SessionAWS(aws, response["Credentials"])


def live_role(aws, role):
    sess = get_session(aws, role)
    try:
        who = sess.invoke("sts", "get-caller-identity")
        require(who["Account"] == aws.account and role_matches(who["Arn"], p.role_arn(aws.account, role)),
                "Assumed test session is not the expected role.")
        data = sess.invoke("ec2", "describe-vpcs", "--filters",
                           "Name=tag:Name,Values=heph-dev-management,heph-dev-workload")
        require(len(data["Vpcs"]) == 2, "Expected both Gate 02 VPCs in the live inventory.")
        # No actual infrastructure creation even if an authorization bug exists.
        sess.invoke("ec2", "create-vpc", "--cidr-block", "192.0.2.0/24", "--dry-run",
                    expected_errors=("UnauthorizedOperation",))
        other = "us-west-2" if aws.region != "us-west-2" else "us-east-1"
        sess.invoke("ec2", "describe-vpcs", region=other,
                    expected_errors=("UnauthorizedOperation", "AuthFailure", "AccessDenied", "AccessDeniedException"))
        sess.invoke("sts", "assume-role", "--role-arn", p.role_arn(aws.account, "deployment"),
                    "--role-session-name", "heph-denial-probe", "--duration-seconds", "900",
                    expected_errors=("AccessDenied",))
        # HEAD checks metadata/authorization only; never download Terraform state.
        s3args = ("--bucket", aws.bucket, "--expected-bucket-owner", aws.account)
        if role == "planner":
            sess.invoke("s3api", "head-object", *s3args, "--key", p.WORKLOAD_STATE)
            sess.invoke("s3api", "head-object", *s3args, "--key", p.MANAGEMENT_STATE,
                        expected_errors=("403", "AccessDenied", "Forbidden"))
            sess.invoke("s3api", "head-object", *s3args, "--key", p.STATE_KEY,
                        expected_errors=("403", "AccessDenied", "Forbidden"))
        else:
            sess.invoke("s3api", "head-object", *s3args, "--key", p.WORKLOAD_STATE,
                        expected_errors=("403", "AccessDenied", "Forbidden"))
        print(f"[PASS] live {role}: actual temporary identity, VPC read, denied mutation dry-run,"
              " denied wrong region/deployment and state isolation")
    finally:
        sess.close()


def closed_trust(aws, arn, c):
    require(not c["test_role_arn"], "Seal and apply temporary trust removal first.")
    # The current operator must never be the runtime instance role.
    require(not role_matches(arn, p.role_arn(aws.account, "runtime")), "Operator cannot be runtime.")
    for role in ("discovery", "planner", "deployment"):
        try:
            aws.call("sts", "assume-role", "--role-arn", p.role_arn(aws.account, role),
                     "--role-session-name", "heph-seal-denial", "--duration-seconds", "900")
        except GateError as exc:
            require("AccessDenied" in str(exc), f"{role}: expected AccessDenied from STS (not unrelated failure).")
        else:
            raise GateError(f"{role}: operator unexpectedly assumed a sealed role.")
    print("[PASS] STS denies operator assumption of sealed discovery, planner and deployment roles.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--prepare", action="store_true")
    actions.add_argument("--live-test", action="store_true")
    actions.add_argument("--live-verifier", action="store_true")
    actions.add_argument("--seal", action="store_true")
    actions.add_argument("--config-check", action="store_true")
    parser.add_argument("--reviewer-role-arn")
    parser.add_argument("--test-role-arn")
    parser.add_argument("--model-id")
    args = parser.parse_args()
    try:
        require(args.prepare or not any((args.reviewer_role_arn, args.test_role_arn, args.model_id)),
                "Principal/model inputs require --prepare.")
        aws = AWS(*settings())
        arn = live_identity(aws)
        print("[PASS] named temporary sandbox role identity")
        if args.prepare:
            require(args.reviewer_role_arn, "Supply the previously approved reviewer-role ARN.")
            prepare(aws, arn, args.reviewer_role_arn, args.model_id, args.test_role_arn)
        else:
            c = load_config(aws, reviewer_mode=args.live_verifier)
            if args.config_check:
                print("[PASS] Local generated IAM contract, account, region, profile and backend match.")
            elif args.live_verifier:
                require(role_matches(arn, c["reviewer_role_arn"]), "Use the approved reviewer profile.")
                live_role(aws, "verifier")
            elif args.seal:
                verify_iam(aws, c)
                seal(aws, c, arn)
            elif args.live_test:
                require(c["test_role_arn"] and role_matches(arn, c["test_role_arn"]),
                        "Live assume tests require the temporary, approved human trust.")
                expires = datetime.strptime(c["test_expires"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                require(datetime.now(timezone.utc) < expires, "Test trust expired; stop and have administrator review.")
                verify_iam(aws, c)
                for role in ("discovery", "planner"):
                    live_role(aws, role)
                print("[PASS] temporary live tests; now seal and apply trust removal.")
            else:
                require(not c["test_role_arn"], "Temporary live-test trust is still configured; seal and apply.")
                verify_iam(aws, c)
                simulate(aws, c)
                closed_trust(aws, arn, c)
                print("GATE 03 SEALED IAM CHECK PASSED; instructor review, live-role evidence, "
                      "session expiry and Gate 04 runtime handoff still required.")
        return 0
    except (GateError, ValueError, KeyError, TypeError, OSError) as exc:
        print(f"[FAIL] {exc if isinstance(exc, (GateError, ValueError)) else type(exc).__name__}; stop and review.",
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
