"""Stdlib tests: no cloud credentials or AWS API calls."""
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[2] / "scripts/validation/gate02_check.py"
spec = importlib.util.spec_from_file_location("gate02_check", MODULE)
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
ACCOUNT = "123456789012"


class Gate02Tests(unittest.TestCase):
    def setUp(self):
        self.env = {"HEPH_EXPECTED_ACCOUNT_ID": ACCOUNT, "HEPH_REGION": "us-east-1",
                    "AWS_PROFILE": "heph-dev"}

    def test_approved_settings(self):
        with patch.dict(os.environ, self.env, clear=True):
            self.assertEqual(g.settings(), (ACCOUNT, "us-east-1", "heph-dev"))

    def test_missing_or_unsafe_settings(self):
        for changed in ({"HEPH_EXPECTED_ACCOUNT_ID": "000000000000"},
                        {"AWS_PROFILE": "default"}, {"HEPH_REGION": ""},
                        {"AWS_ACCESS_KEY_ID": "synthetic"}, {"AWS_ENDPOINT_URL_STS": "http://test"},
                        {"TF_CLI_ARGS_plan": "-lock=false"}, {"TF_WORKSPACE": "prod"},
                        {"TF_VAR_region": "us-west-2"}):
            with self.subTest(changed=changed), patch.dict(os.environ, self.env | changed, clear=True):
                with self.assertRaises(g.GateError):
                    g.settings()

    def test_wrong_account_root_fails(self):
        aws = g.AWS(ACCOUNT, "us-east-1", "heph-dev")
        for identity in ({"Account": "987654321098", "Arn": "arn:aws:iam::987654321098:user/test"},
                         {"Account": ACCOUNT, "Arn": f"arn:aws:iam::{ACCOUNT}:root"}):
            with patch.object(aws, "call", return_value=identity):
                with self.assertRaises(g.GateError):
                    aws.identity()

    def test_backend_has_account_guard_and_key(self):
        aws = g.AWS(ACCOUNT, "us-east-1", "heph-dev")
        result = g.backend_text(aws, "dev/management/terraform.tfstate")
        self.assertIn('allowed_account_ids = ["123456789012"]', result)
        self.assertIn('key                 = "dev/management/terraform.tfstate"', result)
        self.assertNotIn("access_key", result)

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a", Path(tmp) / "b"
            g.local_write({a: "approved"})
            g.local_write({a: "approved"})
            with self.assertRaises(g.GateError):
                g.local_write({b: "new", a: "different"})
            self.assertFalse(b.exists())
            self.assertEqual(a.read_text(), "approved")

    def test_route_negative(self):
        cidr = "10.40.0.0/16"
        route = {"DestinationCidrBlock": cidr, "GatewayId": "local", "State": "active"}
        tables = [{"Routes": [route], "Associations": [{"Main": True}]},
                  {"Routes": [route], "Associations": [{"SubnetId": "subnet-1", "Main": False,
                                                       "AssociationState": {"State": "associated"}}]}]
        g.verify_routes(tables, cidr, ["subnet-1"])
        tables[1]["Routes"].append({"DestinationCidrBlock": "0.0.0.0/0", "GatewayId": "igw-test"})
        with self.assertRaises(g.GateError):
            g.verify_routes(tables, cidr, ["subnet-1"])

    def test_policy_negative(self):
        bucket = f"heph-dev-tfstate-{ACCOUNT}-us-east-1"
        arn = f"arn:aws:s3:::{bucket}"
        base = {"Effect": "Deny", "Principal": "*", "Action": "s3:*", "Resource": [arn, arn+"/*"]}
        policy = {"Statement": [
            base | {"Sid": "DenyInsecureTransport", "Condition": {"Bool": {"aws:SecureTransport": "false"}}},
            base | {"Sid": "DenyOutsideSandboxAccount", "Condition": {"StringNotEquals": {"aws:PrincipalAccount": ACCOUNT}}}
        ]}
        g.verify_policy(policy, bucket, ACCOUNT)
        policy["Statement"][0]["Effect"] = "Allow"
        with self.assertRaises(g.GateError):
            g.verify_policy(policy, bucket, ACCOUNT)

    def test_prepare_rejects_overlap_before_write(self):
        aws = g.AWS(ACCOUNT, "us-east-1", "heph-dev")
        with patch.object(g, "available_zones", return_value=["use1-az1", "use1-az2"]), \
             patch.object(aws, "ec2", return_value={"Vpcs": [{"CidrBlock": "10.40.10.0/24"}]}), \
             patch.object(g, "local_write") as write:
            with self.assertRaises(g.GateError):
                g.prepare(aws, None, None)
            write.assert_not_called()

    def test_lock_probe_only_deletes_own_fixture(self):
        aws = g.AWS(ACCOUNT, "us-east-1", "heph-dev")
        import subprocess
        def tf(aws, directory, *args):
            if args[0] == "init":
                return subprocess.CompletedProcess(args, 0, "", "")
            # Synthetic result intentionally fails the test after put. Cleanup must run.
            return subprocess.CompletedProcess(args, 2, "", "")
        with patch.object(g, "verify_bucket"), patch.object(g, "terraform", side_effect=tf), \
             patch.object(aws, "s3", side_effect=[{"ETag": '"fixture-only"'}, {}]) as s3:
            with self.assertRaises(g.GateError):
                g.lock_probe(aws)
            put, delete = [call.args for call in s3.call_args_list]
            self.assertEqual(put[0], "put-object")
            self.assertEqual(delete[0], "delete-object")
            self.assertEqual(put[2], delete[2])
            self.assertTrue(put[2].startswith("dev/lock-probe/"))
            self.assertEqual(delete[-2:], ("--if-match", '"fixture-only"'))


if __name__ == "__main__":
    unittest.main()
