"""HEPHAESTUS Gate 03 canonical, deterministic IAM policy contract.

Only the trusted operator runs this module. No model, cloud call or secret input.
"""
from datetime import datetime, timezone
import json
import re

ROLES = ("runtime", "discovery", "planner", "verifier", "deployment")
PATH = "/heph/dev/"
GRANT_NAME = "heph-gate03-grants"
STATE_KEY = "dev/identity/terraform.tfstate"
MANAGED_STATE = "dev/managed/ec2/terraform.tfstate"
WORKLOAD_STATE = "dev/workload-foundation/terraform.tfstate"
MANAGEMENT_STATE = "dev/management/terraform.tfstate"
WORKSPACE_PREFIX = "heph-no-workspaces/"
LOCK_KEY = MANAGED_STATE + ".tflock"
LIST_PREFIXES = [MANAGED_STATE, LOCK_KEY, WORKLOAD_STATE, WORKSPACE_PREFIX]
DISCOVERY_ACTIONS = [
    "ec2:DescribeAvailabilityZones", "ec2:DescribeImages", "ec2:DescribeInstanceTypes",
    "ec2:DescribeInstances", "ec2:DescribeInstanceStatus", "ec2:DescribeNetworkInterfaces",
    "ec2:DescribeRouteTables", "ec2:DescribeSecurityGroups", "ec2:DescribeSecurityGroupRules",
    "ec2:DescribeSubnets", "ec2:DescribeTags", "ec2:DescribeVolumes",
    "ec2:DescribeVpcAttribute", "ec2:DescribeVpcs", "ec2:DescribeVpcEndpoints",
    "ec2:DescribeInternetGateways", "ec2:DescribeNatGateways",
]
PLANNER_ACTIONS = DISCOVERY_ACTIONS + [
    "ec2:DescribeInstanceAttribute", "ec2:DescribeVolumeAttribute",
    "ec2:DescribeIamInstanceProfileAssociations", "ec2:DescribeInstanceCreditSpecifications",
]
SSM_ACTIONS = [
    "ssm:UpdateInstanceInformation", "ssm:DescribeAssociation", "ssm:ListAssociations",
    "ssmmessages:CreateControlChannel", "ssmmessages:CreateDataChannel",
    "ssmmessages:OpenControlChannel", "ssmmessages:OpenDataChannel",
]
INVOKE = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]
S3_ACTIONS = ["s3:GetBucketLocation", "s3:ListBucket", "s3:GetObject",
              "s3:PutObject", "s3:DeleteObject"]
VERSION = "2012-10-17"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def role_name(key):
    return f"heph-dev-{key}"


def role_arn(account, key):
    return f"arn:aws:iam::{account}:role{PATH}{role_name(key)}"


def boundary_arn(account, key):
    return f"arn:aws:iam::{account}:policy{PATH}{role_name(key)}-boundary"


def bucket_name(account, region):
    return f"heph-dev-tfstate-{account}-{region}"


def approved_role(account, arn):
    return (
        isinstance(arn, str)
        and re.fullmatch(rf"arn:aws:iam::{account}:role/(?:[A-Za-z0-9_+=,.@-]+/)*[A-Za-z0-9_+=,.@-]+", arn)
        and not arn.startswith(f"arn:aws:iam::{account}:role{PATH}")
        and not arn.rsplit("/", 1)[-1].startswith("heph-dev-")
    )


def model_arn(account, region, model_id):
    if model_id is None:
        return None
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,199}", model_id),
            "Use one exact foundation model ID (no ARN, wildcard or slash).")
    return f"arn:aws:bedrock:{region}::foundation-model/{model_id}"


def stmt(sid, effect, actions, resources="*", condition=None):
    entry = {"Sid": sid, "Effect": effect, "Action": actions, "Resource": resources}
    if condition:
        entry["Condition"] = condition
    return entry


def deny_outside(sid, actions, permitted_resources):
    return {"Sid": sid, "Effect": "Deny", "Action": actions, "NotResource": permitted_resources}


def doc(statements):
    return {"Version": VERSION, "Statement": statements}


def trust(sid, principal, condition=None):
    s = {"Sid": sid, "Effect": "Allow", "Principal": principal, "Action": "sts:AssumeRole"}
    if condition:
        s["Condition"] = condition
    return s


def compile_config(account, region, profile, reviewer, model_id=None,
                   test_role=None, test_expires=None):
    require(re.fullmatch(r"[0-9]{12}", account) and account != "000000000000", "Invalid sandbox account.")
    require(re.fullmatch(r"[a-z]{2}-[a-z]+-[0-9]+", region) and not region.startswith("cn-"),
            "Use a commercial AWS region.")
    require(re.fullmatch(r"[A-Za-z0-9_.@+=,-]+", profile) and profile != "default", "Use a named profile.")
    require(approved_role(account, reviewer), "Reviewer must be an exact existing same-account non-HEPH IAM role ARN.")
    require(bool(test_role) == bool(test_expires), "Temporary trust requires a role and expiration.")
    if test_role:
        require(approved_role(account, test_role), "Test principal must be an exact external-to-HEPH role ARN.")
        expiry = datetime.strptime(test_expires, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        require(expiry.year >= 2020, "Invalid test expiration.")
    model = model_arn(account, region, model_id)
    bucket = f"arn:aws:s3:::{bucket_name(account, region)}"
    obj = lambda key: f"{bucket}/{key}"
    same_region = {"StringEquals": {"aws:RequestedRegion": region}}
    policies = {}
    for key in ROLES:
        if key == "deployment":
            deny = doc([stmt("Quarantined", "Deny", "*")])
            policies[key] = {"trust": doc([{
                "Sid": "NoAssumptionUntilEpicIII", "Effect": "Deny",
                "Principal": {"AWS": "*"}, "Action": "sts:AssumeRole",
            }]), "grants": deny, "boundary": deny}
            continue
        allows = [stmt("Identity", "Allow", "sts:GetCallerIdentity")]
        fences = []
        if key == "runtime":
            targets = [role_arn(account, r) for r in ("discovery", "planner")]
            allows += [stmt("AssumeOnlyTools", "Allow", "sts:AssumeRole", targets, same_region),
                       stmt("SessionManagerAgent", "Allow", SSM_ACTIONS, "*", same_region)]
            fences += [deny_outside("NoOtherRole", "sts:AssumeRole", targets)]
            if model:
                allows += [stmt("ApprovedModel", "Allow", INVOKE, model, same_region)]
                fences += [deny_outside("NoOtherModel", INVOKE, model)]
            role_trust = doc([trust("EC2Only", {"Service": "ec2.amazonaws.com"})])
        elif key in ("discovery", "planner", "verifier"):
            reads = PLANNER_ACTIONS if key == "planner" else DISCOVERY_ACTIONS
            allows += [stmt("RegionalInventory", "Allow", reads, "*", same_region)]
            if key == "verifier":
                role_trust = doc([trust("IndependentReviewer", {"AWS": reviewer})])
            else:
                statements = [trust("RuntimeOnly", {"AWS": role_arn(account, "runtime")})]
                if test_role:
                    statements += [trust("ExpiringHumanTest", {"AWS": test_role},
                                         {"DateLessThan": {"aws:CurrentTime": test_expires}})]
                role_trust = doc(statements)
            if key == "planner":
                state_reads = [obj(WORKLOAD_STATE), obj(MANAGED_STATE), obj(LOCK_KEY)]
                lock = obj(LOCK_KEY)
                same_s3 = {"StringEquals": {"aws:RequestedRegion": region, "s3:ResourceAccount": account}}
                listed = {"StringEquals": {"aws:RequestedRegion": region,
                                            "s3:ResourceAccount": account, "s3:prefix": LIST_PREFIXES}}
                allows += [
                    stmt("BucketLocation", "Allow", "s3:GetBucketLocation", bucket, same_s3),
                    stmt("BoundedList", "Allow", "s3:ListBucket", bucket, listed),
                    stmt("ReadApprovedState", "Allow", "s3:GetObject", state_reads, same_s3),
                    stmt("LockLifecycleOnly", "Allow", ["s3:PutObject", "s3:DeleteObject"], lock, same_s3),
                ]
                fences += [
                    deny_outside("NoOtherBucket", ["s3:GetBucketLocation", "s3:ListBucket"], bucket),
                    deny_outside("NoOtherObjectRead", "s3:GetObject", state_reads),
                    deny_outside("NoStateWrites", ["s3:PutObject", "s3:DeleteObject"], lock),
                    stmt("NoOtherListPrefix", "Deny", "s3:ListBucket", bucket,
                         {"StringNotEquals": {"s3:prefix": LIST_PREFIXES}}),
                    stmt("NoOtherS3Owner", "Deny", S3_ACTIONS, "*",
                         {"StringNotEquals": {"s3:ResourceAccount": account}}),
                ]
        # Explicit denial also covers grants directly to a role session from resource policies.
        allowed_actions = sorted({a for s in allows for a in
                                  (s["Action"] if isinstance(s["Action"], list) else [s["Action"]])})
        regional = [a for a in allowed_actions if a != "sts:GetCallerIdentity"]
        fences += [
            {"Sid": "DenyAllUnlistedActions", "Effect": "Deny", "NotAction": allowed_actions, "Resource": "*"},
            stmt("DenyOutsideRegion", "Deny", regional, "*",
                 {"StringNotEquals": {"aws:RequestedRegion": region}}),
        ]
        policies[key] = {"trust": role_trust, "grants": doc(allows), "boundary": doc(allows + fences)}
    for key, pol in policies.items():
        for kind in ("boundary", "grants", "trust"):
            # IAM managed policy limit excludes whitespace; compact representation is conservative.
            limit = 6144 if kind == "boundary" else 10240 if kind == "grants" else 2048
            require(len(json.dumps(pol[kind], separators=(",", ":"))) <= limit, f"{key} {kind} exceeds policy limit.")
    return {"schema_version": 1, "account": account, "region": region, "profile": profile,
            "reviewer_role_arn": reviewer, "model_id": model_id,
            "test_role_arn": test_role, "test_expires": test_expires, "policies": policies}
