#!/usr/bin/env python3
"""Operator-only Gate 02 config generation and AWS verification (stdlib)."""
import argparse
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]
TF = ROOT / "infra" / "terraform"
VERSION = "1.14.8"
NETWORKS = {
    "management": ("heph-dev-management", "10.40.0.0/16", {"private-a": "10.40.10.0/24"}),
    "workload-foundation": (
        "heph-dev-workload", "10.50.0.0/16",
        {"private-a": "10.50.10.0/24", "private-b": "10.50.20.0/24"},
    ),
}


class GateError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise GateError(message)


def settings():
    account = os.getenv("HEPH_EXPECTED_ACCOUNT_ID", "")
    region = os.getenv("HEPH_REGION", "")
    profile = os.getenv("AWS_PROFILE", "")
    require(re.fullmatch(r"[0-9]{12}", account) and account != "000000000000",
            "Set HEPH_EXPECTED_ACCOUNT_ID from the approved sandbox record.")
    require(re.fullmatch(r"[a-z]{2}-[a-z]+-[0-9]+", region) and not region.startswith("cn-"),
            "Set HEPH_REGION to the approved commercial AWS region.")
    require(re.fullmatch(r"[A-Za-z0-9_.@+=,-]+", profile) and profile != "default",
            "Set AWS_PROFILE to a named non-default operator profile.")
    blocked = {"AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN",
               "AWS_SECURITY_TOKEN", "AWS_WEB_IDENTITY_TOKEN_FILE", "AWS_ROLE_ARN",
               "AWS_CONTAINER_CREDENTIALS_RELATIVE_URI", "AWS_CONTAINER_CREDENTIALS_FULL_URI",
               "TF_DATA_DIR", "TF_CLI_CONFIG_FILE"}
    require(not any(k in os.environ for k in blocked),
            "Unset alternative credential sources and Terraform CLI/data overrides.")
    require(not any(k.startswith(("AWS_ENDPOINT_URL", "TF_CLI_ARGS", "TF_VAR_"))
                    for k in os.environ),
            "Unset AWS endpoint overrides, TF_CLI_ARGS* and TF_VAR_*.")
    require(os.getenv("TF_WORKSPACE", "default") == "default",
            "Gate 02 uses only the default Terraform workspace.")
    return account, region, profile


class AWS:
    def __init__(self, account, region, profile):
        self.account, self.region, self.profile = account, region, profile
        self.bucket = f"heph-dev-tfstate-{account}-{region}"
        self.env = dict(os.environ, AWS_IGNORE_CONFIGURED_ENDPOINT_URLS="true",
                        AWS_EC2_METADATA_DISABLED="true", AWS_MAX_ATTEMPTS="2",
                        AWS_PAGER="", TF_IN_AUTOMATION="1", TF_INPUT="0")

    def call(self, service, operation, *args):
        cmd = ["aws", "--profile", self.profile, "--region", self.region,
               "--no-cli-pager", "--no-cli-auto-prompt", "--output", "json",
               service, operation, *args]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, env=self.env, timeout=90)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise GateError(f"{service} {operation}: {type(exc).__name__}") from exc
        if proc.returncode:
            code = re.search(r"An error occurred \(([^)]+)\)", proc.stderr)
            raise GateError(f"{service} {operation} failed: {code.group(1) if code else 'CLI error'}")
        try:
            return json.loads(proc.stdout) if proc.stdout.strip() else {}
        except json.JSONDecodeError as exc:
            raise GateError(f"{service} {operation}: invalid JSON") from exc

    def identity(self):
        identity = self.call("sts", "get-caller-identity")
        arn = identity.get("Arn", "")
        require(identity.get("Account") == self.account and
                arn.startswith("arn:aws:") and not arn.endswith(":root"),
                "AWS identity mismatch, root identity or noncommercial partition.")
        print("[PASS] STS identity matches approved sandbox")

    def s3(self, operation, *args):
        return self.call("s3api", operation, "--bucket", self.bucket,
                         "--expected-bucket-owner", self.account, *args)

    def ec2(self, operation, *args):
        return self.call("ec2", operation, *args)


def backend_text(aws, key):
    return (
        f"bucket              = {json.dumps(aws.bucket)}\n"
        f"key                 = {json.dumps(key)}\n"
        f"region              = {json.dumps(aws.region)}\n"
        f"profile             = {json.dumps(aws.profile)}\n"
        f"allowed_account_ids = [{json.dumps(aws.account)}]\n"
    )


def local_write(files):
    """Never replace any differing file; private permissions on new files."""
    for path, content in files.items():
        if path.exists() or path.is_symlink():
            require(path.is_file() and not path.is_symlink() and path.read_text() == content,
                    f"Existing operator config differs: {path.name}. Review it manually.")
        require(path.parent.is_dir(), "Install the Gate 02 package at the repo root first.")
    for path, content in files.items():
        if not path.exists():
            with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
                f.write(content)


def available_zones(aws):
    data = aws.ec2("describe-availability-zones",
                   "--filters", "Name=state,Values=available", "Name=zone-type,Values=availability-zone")
    zones = sorted({z["ZoneId"] for z in data["AvailabilityZones"]
                    if z.get("State") == "available" and z.get("ZoneType") == "availability-zone"})
    require(len(zones) >= 2, "Two available standard AZ IDs are required.")
    return zones


def prepare(aws, az_a, az_b):
    zones = available_zones(aws)
    require((az_a is None) == (az_b is None), "Supply both --az-a and --az-b or neither.")
    a, b = (az_a, az_b) if az_a else zones[:2]
    require(a in zones and b in zones and a != b, "Select two different available standard AZ IDs.")
    planned = [ipaddress.ip_network(x[1]) for x in NETWORKS.values()]
    for vpc in aws.ec2("describe-vpcs")["Vpcs"]:
        cidrs = {vpc["CidrBlock"]}
        cidrs.update(x["CidrBlock"] for x in vpc.get("CidrBlockAssociationSet", [])
                     if x.get("CidrBlockState", {}).get("State") != "disassociated")
        require(not any(ipaddress.ip_network(c).overlaps(p) for c in cidrs for p in planned),
                "A proposed CIDR overlaps an existing VPC. Stop and review; do not create duplicates.")
    common = dict(expected_account_id=aws.account, region=aws.region, aws_profile=aws.profile)
    files = {TF / "bootstrap" / "gate02.auto.tfvars.json": json.dumps(common, indent=2) + "\n"}
    for name in NETWORKS:
        root = TF / "environments" / "dev" / name
        values = dict(common, az_a_id=a)
        if name == "workload-foundation":
            values["az_b_id"] = b
        files[root / "gate02.auto.tfvars.json"] = json.dumps(values, indent=2) + "\n"
        files[root / "backend.hcl"] = backend_text(aws, f"dev/{name}/terraform.tfstate")
    local_write(files)
    print(f"[PASS] AZ IDs selected: {a}, {b}; five local config files prepared")
    print("Operator must review connected-network CIDRs and generated config. No AWS writes made.")


def verify_policy(policy, bucket, account):
    arn = f"arn:aws:s3:::{bucket}"
    statements = policy.get("Statement", [])
    expected = {
        "DenyInsecureTransport": {"Bool": {"aws:SecureTransport": "false"}},
        "DenyOutsideSandboxAccount": {"StringNotEquals": {"aws:PrincipalAccount": account}},
    }
    require(len(statements) == len(expected), "Unexpected bucket policy statement count.")
    for s in statements:
        sid = s.get("Sid")
        principal = s.get("Principal")
        require(sid in expected and s.get("Effect") == "Deny" and
                principal in ("*", {"AWS": "*"}) and
                s.get("Action") in ("s3:*", ["s3:*"]) and
                set(s.get("Resource", [])) == {arn, arn + "/*"} and
                s.get("Condition") == expected[sid], "Unexpected or incomplete state bucket policy.")
        del expected[sid]
    require(not expected, "Required deny policy missing.")


def verify_bucket(aws, state_objects=True):
    region = aws.s3("get-bucket-location").get("LocationConstraint") or "us-east-1"
    region = "eu-west-1" if region == "EU" else region
    require(region == aws.region, "State bucket region mismatch.")
    bucket_tags = {t["Key"]: t["Value"] for t in aws.s3("get-bucket-tagging")["TagSet"]}
    require(bucket_tags.get("Project") == "HEPHAESTUS" and bucket_tags.get("Environment") == "dev"
            and bucket_tags.get("Role") == "terraform-state", "Unexpected state bucket tags.")
    require(aws.s3("get-bucket-versioning").get("Status") == "Enabled", "Versioning disabled.")
    block = aws.s3("get-public-access-block")["PublicAccessBlockConfiguration"]
    require(all(block.get(k) is True for k in
                ("BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets")),
            "S3 public-access block incomplete.")
    require(aws.s3("get-bucket-policy-status")["PolicyStatus"]["IsPublic"] is False,
            "State bucket policy is public.")
    rules = aws.s3("get-bucket-encryption")["ServerSideEncryptionConfiguration"]["Rules"]
    require(len(rules) == 1 and
            rules[0]["ApplyServerSideEncryptionByDefault"]["SSEAlgorithm"] == "AES256",
            "Expected SSE-S3 default encryption.")
    ownership = aws.s3("get-bucket-ownership-controls")["OwnershipControls"]["Rules"]
    require(ownership == [{"ObjectOwnership": "BucketOwnerEnforced"}], "Object ownership mismatch.")
    verify_policy(json.loads(aws.s3("get-bucket-policy")["Policy"]), aws.bucket, aws.account)
    print("[PASS] S3 owner/region, encryption, versioning, block-public-access, ownership and policy")
    if state_objects:
        for name in NETWORKS:
            head = aws.s3("head-object", "--key", f"dev/{name}/terraform.tfstate")
            require(head.get("ServerSideEncryption") == "AES256" and
                    head.get("VersionId") not in (None, "", "null") and head.get("ContentLength", 0) > 0,
                    f"Missing encrypted versioned state object: {name}.")
            print(f"[PASS] Encrypted versioned remote state: {name}")


def tags(resource):
    return {t["Key"]: t["Value"] for t in resource.get("Tags", [])}


def verify_routes(tables, cidr, subnet_ids):
    require(len(tables) == 2, "Expected exactly main and dedicated isolated route tables.")
    explicit = []
    main_count = 0
    for table in tables:
        routes = table["Routes"]
        require(len(routes) == 1 and routes[0].get("DestinationCidrBlock") == cidr and
                routes[0].get("GatewayId") == "local" and routes[0].get("State") == "active",
                "Non-local, missing, or inactive route detected.")
        require(not table.get("PropagatingVgws"), "Route propagation detected.")
        associations = table["Associations"]
        main = any(a.get("Main") is True for a in associations)
        if main:
            main_count += 1
            require(all(a.get("Main") is True for a in associations),
                    "Private subnets must not use main route table.")
        else:
            for a in associations:
                require(a.get("SubnetId") and a.get("AssociationState", {}).get("State") == "associated",
                        "Missing or inactive explicit subnet association.")
                explicit.append(a["SubnetId"])
    require(main_count == 1 and sorted(explicit) == sorted(subnet_ids),
            "Isolated table must explicitly associate every expected subnet exactly once.")


def verify_network(aws, name, spec):
    vpc_name, cidr, expected_subnets = spec
    vpcs = aws.ec2("describe-vpcs", "--filters", f"Name=tag:Name,Values={vpc_name}")["Vpcs"]
    require(len(vpcs) == 1, f"Expected exactly one tagged VPC for {name}.")
    vpc = vpcs[0]
    vid = vpc["VpcId"]
    require(vpc.get("OwnerId") == aws.account and vpc.get("CidrBlock") == cidr and
            vpc.get("IsDefault") is False and vpc.get("State") == "available" and
            tags(vpc).get("Project") == "HEPHAESTUS" and tags(vpc).get("Environment") == "dev",
            f"VPC owner, CIDR, state or tags mismatch: {name}.")
    require({a["CidrBlock"] for a in vpc.get("CidrBlockAssociationSet", [])
             if a.get("CidrBlockState", {}).get("State") != "disassociated"} == {cidr} and
            not vpc.get("Ipv6CidrBlockAssociationSet"), "Unexpected VPC CIDR association.")
    for attr, key in (("enableDnsSupport", "EnableDnsSupport"), ("enableDnsHostnames", "EnableDnsHostnames")):
        result = aws.ec2("describe-vpc-attribute", "--vpc-id", vid, "--attribute", attr)
        require(result[key]["Value"] is True, f"VPC {attr} must be true.")
    filters = ("--filters", f"Name=vpc-id,Values={vid}")
    subnets = aws.ec2("describe-subnets", *filters)["Subnets"]
    require(len(subnets) == len(expected_subnets), f"Wrong subnet count: {name}.")
    observed = {}
    for s in subnets:
        key = tags(s).get("Name")
        require(key not in observed and s.get("OwnerId") == aws.account and s.get("State") == "available"
                and s.get("MapPublicIpOnLaunch") is False and
                s.get("AssignIpv6AddressOnCreation") is False and not s.get("Ipv6CidrBlockAssociationSet"),
                "Unexpected, public-IP enabled or IPv6-enabled subnet.")
        observed[key] = s["CidrBlock"]
    require(observed == {f"{vpc_name}-{k}": v for k, v in expected_subnets.items()},
            "Subnet names/CIDRs differ from approved baseline.")
    azs = {s["AvailabilityZoneId"] for s in subnets}
    require(azs.issubset(set(available_zones(aws))), "Nonstandard or unavailable AZ found.")
    require(len(azs) == len(subnets),
            "Workload subnets must be in different standard AZs.")
    verify_routes(aws.ec2("describe-route-tables", *filters)["RouteTables"], cidr,
                  [s["SubnetId"] for s in subnets])
    groups = aws.ec2("describe-security-groups", *filters)["SecurityGroups"]
    require(len(groups) == 1 and groups[0].get("GroupName") == "default" and
            groups[0].get("IpPermissions") == [] and groups[0].get("IpPermissionsEgress") == [],
            "Expected only the default SG with no inbound/outbound rules.")
    require(not aws.ec2("describe-internet-gateways", "--filters",
                        f"Name=attachment.vpc-id,Values={vid}")["InternetGateways"],
            "Internet gateway attached.")
    require(not [g for g in aws.ec2("describe-nat-gateways", "--filter", f"Name=vpc-id,Values={vid}")["NatGateways"]
                 if g.get("State") not in ("deleted", "failed")], "NAT gateway found.")
    require(not aws.ec2("describe-vpc-endpoints", *filters)["VpcEndpoints"], "VPC endpoint found.")
    vpns = aws.ec2("describe-vpn-gateways", "--filters", f"Name=attachment.vpc-id,Values={vid}")["VpnGateways"]
    require(not [v for v in vpns if any(a.get("VpcId") == vid and a.get("State") != "detached"
                                      for a in v.get("VpcAttachments", []))], "VPN gateway attached.")
    tgws = aws.ec2("describe-transit-gateway-vpc-attachments", *filters)["TransitGatewayVpcAttachments"]
    require(not [t for t in tgws if t.get("State") not in ("deleted", "failed", "rejected")],
            "Transit gateway attachment found.")
    for role in ("requester", "accepter"):
        pcs = aws.ec2("describe-vpc-peering-connections", "--filters",
                      f"Name={role}-vpc-info.vpc-id,Values={vid}")["VpcPeeringConnections"]
        require(not [p for p in pcs if p.get("Status", {}).get("Code") not in
                     ("deleted", "rejected", "expired", "failed")], "VPC peering found.")
    require(not aws.ec2("describe-network-interfaces", *filters)["NetworkInterfaces"],
            "Unexpected ENI: Gate 02 must have no compute or endpoints.")
    print(f"[PASS] {name}: CIDRs, subnets, AZs, DNS, local-only routes, deny-default SG, no ENIs/egress gateways")


def terraform(aws, directory, *args):
    try:
        return subprocess.run(["terraform", f"-chdir={directory}", *args], env=aws.env,
                              capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GateError(f"Terraform failed: {type(exc).__name__}") from exc


def lock_probe(aws):
    """Real S3 backend contention using a UUID-scoped disposable state key.

    A synthetic competing lock avoids running an apply or touching network state.
    The owned fixture is conditionally deleted; failed cleanup is reported.
    """
    verify_bucket(aws, state_objects=False)
    probe_id = str(uuid.uuid4())
    key = f"dev/lock-probe/{probe_id}/terraform.tfstate"
    lock_key = key + ".tflock"
    with tempfile.TemporaryDirectory(prefix="heph-lock-") as tmp:
        directory = Path(tmp)
        (directory / "main.tf").write_text(
            'terraform {\n  required_version = "= 1.14.8"\n'
            '  backend "s3" {\n    encrypt = true\n    use_lockfile = true\n  }\n}\n'
            'resource "terraform_data" "probe" { input = "gate02" }\n'
        )
        (directory / "backend.hcl").write_text(backend_text(aws, key))
        fixture = directory / "lock.json"
        fixture.write_text(json.dumps({"ID": probe_id, "Operation": "OperationTypePlan",
            "Info": "Gate 02 isolated contention fixture", "Who": "heph-gate02",
            "Version": VERSION, "Created": datetime.now(timezone.utc).isoformat(),
            "Path": f"{aws.bucket}/{key}"}))
        init = terraform(aws, directory, "init", "-input=false", "-no-color", "-backend-config=backend.hcl")
        require(init.returncode == 0, "Probe backend init failed; inspect CLI version/backend access.")
        args = ("plan", "-input=false", "-no-color", "-detailed-exitcode", "-lock-timeout=0s")
        require(terraform(aws, directory, *args).returncode == 2, "Unlocked probe plan did not succeed.")
        print(f"[INFO] Isolated probe key: {lock_key}")
        put = aws.s3("put-object", "--key", lock_key, "--body", str(fixture),
                     "--if-none-match", "*", "--server-side-encryption", "AES256")
        etag = put.get("ETag")
        require(etag, "Fixture created without ETag; manually inspect the printed probe key.")
        try:
            failed = terraform(aws, directory, *args)
            observed = failed.stdout + failed.stderr
            require(failed.returncode == 1 and "Error acquiring the state lock" in observed
                    and probe_id in observed,
                    "Competing plan did not demonstrate rejection by this fixture.")
            print("[PASS] Terraform refused a competing plan on the isolated lock key")
        finally:
            aws.s3("delete-object", "--key", lock_key, "--if-match", etag)
            print("[PASS] Own probe fixture conditionally released")
        require(terraform(aws, directory, *args).returncode == 2,
                "Probe plan failed after lock release.")
        print("[PASS] Terraform plan succeeds again after release; no apply performed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--prepare", action="store_true", help="Generate local config; read-only AWS.")
    actions.add_argument("--backend-only", action="store_true", help="Read-only bucket checks before init.")
    actions.add_argument("--lock-test", action="store_true", help="Explicit live S3 isolated probe-state/lock write test.")
    parser.add_argument("--az-a")
    parser.add_argument("--az-b")
    args = parser.parse_args()
    try:
        require(args.prepare or args.az_a is None and args.az_b is None, "AZ flags require --prepare.")
        aws = AWS(*settings())
        aws.identity()
        if args.prepare:
            prepare(aws, args.az_a, args.az_b)
        elif args.backend_only:
            verify_bucket(aws, state_objects=False)
        elif args.lock_test:
            lock_probe(aws)
        else:
            verify_bucket(aws)
            for name, spec in NETWORKS.items():
                verify_network(aws, name, spec)
            print("GATE 02 LIVE CONFIGURATION CHECK PASSED; lock test, drift, manual review and teardown evidence still required.")
        return 0
    except (GateError, KeyError, ValueError, OSError, TypeError) as exc:
        print(f"[FAIL] {exc if isinstance(exc, GateError) else type(exc).__name__}; stop and review.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
