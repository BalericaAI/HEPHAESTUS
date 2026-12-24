# Gate 06 — HEPHAESTUS Eyes: Bounded AWS Inventory & Discovery

**Project:** HEPHAESTUS (HEPH) · **Epic I:** Autonomous Infrastructure Management  
**Jira:** [HEPH-10](https://theowaf.atlassian.net/browse/HEPH-10)  
**Execution:** Deterministic, read-only discovery from the private runtime  
**Prerequisites:** Gates 01–05 accepted; Gate 04 actual AWS host acceptance is mandatory.

> Gate 04 gave HEPHAESTUS a voice. Gate 05 gave it a grammar.
> Gate 06 gives it eyes.
>
> Observation does not constitute authorization.

## 1. Mission

HEPHAESTUS must learn about its real environment before it can propose
infrastructure. This gate supplies a deterministic Boto3 discovery agent,
normalizes AWS observations into Gate 05's strict InventorySnapshot, builds
resource relationships, classifies network observations, and makes missing
or incomplete information an explicit stop condition.

It is not a natural-language agent yet. It does not call Bedrock, Terraform,
a deployment worker, CrewAI or LangGraph for discovery. Gate 07 introduces
model reasoning against this inventory; Gate 10 owns the durable workflow.

No new AWS infrastructure capability or IAM privilege is required. This
gate replaces the disposable Gate 04 runtime with an extended reviewed
release; the human operator performs the replacement. The management VPC,
workload VPC, endpoints, state, seals and deployment quarantine remain.

## 2. Architecture

~~~mermaid
flowchart LR
  HUMAN["Human operator / Session Manager"] --> CLI["heph discover"]
  subgraph MGMT["Private management VPC — 10.40.0.0/16"]
    CLI --> ID["IMDSv2 runtime identity"]
    ID --> STS["Regional STS private endpoint"]
    STS --> ROLE["heph-dev-discovery<br/>15-minute role session"]
    ROLE --> COL["Deterministic Boto3 collector"]
    COL --> EC2["Regional EC2 private endpoint"]
  end
  EC2 --> API["AWS control plane"]
  API --> W["Approved workload VPC — 10.50.0.0/16"]
  API --> AMI["Explicitly pinned Canonical AMI"]
  COL --> P["Pydantic InventorySnapshot"]
  P --> F{"Complete + fresh + eligible reference?"}
  F -->|Yes| D["DISCOVERED"]
  F -->|No| STOP["NEEDS_DISCOVERY"]
  D --> NEXT["Gate 07 — typed model reasoning"]
  ROLE -. "DENIED" .-> MUT["Workload mutation / deployer assumption"]
~~~

The runtime uses the existing private EC2 and STS API endpoints. AWS APIs
return the regional control-plane observations; no peering, private subnet
connection, SSH, agent installation on workload hosts or direct scanning is
required. This is not a vulnerability scanner or data-plane reachability test.

## 3. Scope and trust

The operator prepares a target manifest only after the independently
verified Gate 04 control plane and Gate 02 workload baseline pass.
It is embedded in the release as config/gate06.target.json and is covered
by the exact release archive SHA-256 and Gate 04 bootstrap verification.

The manifest contains the expected account and region, exact workload VPC,
two approved subnet IDs, the Gate 02 deny-default security-group ID, and
the exact already approved Gate 04 Canonical Ubuntu AMI ID. The original
workload VPC must be isolated and empty before the new runtime is deployed.
The default-deny SG is a reference for plan-only development; it does not
provide SSM connectivity to a future workload.

No model or CLI option chooses an API operation, role, account, VPC,
filter, endpoint, AMI owner or file location. The target file, parent
directories and the installed source must be root-owned and protected
against group/world writes on the runtime.

The Gate 03 discovery role's EC2 Describe permissions are region-wide
because the original IAM design uses read operations that are not all
resource-level scoped. **The narrower VPC projection is a deterministic
application rule, not a VPC-scoped IAM or security firewall guarantee.**
A compromised process might bypass it; Agentsh, Pipelock, IAM controls
and independent enforcement remain necessary. Do not claim the collector
has independently enforced an IAM-level VPC restriction.

## 4. Exact discovery projection

| SDK operation | Scope | Normalized record |
|---|---|---|
| DescribeVpcs | Exact approved workload VPC ID | Vpc |
| DescribeSubnets | Workload VPC ID | Subnet |
| DescribeRouteTables | Workload VPC ID | RouteTable; effective subnet classification |
| DescribeSecurityGroups | Workload VPC ID | SecurityGroup |
| DescribeInstances | Workload VPC, nonterminated states | Instance |
| DescribeVolumes | Batches of at most 50 discovered instance IDs | Volume |
| DescribeImages | Exact pinned image IDs + Canonical owner | Image |

Each request uses MaxResults=100 and consumes returned NextToken values
until exhaustion. No unfiltered DescribeVolumes or DescribeImages.
The owner and VPC are checked on returned resource metadata where
available; volume IDs and attachments must agree exactly with observed
instance block-device mappings. AMI owner and ID must match the explicit
pins. No unrelated VPCs, management instance, unattached volumes, arbitrary
public AMIs, terminated instances or other AWS services are inventoried.
The projection uses the default EC2 Describe visibility model; it is not a
complete inventory of AWS-managed service resources or the account.

If no nonterminated instance exists, volumes are explicitly
SKIPPED_NO_INSTANCES; there was nothing within this attached-volume
projection to query. That is a successful empty observation, not an error.
EBS Multi-Attach, multiple ENIs, inconsistent attachments and missing
references are unsupported in the initial graph; the collector fails
closed rather than representing them inaccurately.

### 4.1 Bounded execution

| Limit | Value |
|---|---:|
| Page size | 100 |
| Successful pages per operation (shared across batches) | 12 |
| Total attempted discovery EC2 calls | 48 |
| Normalized resource records | 512 |
| Relationship edges | 1,536 |
| Collector request budget | 90 seconds, monotonic checks |
| Linux CLI total deadline (includes identity setup) | 115 seconds |
| Scoped client connect/read timeout | 3 / 5 seconds |
| SDK total attempts | 1 per call |
| Discovery STS role duration | 900 seconds |

The collector checks time before and after API calls, rejects repeated
tokens and caps pages, total calls and normalized data. The private
Linux CLI also uses a process alarm. This is not a hard OS resource or
network sandbox; DNS, library behavior and scheduling may affect timing.
If the process is interrupted before it can construct a snapshot, it
returns a nonzero error with no usable result. Do not retry aggressively.
Review service quota or availability and repeat an independently approved
bounded operation later.

## 5. Environmental classification

### 5.1 Subnet route classification

Determine the effective route table using explicit subnet association,
otherwise the main route table. AWS documents implicit association when
no explicit association exists. Require one unambiguous associated table.

- PRIVATE: this lab's conservative category, requiring active local-only
  routes including the expected 10.50.0.0/16 local route, no propagation,
  no alternate targets and an available non-IPv6-enabled subnet.
- PUBLIC: an observed active direct Internet gateway route; this is a
  conservative indicator, not proof an instance is reachable from the Internet.
- UNKNOWN: ambiguous/missing association, non-active route, NAT, transit,
  peering, gateway endpoint, prefix list, propagation, other target,
  unavailable subnet or unmodeled IPv6 condition.

MapPublicIpOnLaunch is independently checked. The initial reference
requires PRIVATE plus false; neither is a complete network security
assessment. This narrow PRIVATE definition intentionally does not accept
general private subnets with NAT, TGW or hybrid routing.

### 5.2 Security group ingress

- NONE: an explicitly empty IpPermissions list.
- PUBLIC: an observed IPv4 or IPv6 all-address CIDR source.
- RESTRICTED: observed nonzero CIDR or group reference (not a safety verdict).
- UNKNOWN: missing/malformed or unsupported sources such as prefix lists.

Only NONE satisfies the initial Gate 05 reference. A broad combination of
CIDRs can still be effectively public; the limited PUBLIC classification is
not exhaustive. Egress, NACLs, all network paths, host firewall behavior and
reachability must be evaluated separately. Gate 04 control-plane checks
also verify the original deny-default SG egress and isolated workload routes.

### 5.3 AMI classification

Pin the Canonical account 099720109477 and actual independently approved
regional AMI ID already used by Gate 04. The queried metadata must identify
the expected Ubuntu Noble amd64 server image naming convention, HVM
virtualization, EBS root, x86_64 and available state. If ImageAllowed is
explicitly false, the image is not a candidate. These metadata checks are
not software attestation, patch currency, image signature verification or
a promise of continued entitlement. The operator must review the image.

## 6. Inventory graph and fail-closed behavior

~~~mermaid
flowchart TD
  V["Workload VPC"] --> S1["Private subnet A"]
  V --> S2["Private subnet B"]
  V --> RT1["Main route table"]
  V --> RT2["Isolated route table"]
  V --> SG["Deny-default security group"]
  S1 -. "When a workload exists" .-> I["EC2 instance"]
  SG -. "USES_SECURITY_GROUP" .-> I
  I -. "ATTACHED_TO in reverse" .-> E["Attached encrypted EBS"]
  AMI["Approved AMI — regional metadata"]
~~~

Edges in the actual normalized JSON point from resource to dependency:
subnet/group/route table IN_VPC; instance IN_SUBNET and USES_SECURITY_GROUP;
volume ATTACHED_TO instance. The Gate 05 schema does not represent a
separate subnet-to-route-table edge, so route association is evaluated
during classification instead. An AMI is regional, not inside the VPC.

Graph IDs are unique, cross-reference validation is strict, records and
edges are sorted deterministically, and complete snapshots are revalidated
against Gate 05 request/trace/scope and fresh timestamps. Request, trace and
inventory IDs are generated by trusted code. No raw tags, raw SDK response,
credentials, user data, route rule strings, arbitrary resource descriptions
or secrets are forwarded to the model. No model is called in this gate.

| Outcome | Meaning |
|---|---|
| COMPLETE | All required projection reads succeeded and graph validates |
| PARTIAL | Earlier operation completed but a subsequent operation or validation failed |
| FAILED | No completed operation before failure |
| DISCOVERED | Complete, fresh and at least one eligible reference candidate |
| NEEDS_DISCOVERY | Incomplete projection or no eligible reference candidate |

PARTIAL and FAILED carry bounded structured errors and coverage counts, but
**all resource records and edges are discarded**. Permission denied,
throttling, timeout, truncated/repeated pagination, scope mismatch,
missing attachment, unapproved image and malformed response are not
interpreted as a valid empty environment. No raw exception messages are
included. COMPLETE can contain unsafe or unknown classifications: it is a
coverage assessment, not a safety/authorization verdict. No eligible target
means exit 2, even when the projection is COMPLETE.

## 7. Repository additions

~~~text
HEPHAESTUS/
├── agents/discovery_agent.py
├── tools/aws/discovery.py
├── core/discovery_session.py
├── config/gate06.target.example.json
├── patches/gate06-cli.patch
├── scripts/
│   ├── operations/build_gate06_release.py
│   ├── operations/rotate_gate06_release.py
│   ├── validation/gate06_check.py
│   └── validation/gate06_runtime_check.py
├── tests/unit/test_gate06.py
└── gates/
    ├── gate06.md
    └── gate06-testing.md
~~~

The supplied example target is synthetic and must never be used for a
real deployment. The actual target is generated in ignored .heph/gate06/.
Gate 05 schemas are unchanged. The CLI patch adds discover while preserving
identity and heartbeat. This is a merge package, not a standalone repository;
prior gates and the Gate 04 identity compatibility patch must already exist.

## 8. Offline engineering acceptance — workstation

Merge files into your existing HEPHAESTUS checkout; review every change.

~~~bash
git status --short
git apply --check patches/gate06-cli.patch
git apply patches/gate06-cli.patch

uv venv --python 3.12 .venv-gate06
uv pip install --python .venv-gate06/bin/python --require-hashes --only-binary :all: \
  -r runtime/requirements.lock -r runtime/gate05-requirements.lock
source .venv-gate06/bin/activate

python scripts/validation/gate06_check.py
python scripts/validation/gate05_check.py check
python -m unittest discover -s tests/unit -p 'test_gate0[34].py' -v
~~~

Expected offline checker result:

~~~json
{"status":"GATE06_OFFLINE_PASS","tests":39,"aws_called":false,"deployment_authorized":false}
~~~

The test fixture validates actual Botocore operation names, request
arguments and modeled response shapes with Stubber. It simulates both an
empty workload and one EC2 + attached EBS, pagination, error/failure
branches, scope violations, route classification, AMI checks and role
rotation. Mocked calls are not AWS evidence.

## 9. Live release deployment — human operator only

**Important: the management EC2 instance is disposable. This operation
terminates and recreates the Gate 04 runtime, including its root volume.**
Preserve only independently reviewed, sanitized evidence before replacing
it. Do not use this procedure on a stateful or production host. Expect a
maintenance window. No workload resources, state objects or network
foundations may be destroyed.

The exact release digest appears in the runtime IAM grants/boundary,
S3 gateway endpoint policy, user data and local generated settings.
Do not install pip packages or copy code over the private runtime. Do not
widen the old exact-object policy to a wildcard. Rotate the release while
the runtime is absent and then boot a newly verified image.

### 9.1 Verify prerequisites and generate approved target

Use the same approved short-lived human profile and environment as Gate 04
(from repo root). Authenticate with SSO first if that is your approved
credential path.

~~~bash
export AWS_PROFILE=heph-dev
export HEPH_REGION=us-east-1
export HEPH_EXPECTED_ACCOUNT_ID=REPLACE_WITH_APPROVED_12_DIGIT_ID
export AWS_IGNORE_CONFIGURED_ENDPOINT_URLS=true
export AWS_EC2_METADATA_DISABLED=true
export AWS_STS_REGIONAL_ENDPOINTS=regional
export AWS_MAX_ATTEMPTS=2
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN AWS_SECURITY_TOKEN
unset TF_WORKSPACE TF_DATA_DIR TF_CLI_CONFIG_FILE TF_CLI_ARGS TF_CLI_ARGS_init TF_CLI_ARGS_plan TF_CLI_ARGS_apply
umask 077

python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py
python scripts/operations/rotate_gate06_release.py prepare-target
~~~

Use the actual account, region and profile values approved for your
sandbox. The Gate 04 checker confirms sealed identity, exact old release,
management endpoint baseline, running private host and original empty
workload VPC. The target preparer generates exact IDs only after that
verification; inspect them locally against Terraform outputs.

~~~bash
WL=infra/terraform/environments/dev/workload-foundation
terraform -chdir="$WL" output vpc_id
terraform -chdir="$WL" output subnet_ids
terraform -chdir="$WL" output default_security_group_id
cat .heph/gate06/target.json
git check-ignore .heph/gate06/target.json
~~~

If git check-ignore fails, add .heph/ and .venv-gate06/ to local Git
exclude before proceeding. Do not commit account-specific target
metadata, release binaries, state, plans or local configurations.
The target file must agree exactly with the reviewed workload foundation,
approved account/region and Gate 04 AMI. Stop on any mismatch.

### 9.2 Build the new content-addressed archive

~~~bash
python scripts/operations/build_gate06_release.py \
  --target-file .heph/gate06/target.json

export RELEASE_SHA256=REPLACE_WITH_ACTUAL_BUILD_SHA256
export RELEASE_FILE="$PWD/.heph/gate06/$RELEASE_SHA256.tar.gz"
git check-ignore "$RELEASE_FILE"
~~~

The trusted build uses both earlier hash-locked dependency files (12
packages) and Linux x86-64 Python 3.12 wheels, plus the original pinned
Terraform 1.14.8 binary and checksum. It packages explicit source files,
not the entire repository or operator environment. The new target is
included in the digest. Use approved package and binary sources. The
release is content-addressed but not asserted bitwise reproducible.

### 9.3 Upload the new release object before rotation

~~~bash
ID=infra/terraform/environments/dev/identity
RT=infra/terraform/environments/dev/runtime

RELEASE_BUCKET=$(terraform -chdir="$RT" output -raw release_bucket)
CHECKSUM=$(openssl dgst -sha256 -binary "$RELEASE_FILE" | openssl base64 -A)

aws s3api put-object --profile "$AWS_PROFILE" --region "$HEPH_REGION" \
  --bucket "$RELEASE_BUCKET" --expected-bucket-owner "$HEPH_EXPECTED_ACCOUNT_ID" \
  --key "releases/$RELEASE_SHA256.tar.gz" --body "$RELEASE_FILE" \
  --server-side-encryption AES256 --checksum-algorithm SHA256 \
  --checksum-sha256 "$CHECKSUM" --if-none-match '*'
~~~

The existing Gate 04 bucket is versioned and protected; the operator,
not the runtime, uploads to it. If the conditional upload fails because
the object exists, verify the exact version/checksum/size/ownership before
proceeding. Do not overwrite or delete the old approved object. The
runtime cannot read both objects simultaneously under the intended policy.

### 9.4 Pause and remove only the old runtime instance

~~~bash
python scripts/operations/rotate_gate06_release.py pause
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate06-pause.tfplan
terraform -chdir="$RT" show gate06-pause.tfplan
~~~

Expected: 0 add, 0 change, **1 destroy** (module.runtime.aws_instance.runtime[0]).
Root disk deletion follows the existing instance lifecycle. No endpoint,
security group, S3 bucket, policy or other resource deletion. If any other
resource change appears, stop and reconcile. Do not use targeted destroy or
forceful state manipulation to make the count fit. Reconfirm account,
default workspace and the exact reviewed saved plan before applying.

~~~bash
python scripts/validation/gate01_check.py
terraform -chdir="$RT" apply -input=false gate06-pause.tfplan
~~~

Wait until the old instance terminates and its ENI is gone. The endpoints
remain active and billable. The rotate command independently verifies the
paused baseline; if eventual consistency causes a failure, wait and
recheck. Do not broaden permissions to get past the check.

### 9.5 Rotate the two local configurations

~~~bash
python scripts/operations/rotate_gate06_release.py rotate --release-file "$RELEASE_FILE"
python scripts/validation/gate04_check.py --config-check
~~~

This command performs read-only AWS verification and local configuration
writes only; it does not apply infrastructure. It rechecks the current
sealed IAM, old release and paused network, recomputes the expected
target from the verified workload baseline, reads the manifest inside
the new archive, verifies its new object checksum and recompiles the
identity with only the release digest changed. Local backups under
.heph/gate06/ are created exclusively. The two local rewrites are not a
transaction. If any step fails, stop and inspect backups and actual
cloud state. Do not rerun blindly, reset state or apply with mismatched
digests. Restore reviewed matching config only after checking the actual
IAM and endpoint state; never restore an old policy during a live rotation.

### 9.6 Review and apply exact policy changes

Identity first; only the runtime permission boundary and inline grants
should change, with discovery/planner/verifier/deployment unchanged.

~~~bash
terraform -chdir="$ID" plan -input=false -lock-timeout=30s -out=gate06-identity.tfplan
terraform -chdir="$ID" show gate06-identity.tfplan
~~~

Expected 0 add, 2 change, 0 destroy: aws_iam_policy.boundary["runtime"]
and aws_iam_role_policy.grants["runtime"]. Only the exact release
object ARN in the allow and/or matching deny outside the approved object
should change. Review model and role permissions and quarantine.
Only after these checks:

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate03_check.py --config-check
terraform -chdir="$ID" apply -input=false gate06-identity.tfplan
python scripts/validation/gate03_check.py
~~~

Now rotate the S3 gateway endpoint policy while launch=false:

~~~bash
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate06-endpoint.tfplan
terraform -chdir="$RT" show gate06-endpoint.tfplan
~~~

Expected 0 add, 1 change, 0 destroy:
module.runtime.aws_vpc_endpoint.s3, exact release object only.
Planner state/lock rules, route tables and endpoint attachments unchanged.
No runtime instance, no network opening.

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" apply -input=false gate06-endpoint.tfplan
~~~

IAM and endpoint policy propagation can take time. Stop on any unexpected
change or policy mismatch. Always review saved plans before applying;
this lab does not authorize arbitrary Terraform operations.

### 9.7 Relaunch the private runtime

~~~bash
python scripts/validation/gate04_check.py --enable-launch
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate06-launch.tfplan
terraform -chdir="$RT" show gate06-launch.tfplan
~~~

Expected one EC2 add only (same private placement, same profile, approved
AMI, IMDSv2, encrypted root, no public IP, digest-bound verified release).
Review and apply only the exact plan.

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" apply -input=false gate06-launch.tfplan
HEPH_INSTANCE_ID=$(terraform -chdir="$RT" output -raw instance_id)
aws ec2 wait instance-status-ok --profile "$AWS_PROFILE" \
  --region "$HEPH_REGION" --instance-ids "$HEPH_INSTANCE_ID"
python scripts/validation/gate04_check.py
aws ssm start-session --profile "$AWS_PROFILE" --region "$HEPH_REGION" \
  --target "$HEPH_INSTANCE_ID"
~~~

Wait for SSM and cloud-init readiness. If the new release doesn't boot,
inspect the approved SSM/console evidence; do not add internet/SSH
connectivity. The archive needs Ubuntu 24.04 Python 3.12 (Pydantic Core
is a native CPython 3.12 wheel), not Python 3.13.

## 10. HEPHAESTUS opens its eyes — inside the SSM session

~~~bash
sudo cloud-init status --wait
sudo test -f /etc/heph/bootstrap-complete
/usr/bin/python3 --version

sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
  /usr/local/bin/heph identity

sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
  /usr/local/bin/heph discover
~~~

The CLI verifies the instance-profile credential source and actual runtime
STS identity, assumes only the fixed discovery role for 900 seconds,
independently checks its returned STS identity and confirms exact regional
EC2 endpoint. It uses a fixed diagnostic intent and verified service
principal reference heph-dev-runtime rather than pretending that the
human requester has been authenticated. Gate 07 will attach the actual
request context.

Illustrative initial Gate 02 workload result (abbreviated, not a live result):

~~~json
{
  "mode": "LIVE_READ_ONLY",
  "status": "DISCOVERED",
  "completeness": "COMPLETE",
  "resource_counts": {
    "vpc": 1,
    "subnet": 2,
    "route_table": 2,
    "security_group": 1,
    "ec2": 0,
    "ebs": 0,
    "ami": 1
  },
  "subnet_route_classes": {
    "PRIVATE": 2,
    "PUBLIC": 0,
    "UNKNOWN": 0
  },
  "security_group_ingress_classes": {
    "NONE": 1,
    "RESTRICTED": 0,
    "PUBLIC": 0,
    "UNKNOWN": 0
  },
  "edge_count": 5,
  "ec2_calls": 6,
  "reference_candidate_available": true,
  "deployment_authorized": false
}
~~~

Actual output also contains correlation IDs, timestamps, per-operation
coverage, structured errors and snapshot SHA-256. The number of API
calls can be higher if paginated. This is an empty workload with a
usable foundation, not an empty account or an error.
The AMI is regional metadata, not a workload resource.

To examine the normalized request and snapshot privately:

~~~bash
sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
  /usr/local/bin/heph discover --snapshot
~~~

This is a new bounded scan. The normalized snapshot includes real cloud
IDs and scope, which can be sensitive. Keep it within the approved
environment; do not publish it in GitHub, Jira, chat, public logs or an
interview portfolio. Default summary does not include cloud resource IDs.

## 11. Gate 06 live acceptance

Run the existing Gate 04 runtime proof again. It checks real identity,
IMDSv2, deny-on-mutation DryRun, deployer-role denial, state isolation and
a bounded billable Bedrock heartbeat. All mutation probes use DryRun;
no actual mutation is attempted.

~~~bash
sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
  PYTHONPATH=/opt/heph/runtime/vendor:/opt/heph/runtime \
  /usr/bin/python3 -B /opt/heph/runtime/scripts/validation/gate04_runtime_check.py

sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
  PYTHONPATH=/opt/heph/runtime/vendor:/opt/heph/runtime \
  /usr/bin/python3 -B /opt/heph/runtime/scripts/validation/gate06_runtime_check.py
~~~

Gate 06 runtime checker expects the original workload baseline: one VPC,
two private subnets, two route tables, one no-ingress group, one approved
AMI, zero EC2/volumes, five edges and complete coverage (volumes explicitly
skipped because zero instances). It performs another real bounded discovery.
Expected final diagnostic: GATE06_LIVE_DISCOVERY_PASS. This is local
evidence, not independent attestation. Human operator independently verifies
the exact baseline via Gate 04 checks.

Do not create a sample workload just to make this gate pass. The populated
graph is demonstrated by the offline fixture, and live instances will
arrive through the separately authorized deployment worker in Epic III.

### Acceptance criteria

| Evidence | Required result |
|---|---|
| Offline checker | 39 tests pass |
| Earlier regressions | Gate 05 59; Gate 03/04 19 |
| Reviewed release | Hash-locked build and exact object accepted |
| Control-plane baseline | Old/new runtime rotation reviewed with only expected changes |
| Real source identity | Instance profile then exact regional discovery session |
| Live initial inventory | COMPLETE, DISCOVERED, correct baseline and all required reads |
| Access denial | Actual Gate 04 negative authorization tests remain passing |
| Synthetic fault injection | Access denied, throttle, timeout, page cap, bad graph, unsafe references fail closed |
| Output hygiene | No raw response, raw tags, creds, state, plans or model invocation |

For cost management, remember five interface endpoints run and are billable
even with the runtime paused; EC2/EBS and S3 release storage incur charges.
There is no Bedrock token use in discover itself. Follow Gate 04 teardown
when the lab must be stopped, preserving only approved evidence and
required state. The runtime check invokes the earlier heartbeat separately.

## 12. Troubleshooting

- Identity/endpoint failure: review instance profile, sealed trust and regional
  private DNS/STS/EC2 endpoints. Do not substitute static credentials.
- Access denied: distinguish IAM boundary/SCP/endpoint policies; never
  interpret denied Describe as empty. Do not temporarily grant admin.
- Partial/timeout: check coverage status and operation/error enums; inspect
  approved logs. Re-run only with bounded retries and operator review.
- Missing reference: compare exact trusted target with actual foundation.
  Do not let the model choose a different account, subnet or image.
- Unknown route or ingress: investigate actual network configuration.
  Unknown is not private or safe. Avoid changing the classification to pass.
- New release bootstrap: verify release hash, object ownership/checksum and
  exact IAM + S3 policy; verify Python 3.12 and SSM agent version.

## 13. Interview demonstration

After successful live acceptance the student can demonstrate:

> I built a least-privilege, regional AWS discovery agent using a private
> EC2 management runtime and short-lived STS discovery credentials. It uses
> bounded pagination, normalizes and validates an inventory graph, derives
> conservative route and security-group observations, rejects partial or
> stale discovery, and never acquires deployment authority.

Ask the student to explain the difference between no resources, access
denied and incomplete pagination, why a subnet can inherit the main route
table, why an AMI is regional, and why an IAM read role alone is not a
complete security policy for an AI system.

## 14. Next gate

Gate 07 — AI-backed intent and architectural reasoning (HEPH-11).
HEPHAESTUS will submit a bounded, sanitized inventory projection to the
approved Bedrock model, obtain strictly typed proposals, and deterministically
resolve them against the independently approved target and fresh snapshot.
No free-form Terraform or AWS tool calls from the model. Gate 08 loads
immutable catalog modules; Gate 09 creates real plans; Gate 10 connects
the workflow through LangGraph to AWAITING_APPROVAL. CrewAI coordination,
where needed, will be distinct from workflow state.

## References

- [EC2 DescribeRouteTables and implicit subnet association](https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_DescribeRouteTables.html)
- [VPC route tables](https://docs.aws.amazon.com/vpc/latest/userguide/VPC_Route_Tables.html)
- [DescribeVolumes and pagination](https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_DescribeVolumes.html)
- [DescribeImages and Allowed AMIs](https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_DescribeImages.html)
- [Gate 04 and Gate 05 documentation in the repository](../gates/)
