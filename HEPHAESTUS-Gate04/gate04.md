# Gate 04 — HEPHAESTUS Runtime

**Jira:** [HEPH-8](https://theowaf.atlassian.net/browse/HEPH-8) · Epic I — Autonomous Infrastructure Management

> Hephaestus builds. AEGIS protects.
>
> Intelligence is online. Deployment authority remains offline.

## 1. Mission

Launch the private Ubuntu management host, attach the sealed Gate 03 instance
profile, establish a restricted private path to AWS services, install a reviewed
software release, and perform the first real Bedrock Converse request.

This gate delivers a bounded CLI skeleton and **no autonomous planning or apply**.
There is no continuously running agent, unrestricted shell tool, deployer credential,
workload instance, SSH ingress, public IP or NAT gateway. The human operator alone
provisions the foundation.

Gate 05 introduces strict Pydantic data contracts; Gate 06 bounded inventory;
Gate 07 typed reasoning; Gates 08–10 catalog, Terraform planning and plan-only
workflow. LangGraph will own durable workflow state; CrewAI may coordinate
specialists when required. Neither is needed to prove the runtime in Gate 04.

## 2. Architecture

```mermaid
flowchart TB
  OP["Human operator — approved temporary profile"] -->|"Terraform / release upload"| AWS["AWS control plane"]
  OP -->|"Session Manager"| SSM["Systems Manager"]
  subgraph MG["Management VPC 10.40.0.0/16 — subnet 10.40.10.0/24"]
    H["Ubuntu 24.04 x86-64<br/>heph-dev-runtime<br/>IMDSv2 / encrypted gp3"]
    SG["Runtime SG: zero ingress, TLS only"]
    H --- SG
    SG --> EP["Private interface endpoints<br/>SSM, ssmmessages, STS, EC2, Bedrock Runtime"]
    SG --> GW["S3 gateway endpoint<br/>role/object-specific policy"]
  end
  SSM --> EP
  EP --> BR["Approved Amazon Bedrock model/profile"]
  EP --> STS["Regional STS / EC2 APIs"]
  GW --> REL[("Dedicated release bucket<br/>read exact archive only")]
  GW --> STATE[("Existing state bucket<br/>planner read + exact lock")]
  STS --> D["Discovery / Planner role sessions"]
  D -. "DENIED" .-> X["Deployment role<br/>quarantined"]
  subgraph W["Workload VPC 10.50.0.0/16 — unchanged"]
    W1["Private subnet A"]
    W2["Private subnet B"]
  end
```

The host accesses AWS control-plane APIs through interface endpoints. It does
not need peering or a data-plane route into the workload VPC. S3 uses a gateway
endpoint attached only to the management private route table. Regional S3 DNS
can resolve AWS addresses while the prefix-list route carries traffic to S3;
this is not a general internet route.

| Item | Gate 04 design |
|---|---|
| Image | Approved Canonical Ubuntu Server 24.04 LTS x86-64 EBS AMI |
| Instance | t3.large, standard CPU credits, single host |
| Root storage | Encrypted 30 GiB gp3, delete on termination |
| Metadata | IMDSv2 required, hop limit 1, IPv6 and metadata tags disabled |
| Administration | AWS Systems Manager Session Manager |
| Interface endpoints | ssm, ssmmessages, sts, ec2, bedrock-runtime; one AZ |
| Gateway endpoint | S3; dedicated management private route table only |
| Runtime SG | No ingress; TLS to endpoint SG and S3 prefix list only |
| Endpoint SG | TLS ingress from runtime SG only; stateful response traffic |
| Software | Python 3.12 from AMI, hashed Boto3 lock, Terraform 1.14.8 |
| Release | SHA-256 named archive, exact S3 GET, validated digest, safe extraction |
| Bedrock | One approved direct model OR geographic system profile |
| Agent credential | EC2 instance profile, bounded short-lived role assumptions |
| Deployment authority | Quarantined by Gate 03 |

A recent SSM Agent (3.3.40.0 or newer) is required for ssmmessages.
This lab assumes Python 3.12 and a recent SSM Agent preinstalled on the
official Ubuntu AMI. Verify the selected image. Do not open internet access
to fix an incompatible image; use an approved prepared image. Organization
Session Manager preferences may require KMS or logging endpoints and
additional specific IAM permissions. Do not disable mandated controls to
pass. This lab does not supply CloudWatch Logs, KMS or patch distribution
endpoints. The one-AZ runtime is not highly available.

Five interface endpoints incur hourly and data charges even if EC2 is
stopped. EC2, EBS, S3 requests/storage/versions and model tokens may also
incur costs. Review current regional pricing and budget; budget alerts are
not caps. The S3 gateway endpoint avoids the need for a NAT gateway.

## 3. Repository and state

Merge the package into your existing HEPHAESTUS repository root; preserve
all accepted gates. Review the pyproject dependency update if you already
customized it. New files include:

```text
HEPHAESTUS/
├── heph.py
├── pyproject.toml
├── config/gate04.settings.example.json
├── core/{settings,errors,session}.py
├── integrations/bedrock/client.py
├── security/iam/{gate04_policy.py,gate04-identity.patch}
├── runtime/requirements.lock
├── infra/terraform/modules/runtime/
├── infra/terraform/environments/dev/runtime/
├── scripts/operations/build_gate04_release.py
├── scripts/validation/{gate04_check,gate04_runtime_check}.py
├── tests/unit/test_gate04.py
└── gates/{gate04,gate04-testing}.md
```

| State | Ownership |
|---|---|
| dev/management/terraform.tfstate | Gate 02 VPC/subnet/route foundation |
| dev/workload-foundation/terraform.tfstate | Workload network unchanged |
| dev/identity/terraform.tfstate | Gate 03 identity, reviewed runtime grant update |
| dev/runtime/terraform.tfstate | Gate 04 runtime, endpoints and release bucket |
| dev/managed/ec2/terraform.tfstate | Future managed state, not created here |

Gate 04 extends management with new SGs, interface ENIs and an S3 route.
It does not alter Gate 02 Terraform source or workload VPC. Run strict
Gate 02 checks BEFORE extension; afterwards its no-endpoint/no-ENI checks
intentionally fail. Gate 04 independently verifies the extended management
baseline and reuses the workload-only check. Do not weaken prior checks.

Terraform 1.14.8 and AWS provider 6.66.0 remain pinned. pyproject.toml is the
canonical dependency declaration; requirements.lock is a generated fully
hashed transitive export. Python 3.12 minor is fixed by AMI; record actual
patch and AMI ID. Later gates extend the dependency declaration.

## 4. Operator preparation

All operator commands run from the Git repository root. Use an approved
short-lived human profile. Operator needs scoped permissions to manage
the runtime foundation, upload release, inspect EC2/SSM/IAM and pass
exactly the Gate 03 runtime role to EC2. The runtime has none of these
foundation administration rights. Install the Session Manager plugin and
verified uv on the workstation.

```bash
source .venv/bin/activate
aws sso login --profile heph-dev
export AWS_PROFILE=heph-dev
export HEPH_REGION=us-east-1
export HEPH_EXPECTED_ACCOUNT_ID=REPLACE_WITH_APPROVED_12_DIGIT_ID
export AWS_IGNORE_CONFIGURED_ENDPOINT_URLS=true
export AWS_EC2_METADATA_DISABLED=true
export AWS_STS_REGIONAL_ENDPOINTS=regional
export AWS_MAX_ATTEMPTS=2
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN AWS_SECURITY_TOKEN
unset TF_WORKSPACE TF_DATA_DIR TF_CLI_ARGS TF_CLI_ARGS_init TF_CLI_ARGS_plan TF_CLI_ARGS_apply
umask 077

python scripts/validation/gate01_check.py
python scripts/validation/gate02_check.py
python scripts/validation/gate03_check.py
```

Use the SSO login command only if your profile uses Identity Center. Review
Git changes. Apply the supplied compatibility patch to the two Gate 03
Python files. It adds optional release/model profile support without
changing original sealed contracts.

```bash
git apply --check security/iam/gate04-identity.patch
git apply security/iam/gate04-identity.patch
git diff -- security/iam/gate03_policy.py scripts/validation/gate03_check.py
python -m unittest discover -s tests/unit -p 'test_gate03.py' -v
python -m unittest discover -s tests/unit -p 'test_gate04.py' -v
```

If patch does not apply cleanly, compare your local customization rather
than forcing it or overwriting policies. No cloud changes are made by
this patch. It must be applied before Gate 04 preparation.

## 5. Build the verified software release

On the trusted operator workstation (Mac/Linux, Python 3.11+):

```bash
python scripts/operations/build_gate04_release.py
```

The builder downloads hash-locked wheels for Linux x86-64 Python 3.12
from the approved package index and the pinned official Terraform Linux
archive, verifies the archive SHA-256, and packages CLI/core code, host
validator, dependencies and Terraform. It does not include state, credentials,
saved plans or the very large AWS provider binary. Gate 09 will stage a
separately reviewed offline provider mirror; a binary version check does
not establish Terraform planning readiness.

Example output:

```text
RELEASE_SHA256=<64 hexadecimal characters>
RELEASE_FILE=<repo>/.heph/gate04/<digest>.tar.gz
```

Review packages, approved publishers and vulnerability advisories. A hash
does not guarantee security. The release is content-addressed rather than
asserted bit-for-bit reproducible across all hosts. No apt/pip access from
the private host. Set the actual values printed by your build:

```bash
export RELEASE_SHA256=REPLACE_WITH_BUILD_SHA256
export RELEASE_FILE="$PWD/.heph/gate04/$RELEASE_SHA256.tar.gz"
git check-ignore "$RELEASE_FILE"
```

Keep generated archives, state, credentials and raw plans out of Git.
Do not paste presigned URLs or keys into user data or Terraform state.

## 6. Approve the AMI and model

### 6.1 Ubuntu AMI

The Canonical SSM public parameter provides a regional AMI ID. Use the
human operator to resolve and independently approve it. Review image
age, patch level, Python and SSM Agent prerequisites before pinning.

```bash
aws ssm get-parameter --profile "$AWS_PROFILE" --region "$HEPH_REGION" \
  --name /aws/service/canonical/ubuntu/server/noble/stable/current/amd64/hvm/ebs-gp3/ami-id \
  --query Parameter.Value --output text
export HEPH_AMI_ID=REPLACE_WITH_APPROVED_AMI_ID
```

Preparation checks Canonical owner 099720109477, available Ubuntu Noble
amd64 EBS image, the Gate 02 management VPC/subnet/route table, required
endpoint services in its AZ, sealed Gate 03 and state-bucket controls.
Review subnet addresses, quotas, model access and organization policies
separately. If the AMI is incompatible, stop; do not open public ingress.

### 6.2 Select ONE Bedrock path

**Option A — Direct regional foundation model.**

Use the independently approved ID from Gate 01. If Gate 03 already
specified it, the model argument can be omitted. Verify Converse support.

```bash
export APPROVED_MODEL_ID=REPLACE_WITH_APPROVED_DIRECT_MODEL_ID
python scripts/validation/gate04_check.py --prepare \
  --release-file "$RELEASE_FILE" --ami-id "$HEPH_AMI_ID" \
  --model-id "$APPROVED_MODEL_ID"
```

**Option B — Geographic system-defined inference profile.**

Useful when your approved Claude model requires cross-region inference.
Review all returned destinations with the security/data-residency authority.
No global or application profiles in Gate 04.

```bash
export APPROVED_PROFILE_ID=REPLACE_WITH_APPROVED_GEOGRAPHIC_PROFILE_ID
aws bedrock get-inference-profile --profile "$AWS_PROFILE" --region "$HEPH_REGION" \
  --inference-profile-identifier "$APPROVED_PROFILE_ID" \
  --query '{Arn:inferenceProfileArn,Type:type,Status:status,Models:models[].modelArn}'
```

For example, ONLY if the reviewed actual destination list is us-east-1 and
us-west-2:

```bash
python scripts/validation/gate04_check.py --prepare \
  --release-file "$RELEASE_FILE" --ami-id "$HEPH_AMI_ID" \
  --profile-id "$APPROVED_PROFILE_ID" \
  --approved-destination us-east-1 --approved-destination us-west-2
```

Replace the example with every approved returned region. The checker
requires an active SYSTEM_DEFINED geographic profile, exact profile ARN,
source model and destination ARNs. Underlying models are authorized only
when the bedrock:InferenceProfileArn context matches. Direct destination
invocation and unapproved regions are denied. Originating invocation
remains in the approved source region; other AWS APIs remain region-bound.
If an SCP disallows a required destination, choose an approved model or
profile instead of broadening SCPs.

Preparation writes ignored runtime config (launch=false) and backend.hcl,
backs up the original sealed Gate 03 generated config, and extends that
local contract. No AWS writes. It refuses to overwrite existing generated
runtime files. Review partial local writes before any recovery.

## 7. Apply the reviewed identity extension

Only the runtime grants and boundary should change. The release permission
is GetObject on one exact digest key in a separate S3 bucket, no ListBucket,
PutObject or state-bucket read. Other role grants, trusts, boundaries and
deployment quarantine remain unchanged.

```bash
ID=infra/terraform/environments/dev/identity
RT=infra/terraform/environments/dev/runtime

python scripts/validation/gate03_check.py --config-check
terraform -chdir="$ID" plan -input=false -lock-timeout=30s -out=gate04-identity.tfplan
terraform -chdir="$ID" show gate04-identity.tfplan
```

Expected: two in-place policy updates, no added/destroyed resources.
Only after human review:

```bash
python scripts/validation/gate01_check.py
python scripts/validation/gate03_check.py --config-check
terraform -chdir="$ID" apply -input=false gate04-identity.tfplan
python scripts/validation/gate03_check.py
```

Updated sealed checker validates the policy and new model/release
simulation cases. If permissions differ, stop and reconcile rather than
loosening the boundary. IAM propagation may require time.

## 8. Stage network and release bucket

```bash
git check-ignore "$RT/gate04.generated.json" "$RT/backend.hcl" "$RT/stage.tfplan"
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" init -input=false -lockfile=readonly -backend-config=backend.hcl
terraform -chdir="$RT" workspace show
terraform -chdir="$RT" validate
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=stage.tfplan
terraform -chdir="$RT" show stage.tfplan
```

Expected **17 to add**, no EC2: six S3 resources, two SGs, three rules,
five interface endpoints, one gateway endpoint. The gateway association
installs the S3 prefix-list route in the existing management route table.
No new VPC/IGW/NAT or general outbound CIDR rule. Workspace must be default.
Review and only then apply:

```bash
python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" apply -input=false stage.tfplan
terraform -chdir="$RT" output
```

Endpoints are billable even before launch; pause only with cost approval.

### 8.1 Upload the reviewed release

When first enabling versioning, wait 15 minutes before initial object
writes, following S3 guidance. Verify bucket output and expected owner.

```bash
RELEASE_BUCKET=$(terraform -chdir="$RT" output -raw release_bucket)
CHECKSUM=$(openssl dgst -sha256 -binary "$RELEASE_FILE" | openssl base64 -A)

aws s3api put-object --profile "$AWS_PROFILE" --region "$HEPH_REGION" \
  --bucket "$RELEASE_BUCKET" --expected-bucket-owner "$HEPH_EXPECTED_ACCOUNT_ID" \
  --key "releases/$RELEASE_SHA256.tar.gz" --body "$RELEASE_FILE" \
  --server-side-encryption AES256 --checksum-algorithm SHA256 \
  --checksum-sha256 "$CHECKSUM" --if-none-match '*'
```

Recent AWS CLI v2 required. If object already exists, stop and inspect exact
checksum/version. Do not overwrite. Content-addressed and versioned does
not mean S3 Object Lock retention. The bootloader uses IMDSv2 credentials
and a fixed regional Signature V4 S3 GET, checks the complete digest
before extraction, rejects redirects, unsafe paths, links, oversized
archives and non-regular files. No keys or presigned URLs in user data.
Installs root-owned files and non-login service account heph.

## 9. Launch HEPHAESTUS

```bash
python scripts/validation/gate04_check.py --enable-launch
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=launch.tfplan
terraform -chdir="$RT" show launch.tfplan
```

Enable checks actual IAM, release bucket controls/checksum/version, private
endpoints, routes, SGs, no unexpected ENIs/instances and original workload
VPC before setting launch=true locally. Expected plan: **one EC2 instance
to add only**. Review image, profile, IMDSv2, encrypted disk, no public IP,
no key pair and no deployment privileges.

```bash
python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" apply -input=false launch.tfplan

HEPH_INSTANCE_ID=$(terraform -chdir="$RT" output -raw instance_id)
aws ec2 wait instance-status-ok --profile "$AWS_PROFILE" --region "$HEPH_REGION" \
  --instance-ids "$HEPH_INSTANCE_ID"

python scripts/validation/gate04_check.py
aws ssm start-session --profile "$AWS_PROFILE" --region "$HEPH_REGION" \
  --target "$HEPH_INSTANCE_ID"
```

An EC2 status check is not software or SSM readiness. Allow for IAM
propagation, cloud-init and SSM registration. If SSM is offline, review
endpoint status, DNS, security groups, instance profile, image agent
version and organization preferences. Do not introduce SSH or public IP.
Inspect approved console output or SSM logs for boot issues without
publishing credentials or raw user-data/logs in Jira.

## 10. First heartbeat — inside the SSM session

```bash
sudo cloud-init status --wait
sudo test -f /etc/heph/bootstrap-complete
python3 --version
sudo /opt/heph/runtime/bin/terraform version
sudo systemctl is-active snap.amazon-ssm-agent.amazon-ssm-agent.service || \
  sudo systemctl is-active amazon-ssm-agent.service

sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
  /usr/local/bin/heph identity
```

Illustrative identity result:

```json
{"status":"IDENTITY_VERIFIED","role":"heph-dev-runtime","region":"us-east-1"}
```

The CLI checks SDK credentials actually come from EC2 IAM role delivery,
then verifies regional STS and expected role/account. Settings are
root-owned, not group/world writable. No static keys or custom endpoints.

```bash
sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
  /usr/local/bin/heph heartbeat
```

One fixed benign prompt, one attempt, bounded timeout, max 64 output
tokens, no tools, no shell. The response is data, never instructions.
Illustrative output (actual token counts depend on model):

```json
{"status":"ONLINE","expected_phrase":true,"input_tokens":19,"output_tokens":6}
```

A valid text response with a different phrase still demonstrates successful
inference; expected_phrase=false is an honest result. An API error is a
failed heartbeat. Review entitlement, Converse compatibility, destination
approvals, SCP, IAM and endpoints rather than switching to an unapproved
model.

**HEPHAESTUS ONLINE.** It has a heartbeat but cannot deploy anything.

## 11. Actual host authorization proof

Run from the same private host as heph; this invokes another bounded
billable heartbeat.

```bash
sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
  PYTHONPATH=/opt/heph/runtime/vendor:/opt/heph/runtime \
  /usr/bin/python3 -B /opt/heph/runtime/scripts/validation/gate04_runtime_check.py
```

| Test | Expected |
|---|---|
| Python/Terraform | 3.12 / 1.14.8 |
| IMDSv1 tokenless instance-id request | 401 |
| SDK credential source/STS role | Actual EC2 runtime profile |
| Runtime assumes discovery/planner | Allow |
| Runtime assumes deployment/verifier | AccessDenied |
| Runtime CreateVpc DryRun | UnauthorizedOperation |
| Discovery/planner DescribeVpcs | Both expected VPCs |
| Discovery/planner CreateVpc DryRun | UnauthorizedOperation |
| Discovery/planner assumes deployment | AccessDenied |
| Planner HEAD workload state | Allow |
| Planner HEAD identity state | Deny |
| Discovery HEAD workload state | Deny |
| Bedrock Converse | Bounded text response |

Every mutation test uses DryRun even if misconfigured. No state bodies,
writes, lock mutations, arbitrary command execution or deployment. Unrelated
timeouts/errors do not pass a denial. Actual S3 endpoint policy may contribute
to denial; separate Gate 03 simulation evaluates IAM.

Return to workstation:

```bash
exit
python scripts/validation/gate04_check.py
terraform -chdir="$RT" plan -input=false -detailed-exitcode -lock-timeout=30s
terraform -chdir="$ID" plan -input=false -detailed-exitcode -lock-timeout=30s
```

Read-only operator audit checks instance/profile, IMDSv2, EBS, SSM online,
endpoint services/policy, exact routes and SGs, no IGW/NAT/peering/VPN/TGW,
no unexpected ENIs and unchanged workload VPC. Exit 0 for each no-op plan;
2 is drift, not approval to auto-apply; 1 failure.

## 12. Teardown and recovery

Retain the runtime for subsequent gates. Stopping EC2 leaves EBS and five
interface endpoints billable. Before full teardown confirm no consumers.
The release bucket is versioned and force_destroy=false: inspect and
export required release/evidence versions to approved secure retention.
Only an authorized administrator may delete approved object versions and
delete markers from the exact release bucket. Never force-delete or touch
the state bucket. An attempted Terraform destroy on a nonempty bucket
may partially remove resources. Once the release bucket is empty:

```bash
python scripts/validation/gate01_check.py
terraform -chdir="$RT" plan -destroy -input=false -lock-timeout=30s -out=teardown.tfplan
terraform -chdir="$RT" show teardown.tfplan
# Review exact Gate 04 scope before apply:
terraform -chdir="$RT" apply -input=false teardown.tfplan
terraform -chdir="$RT" state list
```

Verify runtime and endpoints removed and Gate 02 isolation restored.
IAM extension remains until the human restores the protected
gate03.generated.json.gate04-before contract and applies a reviewed
identity-only rollback. Keep the backward-compatible source patch and
re-run sealed Gate 03 checks. Never delete Gate 02 network/state or Gate 03
identity foundation while consumers remain. Recreate with reviewed
digest/AMI/model/state values and fresh plans.

## 13. Residual risks

- Endpoint policy/SG/IAM restrict AWS paths; they are not a full application
  firewall. Interface endpoint policies default to service access; DNS and
  metadata remain local pathways. No claim of full exfiltration prevention.
- IMDSv2 hop limit 1 reduces some metadata risks, not local-process credential
  abuse. Non-login heph and root-owned code are not execution sandboxing.
  agentsh and Pipelock arrive in Epic II.
- Digest checks protect integrity relative to trusted operator approval;
  not proof of vulnerability-free packages. Keep operator identity and
  policy/source/state protected; review AMI/SDK/TF patch levels.
- SSM grants human administrators powerful access. Apply organizational
  audit/session policies and independent human identity controls.
- Geographic inference can route to every authorized destination. Re-review
  the returned profile destinations and SCPs when they change.
- No model output grants infrastructure authorization. Pydantic, catalog,
  deterministic planning and durable state arrive in subsequent gates.

## 14. Definition of Done

- [ ] Prior gates accepted, approved sandbox/AMI/model/profile/digest.
- [ ] Identity patch reviewed; only runtime grants/boundary updated.
- [ ] Separate remote state, pinned dependencies and signed provider lock.
- [ ] Stage and launch plans independently reviewed and applied by human.
- [ ] Release checksum/version and cloud-init verified; runtime code installed.
- [ ] Private Ubuntu host online through SSM, no public IP/SSH.
- [ ] IMDSv2, profile, EBS, TLS endpoints and workload isolation verified.
- [ ] Real Bedrock heartbeat and token usage recorded.
- [ ] Actual runtime role assumptions and denial tests passed.
- [ ] No-op plans/cost/teardown reviewed; no secrets or raw state published.
- [ ] Instructor accepts HEPH-8; no claim of autonomous planning/deployment.

## 15. SpeechOPS

Explain why a private subnet alone does not provide AWS API connectivity;
why five private interface endpoints differ from an S3 gateway endpoint;
why AWS API access does not require VPC peering; why IMDSv2 is not process
isolation; why an offline verified software release matters; why exact
release-object read is not state write authority; why model response is
not authorization; and why live role denial is better evidence than a
screenshot of a policy.

Interview framing (after passing):

> I deployed an isolated AI management runtime on AWS with private service
> endpoints, hash-verified software, IMDSv2 instance-profile credentials,
> narrowly scoped role assumptions and bounded Bedrock inference. I
> verified the real runtime could inspect its environment but could not
> grant itself infrastructure deployment authority.

**Next:** Gate 05 — Schemas and Data Contracts ([HEPH-9](https://theowaf.atlassian.net/browse/HEPH-9)).
Pydantic is the boundary between untrusted model output and deterministic
tooling. HEPHAESTUS has a voice. Now it needs a grammar.

## References

- [SSM VPC endpoints](https://docs.aws.amazon.com/systems-manager/latest/userguide/setup-create-vpc.html)
- [SSM message APIs and agent versions](https://docs.aws.amazon.com/systems-manager/latest/userguide/systems-manager-setting-up-messageAPIs.html)
- [Bedrock VPC endpoints](https://docs.aws.amazon.com/bedrock/latest/userguide/vpc-interface-endpoints.html)
- [Geographic Bedrock inference](https://docs.aws.amazon.com/bedrock/latest/userguide/geographic-cross-region-inference.html)
- [EC2 metadata options](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/configuring-instance-metadata-options.html)
- [Canonical AWS documentation](https://documentation.ubuntu.com/aws/)
- [Terraform S3 backend](https://developer.hashicorp.com/terraform/language/backend/s3)
- [S3 versioning propagation](https://docs.aws.amazon.com/AmazonS3/latest/userguide/versioning-workflows.html)
