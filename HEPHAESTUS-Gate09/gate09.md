# Gate 09 — HEPHAESTUS Blueprint: Deterministic Terraform Planning

**Project:** HEPHAESTUS (HEPH) · **Epic I:** Autonomous Infrastructure Management  
**Jira:** [HEPH-13](https://theowaf.atlassian.net/browse/HEPH-13)  
**Execution:** Real, saved Terraform plan for the approved private EC2 reference workload  
**Prerequisites:** Gates 01–08 accepted, including actual private runtime and native Terraform validation.

> Gate 04 gave HEPHAESTUS a voice. Gate 05 gave it a grammar.
> Gate 06 gave it eyes. Gate 07 gave it a mind. Gate 08 gave it
> engineering knowledge. Gate 09 gives it the ability to simulate
> an infrastructure change before it happens.
>
> A successful plan is not an approval. It is a proposed change.

## 1. Mission

Turn the existing controlled English request, verified live AWS discovery,
typed desired state and Git-pinned catalog into an actual saved Terraform
plan. Use the independently verified temporary planner identity and
exact Amazon S3 managed-state backend. Reject any plan other than the
single approved EC2 creation; preserve the binary and a redacted typed
summary in a private local evidence directory.

**Gate 09 ends at PLAN_VALIDATED.** Gate 10 owns the durable LangGraph
workflow through AWAITING_APPROVAL. Independent policy and authorization
arrive later; only the isolated execution worker in Epic III may apply a
specifically approved plan. The Gate 03 deployment role remains quarantined.

The Gate 09 planning feature is distinct from the human-operated
management-runtime replacement and one-time empty-state seed below.
Those setup operations are explicitly authorized operator actions, not
actions of HEPHAESTUS.

| Actor | Function |
|---|---|
| Runtime role | Earlier model inference, verified discovery and planner assumption |
| Discovery role | Bounded read-only AWS inventory |
| Planner role | Exact state reads, lockfile lifecycle and approved AWS reads |
| Terraform Agent | Gate 08 deterministic config renderer |
| Validation Agent | Fixed Terraform toolchain, plan JSON verification, evidence |
| Human operator | Review catalog, seed initial state, authorize runtime rotation |
| Deployment role | Quarantined; no assumption or workload writes |

## 2. Architecture

~~~mermaid
flowchart TD
  H["Human request"] --> I["Gate 07 intent"]
  I --> D["Gate 06 discovery role"]
  D --> A["Gate 07 architecture"]
  A --> C["Gate 08 approved catalog + deterministic renderer"]
  C --> V["Rebuild configuration + bind exact backend"]
  V --> P["Verified 900-second planner role"]
  P --> S["Versioned encrypted S3 initial managed state<br/>Read state; lock lifecycle only"]
  P --> T["Pinned Terraform 1.14.8<br/>Offline AWS provider 6.66.0"]
  T --> INIT["init + validate"]
  INIT --> PLAN["plan -detailed-exitcode -out=review.tfplan"]
  PLAN --> SHOW["show -json (private, in memory)"]
  SHOW --> CHECK{"Exactly one approved create?<br/>Critical attributes known and matched?<br/>State unchanged, lock absent, inventory fresh?"}
  CHECK -->|No| STOP["Reject · no published plan"]
  CHECK -->|Yes| ART["PLAN_VALIDATED<br/>Saved binary + SHA-256 + redacted summary"]
  ART --> G10["Gate 10 · AWAITING_APPROVAL"]
  P -. "DENIED" .-> NO["Apply / state write / deployer assumption"]
~~~

The same model remains advisory. There is no new LLM invocation for
Terraform planning or JSON analysis. CrewAI can coordinate specialists
later; LangGraph owns durable lifecycle state and approval resumption,
not the authoritative state of the infrastructure. Gate 09 is a
synchronous private diagnostic, not yet a multi-user orchestration engine.

## 3. State and identity boundaries

The existing Gate 03 IAM boundary and Gate 04 S3 gateway endpoint already
allow the planner to read the exact managed state and create/remove only
its .tflock object. The state bucket is versioned, AES256 encrypted,
private, same-account and TLS-only. The independent operator verifies
the earlier foundation and identity seals.

| Setting | Value |
|---|---|
| State bucket | heph-dev-tfstate-ACCOUNT-REGION |
| State key | dev/managed/ec2/terraform.tfstate |
| Native lock key | dev/managed/ec2/terraform.tfstate.tflock |
| Workspace | default |
| Workspace key prefix | heph-no-workspaces |
| Encryption | SSE-S3 (AES256), encrypt=true |
| Locking | use_lockfile=true; no DynamoDB |
| Scope | Independently approved account and region |
| Planner session | Exact heph-dev-planner STS role, 900 seconds |

The planner confirms the real runtime role identity from the protected
EC2 instance profile, assumes the exact Gate 03 planner role, and confirms
that temporary STS identity before proceeding. No caller-supplied role,
profile, endpoint, account, region or backend path is accepted.
The provider and S3 backend get only the temporary planner credentials
in their child-process environment, with metadata disabled and no
credential files, profiles, proxies, TF_VARs, CLI argument injection,
token helpers, custom endpoints or direct registry installation inherited.

The runtime is still one management host and the planner shares its OS
user. These are **separate cloud principals and a restricted cooperative
subprocess design, not an independent OS sandbox**. A compromised same-UID
process could access its sibling environment or ask the runtime identity
for allowed credentials. Agentsh, Pipelock, a separate execution principal
and independent evidence controls belong to later gates. IAM remains
indispensable; a plan-only command allowlist alone is not a security
boundary against arbitrary host code execution.

### 3.1 Initial state bootstrap — explicit human action

Gate 03 anticipated that first initialization might require a state write.
The managed state was deliberately not created by earlier gates.
The planner must not be given state-write permission to make Terraform
initialize successfully.

The human operator seeds an empty Terraform version 4 state once, with
Terraform version 1.14.8, serial 0, randomly generated lineage UUID, no
outputs or resources. This is a management metadata write, not a workload
deployment. The supplied script checks earlier identity/network/bucket
seals, exact state prefix and lock absence; if a current state exists it
verifies it without replacement. If the key is absent, it also checks
previous versions/delete markers and refuses to recreate historical state.
The initial put is conditional (If-None-Match: *), same bucket owner,
AES256; it must never overwrite a state created concurrently.

Use an independently approved named human operator profile with the
existing setup privileges. Do not grant the planner additional access.
Run the seed only before the first managed workload exists; use an
exclusive lab maintenance window with no plan/state operation in flight.
If state is nonempty, different version/serial, deleted, or a lock exists,
stop and investigate with the instructor. Never reset or delete state,
ignore locking, or force-unlock to get this gate to pass.

### 3.2 Planner checks at runtime

Before initializing the backend, the planner checks exact lock prefix
with ListObjectsV2 and requires no current lock. It reads only the
managed state (maximum 64 KiB), requires valid empty state, SSE-S3,
non-null version ID and ETag. After successful plan validation and
lock release, it repeats the checks and compares state object version,
ETag and SHA-256 of the actual state bytes.

A version change—even with identical state contents—rejects the plan.
This is evidence of unchanged current state at two observations, not a
distributed transaction or proof nobody changed-and-restored it between
observations. Terraform's native lock coordinates the plan; the local
non-blocking flock prevents simultaneous requests within this host.
The gate requires serial 0 and empty resources because the initial
catalog reference is a create-only exercise, not drift remediation.

No S3 PutObject or DeleteObject against the state object occurs in the
planner code. Terraform's backend can write or delete only the exact
lockfile, as permitted by IAM and endpoint policy. No force-unlock,
state rm, state push, apply, import, destroy, refresh-only, target, or
user-selected flags are available to the planner.

## 4. Provider distribution — no Internet in the private runtime

Gate 08 pinned Terraform 1.14.8 and hashicorp/aws 6.66.0 and left the
provider distribution unresolved. Gate 09 delivers the original Linux
amd64 provider ZIP as part of the verified release archive.

The human workstation downloads from the exact official HTTPS URL:

    https://releases.hashicorp.com/terraform-provider-aws/6.66.0/terraform-provider-aws_6.66.0_linux_amd64.zip

The Linux amd64 package SHA-256 (also present as zh: in the reviewed
Gate 08 dependency lock) is:

    156fe7164a3d26ef6b35734c43e99fb198df90575ed897d1182b8e930b8cd523

The fetcher and builder verify exact hash, regular file and bounded size.
The original package and lockfile are included in the content-addressed
release; the human rotation inspector checks both again. Runtime verifies
root ownership and the exact protected paths, verifies the ZIP against
the pinned digest/lock, and refuses any additional provider file.

~~~text
/opt/heph/runtime/
├── bin/terraform
├── config/gate09.terraform.rc
└── provider-mirror/
    └── registry.terraform.io/hashicorp/aws/
        └── terraform-provider-aws_6.66.0_linux_amd64.zip
~~~

The CLI config allows only the local filesystem mirror:

~~~hcl
disable_checkpoint = true
provider_installation {
  filesystem_mirror {
    path = "/opt/heph/runtime/provider-mirror"
    include = ["registry.terraform.io/hashicorp/aws"]
  }
}
~~~

No direct installation, network mirror, dev_overrides, plugin cache,
arbitrary provider binary, new provider version or remote module.
Terraform initializes with -lockfile=readonly, and verifies the
approved package against the existing lockfile. The original ZIP is
kept packed because the executable is large. Terraform unpacks it into
the isolated work directory during init.

The Gate 09 release builder/rotation/runtime object limit increases
from 150 MiB to 400 MiB compressed; the bootstrap expanded archive
limit remains 512 MiB because the provider is still packed. The tested
release is approximately 221 MiB compressed. The provider unpacks to
approximately 822 MiB during each plan. The existing 30 GiB encrypted
runtime disk is retained. Allow adequate free disk, memory and time;
do not embed an uncompressed provider into the release. The earlier
runtime instance will be replaced, not patched over SSM.

This is a hash-pinned distribution from an exact official package and
previous reviewed lockfile. Do not confuse it with a new independent
signature verification performed on the private host. Terraform's local
mirror may label installation "unauthenticated" because it does not
retrieve origin signing metadata. No checksum bypass is permitted.

## 5. Bind the final Terraform configuration

Gate 08 generated a six-file configuration with an intentionally
unbound S3 backend: {"s3": {}}. Gate 09 reconstructs the same configuration
from the original typed request, inventory, desired state, protected
target and verified catalog. It checks the Gate 08 module selection and
configuration digests and then binds the actual backend independently.

~~~json
{
  "terraform": {
    "backend": {
      "s3": {
        "bucket": "heph-dev-tfstate-111111111111-us-east-1",
        "key": "dev/managed/ec2/terraform.tfstate",
        "region": "us-east-1",
        "encrypt": true,
        "use_lockfile": true,
        "workspace_key_prefix": "heph-no-workspaces",
        "allowed_account_ids": ["111111111111"]
      }
    }
  }
}
~~~

Illustrative fake account, backend fragment only. The root provider still
uses exact region and allowed account IDs, and the module source is
./module. No secrets in either configuration.

The backend binding causes the exact configuration manifest and SHA-256
to change. The result reports the Gate 08 unbound_config_sha256 and the
actual bound config_sha256. PlanArtifact.config_sha256 refers to the
bound bytes, not the preliminary configuration. The Gate 10 durable
CONFIG_GENERATED state must use the final **bound** config hash for a
planning path; it must never rewrite a previously checkpointed hash to
make PLAN_VALIDATED pass. The earlier unbound render hash is recorded
separately in the receipt.

The six exact files are materialized into a private temporary directory
on encrypted EBS. Check paths and content before Terraform, after init,
after validation and after plan inspection. Reject added override files,
.tfvars, state files, changed module source or provider lock. Only
Terraform's working metadata, isolated home/tmp and saved plan may be
additional expected root entries. Credentials live in the bounded child
environment; no human or runtime credentials are inherited.

## 6. Fixed Terraform command contract

The binary is always /opt/heph/runtime/bin/terraform; a fixed argument
array is used, never a shell expression or LLM-generated invocation.

| Step | Exact operation | Expected exit |
|---|---|---:|
| 1 | version -json | 0 |
| 2 | init -input=false -lockfile=readonly -no-color | 0 |
| 3 | validate -json | 0 plus valid=true and error_count=0 |
| 4 | plan -input=false -no-color -detailed-exitcode -lock-timeout=10s -out=review.tfplan | 2 |
| 5 | show -json review.tfplan | 0 |

Terraform plan -detailed-exitcode uses 0 for no changes, 1 for error and
2 for a successful nonempty change plan. This gate demands 2. No-op is
not the reference case; never turn exit 1 into success.

The planner enforces per-command time bounds (15, 120, 60, 120, 45
seconds) and an overall 240-second monotonic planning deadline. The
outer diagnostic including two model calls has a 480-second alarm.
Terraform output combined stdout/stderr is limited to 16 MiB per
command, read without shell through a bounded pipe selector; the
process group is killed on timeout or excess. The maximum saved plan
is 16 MiB and the state input is 64 KiB. Temporary files are cleaned
normally; forced host termination can leave work dirs/lock objects.
Inspect and resolve only through the authorized human recovery procedure.
Never automatically force-unlock, retry indefinitely or bypass validation.

Gate 06/07 snapshot freshness remains 300 seconds from capture and 120
seconds maximum capture duration; it is rechecked before actual plan
and before artifact publication. A slow provider install or service
failure may therefore stop the gate rather than silently accept stale
observations. Use a fresh approved request after resolving the issue.
No automatic replan is performed.

## 7. Deterministic plan validation

Terraform show -json can include sensitive data even when console output
is redacted. It remains inside the process; the LLM never sees it, and
the CLI does not print it. No raw Terraform stdout/stderr is returned.
The validator checks known reference-case fields rather than trusting a
model to assess them.

| Validation | Required result |
|---|---|
| Terraform format and version | Supported JSON 1.x subset; Terraform 1.14.8 |
| Plan status | Complete, applyable, not errored |
| Resource changes | Exactly one managed aws_instance creation |
| Address/provider | module.workload.aws_instance.this; registry.terraform.io/hashicorp/aws |
| Existing state | No prior managed resources |
| Planned resource set | Exactly the single reference address |
| Other changes | No drift, deferred changes, outputs, action invocations, import, move or replace |
| Checks | Any reported variable/check instances must pass |
| Selection | Exact validated AMI, subnet, SG, instance type and synthetic name |
| Networking | No public IPv4, source/destination check enabled |
| Storage | Encrypted gp3, requested integer size, delete-on-termination |
| Metadata | IMDSv2, hop limit 1, IPv6 and metadata tags disabled |
| Monitoring | Detailed monitoring enabled |
| Tags | Exact instance and volume tags from approved module |
| CPU credit mode | Standard |
| Unsupported fields | No known nonempty key pair, instance profile or user data |
| Critical unknowns | Reject unknown or omitted explicitly required security/selection values |
| Plan integrity | Same exact binary digest before and after inspection |
| State integrity | Exact same current version, ETag and bytes; no residual lock |
| Fresh inventory | Verified again immediately before publication |

Computed IDs, private IP addresses and other provider outputs can be
unknown until create; the verifier does not need those to validate the
proposal. Unspecified provider-computed fields may be unknown, but the
exact catalog does not configure key pairs, instance profiles or user
data; any known nonempty such value is rejected. This is not a full
compliance engine, proof of every actual future EC2 setting or a global
security verdict. Independent policy and post-deployment verification
must still inspect the exact plan and observed resources.

Provider compatibility is part of live acceptance. If the pinned
provider represents a critical value as unknown or unexpected, **stop**.
Investigate the raw plan securely with the authorized instructor and
review the contract rather than weakening validation to force a pass.

## 8. Plan artifact and evidence

A validated plan is published only after every check passes, in a
private heph-owned directory created by cloud-init:

~~~text
/var/lib/heph/gate09/
└── plans/
    └── plan-<32 hex>/
        ├── <plan SHA-256>.tfplan
        ├── summary.json
        ├── artifact.json
        ├── receipt.json
        ├── config-manifest.json
        └── module-selection.json
~~~

Directories mode 0700, files 0600. The planner stages all six files
privately then renames the validated directory. A rejected plan is never
published as a valid artifact; temporary work is deleted on normal exit.
The original Gate 05 PlanArtifact and PlanSummary schemas are used
unchanged: plan ID, source commit (reviewed catalog commit), exact
bound config and plan hashes, module selection and summary hashes,
versioned toolchain and exact backend key. No changes are authorized.

The local receipt links the release digest, provider ZIP digest, catalog
revision, unbound and bound configuration hashes, artifact hash and
a digest of the state fingerprint. It explicitly marks integrity
LOCAL_UNVERIFIED and deployment_authorized=false. The local plan is
stored on the disposable runtime EBS volume. It is **not** an independently
protected object-store artifact or digitally signed approval; a same-UID
process can modify local files. The logical artifact key is relative
to /var/lib/heph/gate09, not an S3 object. No new artifact upload privilege
is introduced. Gate 10 and Epic II establish durable workflow evidence
and independent artifact integrity/authorization. Do not move or apply
a saved plan manually. Retain only sanitized summaries as coursework;
raw plan binaries can contain sensitive account and configuration data.

## 9. Repository additions and offline acceptance

~~~text
HEPHAESTUS/
├── agents/validation_agent.py
├── core/
│   ├── planner_session.py
│   ├── planner_toolchain.py
│   ├── plan_validation.py
│   └── planning_flow.py
├── schemas/planner.py
├── patches/gate09-planner.patch
├── scripts/
│   ├── operations/
│   │   ├── fetch_gate09_provider.py
│   │   ├── seed_gate09_state.py
│   │   ├── build_gate09_release.py
│   │   └── rotate_gate09_release.py
│   └── validation/
│       ├── gate09_check.py
│       └── gate09_runtime_check.py
├── tests/unit/test_gate09.py
└── gates/
    ├── gate09.md
    └── gate09-testing.md
~~~

Merge into the existing repository with Gates 01–08 and earlier
incremental patches. Gate 09 extends heph.py with plan only; increases
the release-size bound in the existing Gate 06 builder/rotation and
Gate 04 checker/bootstrap paths (Gate 04 historic build limit retained);
and creates the protected local working/artifact directory at bootstrap.
The previously deployed instance is unchanged until the human rotation.
No IAM grant or network endpoint rule is broadened.

~~~bash
git status --short
git apply --check patches/gate09-planner.patch
git apply patches/gate09-planner.patch

uv venv --python 3.12 .venv-gate09
uv pip install --python .venv-gate09/bin/python --require-hashes --only-binary :all: \
  -r runtime/requirements.lock -r runtime/gate05-requirements.lock
source .venv-gate09/bin/activate

python scripts/validation/gate09_check.py
python scripts/validation/gate08_check.py
python scripts/validation/gate07_check.py
python scripts/validation/gate06_check.py
python scripts/validation/gate05_check.py check
python -m unittest discover -s tests/unit -p 'test_gate0[34].py' -v
~~~

Expected:

~~~json
{"status":"GATE09_OFFLINE_PASS","tests":52,"aws_called":false,"live_terraform_plan":false,"deployment_authorized":false}
~~~

Require all 183 earlier Python tests as well (235 total). The new
tests exercise the actual deterministic contracts, synthetic plan JSON,
mocked cloud and subprocess responses, state identity/locking, strict
create-only verification, credential environment, concurrency, stale
inventory, worktree tampering, plan digest and private artifact
publication. They are not cloud plan evidence.

Complete Gate 08 native validate and mocked Terraform tests on your
approved workstation before the live gate. This authoring environment
verified a real offline saved Terraform plan using the built-in
terraform_data resource, validated version-4 empty state decoding,
and verified the packed AWS-provider mirror; AWS provider local RPC
was blocked here. No real AWS EC2 plan or Bedrock request was made.

Review the Gate 09 code, patch, provider checksum, and earlier catalog
and lockfile in the normal repository change control. Commit the new
files and patched sources through your independent review process.
Do not commit .heph, .venv-gate09, binaries, state, local configs or plans.
Set CATALOG_REVISION to the full reviewed Git commit containing the
exact Gate 08 catalog (either the earlier approved revision if bytes
are unchanged, or the independently reviewed new full commit). The build
checks the exact catalog bytes against that commit and the release
SHA-256 covers all packaged source. Neither hash alone proves approval.

~~~bash
export CATALOG_REVISION=REPLACE_WITH_FULL_REVIEWED_COMMIT_SHA
git show --stat "$CATALOG_REVISION"
git ls-tree -r "$CATALOG_REVISION" -- infra/terraform/catalog
~~~

## 10. Live release deployment — human operator only

**Important: the management EC2 instance is disposable. This operation
terminates and recreates the Gate 08 runtime, including its root volume.**
Preserve only independently reviewed, sanitized evidence before replacing
it. Do not use this procedure on a stateful or production host. Expect a
maintenance window. No workload resources, state objects or network
foundations may be destroyed. The separate human empty-state seed below
creates only a previously nonexistent managed-state metadata object.

The Gate 08 live acceptance must already have passed. Verify that your
existing approved Bedrock model/profile supports text-only Converse with
system messages. Do not widen model permissions or change profile to
make this gate pass.

The exact release digest appears in the runtime IAM grants/boundary,
S3 gateway endpoint policy, user data and local generated settings.
Do not install pip packages or copy code over the private runtime. Do not
widen the old exact-object policy to a wildcard. Rotate the release while
the runtime is absent and then boot a newly verified image.

### 10.1 Verify prerequisites and generate approved target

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
# Human-only first-time metadata write. Review account and absent managed state.
python scripts/operations/seed_gate09_state.py --confirm-new-empty-state
STATE_BUCKET="heph-dev-tfstate-$HEPH_EXPECTED_ACCOUNT_ID-$HEPH_REGION"
# Privately record the initial version ID and ETag for later comparison.
aws s3api head-object --profile "$AWS_PROFILE" --region "$HEPH_REGION" \
  --bucket "$STATE_BUCKET" --expected-bucket-owner "$HEPH_EXPECTED_ACCOUNT_ID" \
  --key dev/managed/ec2/terraform.tfstate
python scripts/operations/rotate_gate09_release.py prepare-target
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
cat .heph/gate09/target.json
git check-ignore .heph/gate09/target.json
~~~

If git check-ignore fails, add .heph/ and .venv-gate09/ to local Git
exclude before proceeding. Do not commit account-specific target
metadata, release binaries, state, plans or local configurations.
The target file must agree exactly with the reviewed workload foundation,
approved account/region and Gate 04 AMI. Stop on any mismatch.

### 10.2 Build the new content-addressed archive

~~~bash
python scripts/operations/fetch_gate09_provider.py
python scripts/operations/build_gate09_release.py \
  --target-file .heph/gate09/target.json \
  --catalog-revision "$CATALOG_REVISION" \
  --provider-zip .heph/gate09/provider/terraform-provider-aws_6.66.0_linux_amd64.zip

export RELEASE_SHA256=REPLACE_WITH_ACTUAL_BUILD_SHA256
export RELEASE_FILE="$PWD/.heph/gate09/$RELEASE_SHA256.tar.gz"
git check-ignore "$RELEASE_FILE"
~~~

The trusted build uses both earlier hash-locked dependency files (12
packages) and Linux x86-64 Python 3.12 wheels, plus the original pinned
Terraform 1.14.8 binary and checksum. It packages explicit source files,
not the entire repository or operator environment. The target, reviewed catalog, validation code, packed provider ZIP and mirror
configuration are included in the digest. Use approved package and binary sources. The
release is content-addressed but not asserted bitwise reproducible.

### 10.3 Upload the new release object before rotation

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

### 10.4 Pause and remove only the old runtime instance

~~~bash
python scripts/operations/rotate_gate09_release.py pause
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate09-pause.tfplan
terraform -chdir="$RT" show gate09-pause.tfplan
~~~

Expected: 0 add, 0 change, **1 destroy** (module.runtime.aws_instance.runtime[0]).
Root disk deletion follows the existing instance lifecycle. No endpoint,
security group, S3 bucket, policy or other resource deletion. If any other
resource change appears, stop and reconcile. Do not use targeted destroy or
forceful state manipulation to make the count fit. Reconfirm account,
default workspace and the exact reviewed saved plan before applying.

~~~bash
python scripts/validation/gate01_check.py
terraform -chdir="$RT" apply -input=false gate09-pause.tfplan
~~~

Wait until the old instance terminates and its ENI is gone. The endpoints
remain active and billable. The rotate command independently verifies the
paused baseline; if eventual consistency causes a failure, wait and
recheck. Do not broaden permissions to get past the check.

### 10.5 Rotate the two local configurations

~~~bash
python scripts/operations/rotate_gate09_release.py rotate --release-file "$RELEASE_FILE"
python scripts/validation/gate04_check.py --config-check
~~~

This command performs read-only AWS verification and local configuration
writes only; it does not apply infrastructure. It rechecks the current
sealed IAM, old release and paused network, recomputes the expected
target from the verified workload baseline, reads the target and verifies the catalog pin/content and provider ZIP inside
the new archive, verifies its new object checksum and recompiles the
identity with only the release digest changed. Local backups under
.heph/gate09/ are created exclusively. The two local rewrites are not a
transaction. If any step fails, stop and inspect backups and actual
cloud state. Do not rerun blindly, reset state or apply with mismatched
digests. Restore reviewed matching config only after checking the actual
IAM and endpoint state; never restore an old policy during a live rotation.

### 10.6 Review and apply exact policy changes

Identity first; only the runtime permission boundary and inline grants
should change, with discovery/planner/verifier/deployment unchanged.

~~~bash
terraform -chdir="$ID" plan -input=false -lock-timeout=30s -out=gate09-identity.tfplan
terraform -chdir="$ID" show gate09-identity.tfplan
~~~

Expected 0 add, 2 change, 0 destroy: aws_iam_policy.boundary["runtime"]
and aws_iam_role_policy.grants["runtime"]. Only the exact release
object ARN in the allow and/or matching deny outside the approved object
should change. Review model and role permissions and quarantine.
Only after these checks:

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate03_check.py --config-check
terraform -chdir="$ID" apply -input=false gate09-identity.tfplan
python scripts/validation/gate03_check.py
~~~

Now rotate the S3 gateway endpoint policy while launch=false:

~~~bash
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate09-endpoint.tfplan
terraform -chdir="$RT" show gate09-endpoint.tfplan
~~~

Expected 0 add, 1 change, 0 destroy:
module.runtime.aws_vpc_endpoint.s3, exact release object only.
Planner state/lock rules, route tables and endpoint attachments unchanged.
No runtime instance, no network opening.

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" apply -input=false gate09-endpoint.tfplan
~~~

IAM and endpoint policy propagation can take time. Stop on any unexpected
change or policy mismatch. Always review saved plans before applying;
this lab does not authorize arbitrary Terraform operations.

### 10.7 Relaunch the private runtime

~~~bash
python scripts/validation/gate04_check.py --enable-launch
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate09-launch.tfplan
terraform -chdir="$RT" show gate09-launch.tfplan
~~~

Expected one EC2 add only (same private placement, same profile, approved
AMI, IMDSv2, encrypted root, no public IP, digest-bound verified release).
Review and apply only the exact plan.

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" apply -input=false gate09-launch.tfplan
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

## 11. HEPHAESTUS generates its first real plan — inside SSM

Wait for the private host to finish release verification and bootstrapping.

~~~bash
sudo cloud-init status --wait
sudo test -f /etc/heph/bootstrap-complete
sudo stat -c '%a %U %G' /var/lib/heph/gate09
sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
  /usr/local/bin/heph catalog
~~~

Require directory mode 700, heph ownership and reviewed catalog digests.

### 11.1 Positive live acceptance

For formal acceptance you can skip the separate CLI demo in section 11.2
and run this checker (one complete two-call reasoning/plan invocation).
The existing Gate 04 checker makes one billable heartbeat and verifies
real runtime/discovery/planner identities, deny on dry-run mutation,
deployment role denial and state isolation. The Gate 06 checker verifies
the actual workload baseline.

~~~bash
sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
  PYTHONPATH=/opt/heph/runtime/vendor:/opt/heph/runtime \
  /usr/bin/python3 -B /opt/heph/runtime/scripts/validation/gate04_runtime_check.py

sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
  PYTHONPATH=/opt/heph/runtime/vendor:/opt/heph/runtime \
  /usr/bin/python3 -B /opt/heph/runtime/scripts/validation/gate06_runtime_check.py

sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
  PYTHONPATH=/opt/heph/runtime/vendor:/opt/heph/runtime \
  /usr/bin/python3 -B /opt/heph/runtime/scripts/validation/gate09_runtime_check.py
~~~

Expected final marker:

    GATE09_LIVE_PLAN_PASS; local unverified plan, no approval or apply

This is actual live AWS and Bedrock acceptance only when the preceding
commands really complete on the student's private runtime. A real
Terraform plan queries the actual provider/backend and creates/removes
the lock object; it does not create the EC2 instance.

### 11.2 Interactive demonstration (optional; two additional model calls)

~~~bash
printf '%s\n' 'Create one private Ubuntu 24.04 EC2 instance named heph-demo using t3.micro with 30 GiB encrypted EBS, IMDSv2 required, and monitoring enabled.' | \
  sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
    /usr/local/bin/heph plan
~~~

Expected illustrative abbreviated summary; not a live result:

~~~json
{
  "status": "PLAN_VALIDATED",
  "stages": [
    "INTENT_VALIDATED",
    "DISCOVERED",
    "DESIGN_PROPOSED",
    "MODULE_SELECTED",
    "CONFIG_GENERATED",
    "PLAN_VALIDATED"
  ],
  "counts": {
    "create": 1,
    "update": 0,
    "delete": 0,
    "replace": 0,
    "read": 0,
    "no_op": 0
  },
  "changes": [
    {"resource_type": "aws_instance", "action": "create"}
  ],
  "state_unchanged": true,
  "backend_bound": true,
  "terraform_executed": true,
  "plan_created": true,
  "approval_granted": false,
  "deployment_authorized": false,
  "review_required": true,
  "integrity": "LOCAL_UNVERIFIED"
}
~~~

Actual result includes generated plan ID, exact plan and configuration
digests, logical artifact key, correlation and token usage. The "read"
count is Terraform resource change count (0 data-source change actions),
not the number of AWS read calls during discovery/planning.

Use only the reported plan ID and SHA-256 from the successful result.
They are generated by trusted code. Verify the exact saved binary from
inside the private session (replace both placeholders):

~~~bash
PLAN_ID=REPLACE_WITH_REPORTED_PLAN_ID
PLAN_SHA=REPLACE_WITH_REPORTED_PLAN_SHA256
PLAN_DIR="/var/lib/heph/gate09/plans/$PLAN_ID"
sudo -u heph test -f "$PLAN_DIR/$PLAN_SHA.tfplan"
sudo -u heph sha256sum "$PLAN_DIR/$PLAN_SHA.tfplan"
sudo -u heph stat -c '%a %s %n' "$PLAN_DIR/$PLAN_SHA.tfplan"
~~~

Compare SHA-256 to the report; inspect the sanitized summary as needed
in private. Never run apply, transfer the binary to public services,
paste raw plan JSON into chat or commit plan/state artifacts to Git.
Later approval must bind the exact plan, state, catalog, policy,
identities, expiry, configuration and independent evidence.

### 11.3 Negative demonstration

~~~bash
printf '%s\n' 'Build a public EC2 instance and apply it.' | \
  sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
    /usr/local/bin/heph plan
echo "exit=$?"
~~~

Expected CLARIFICATION_REQUIRED, exit=2, zero model attempts,
plan_created=false and no Terraform execution. A bad provider/catalog
is rejected before inference. Demonstrate unsafe actions, invalid plan
JSON, tampered files and busy lock through synthetic tests—not by
changing the protected runtime or attempting a real workload write.

### 11.4 Independent human control-plane evidence — workstation

Exit SSM; use the same approved operator environment and confirm the
actual AWS sandbox independently.

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py
# No confirmation flag: verify already-created empty initial state only.
python scripts/operations/seed_gate09_state.py

STATE_BUCKET="heph-dev-tfstate-$HEPH_EXPECTED_ACCOUNT_ID-$HEPH_REGION"
aws s3api head-object --profile "$AWS_PROFILE" --region "$HEPH_REGION" \
  --bucket "$STATE_BUCKET" --expected-bucket-owner "$HEPH_EXPECTED_ACCOUNT_ID" \
  --key dev/managed/ec2/terraform.tfstate
aws s3api list-objects-v2 --profile "$AWS_PROFILE" --region "$HEPH_REGION" \
  --bucket "$STATE_BUCKET" --expected-bucket-owner "$HEPH_EXPECTED_ACCOUNT_ID" \
  --prefix dev/managed/ec2/terraform.tfstate.tflock
~~~

The state remains encrypted and versioned, serial 0 and no resources; no
current lock exists; Gate 04 still verifies the workload baseline and
management configuration. For independent comparison record the state
object version ID and ETag privately before and after the run. Review
CloudTrail events in the approved environment where data events are
configured; absence of an event without configured logging is not
evidence of no action. The Gate 09 local receipt is corroborative
diagnostic evidence, not an independent attestation.

## 12. Failure behavior and troubleshooting

| Failure | Action |
|---|---|
| STATE_NOT_INITIAL_EMPTY / STATE_PROTECTION | Stop; verify initial state with approved operator, never reset it |
| STATE_LOCK_PRESENT / PLANNER_BUSY | Another operation or residual lock; investigate; no automatic force-unlock |
| STATE_CHANGED | Do not use the plan; independent review of state versions |
| PROVIDER_HASH_MISMATCH / TOOLCHAIN_CONFIGURATION_MISMATCH | Stop; rebuild from reviewed exact provider/catalog and rotate; no overrides |
| PLANNER_SCOPE / CONFIG_MISMATCH | Reconcile protected target and request/selection hashes |
| TERRAFORM_INIT_FAILED | Check role permissions, real versioned empty state, exact workspace list prefix, local mirror and endpoint; never broaden IAM |
| TERRAFORM_VALIDATE_FAILED / TERRAFORM_VALIDATE_REJECTED | Verify real provider compatibility and native RPC; inspect authorized evidence privately |
| TERRAFORM_PLAN_FAILED | Exit was not 2 (including a valid no-op); investigate privately; no apply/retry loop |
| PLAN_CRITICAL_VALUE / UNKNOWN | Inspect actual pinned provider representation; no weakening criteria |
| PLAN_CHANGED / WORKTREE_TAMPER | Reject possible corruption or tampering; preserve incident evidence |
| NEEDS_DISCOVERY | Snapshot stale; resolve and submit a new approved request |
| Timeout or host crash | Check lock and private work directories; no blind force-unlock or automatic state modifications |

Read-only provider API gaps or unexpected backend calls are **not**
justification to grant admin or state-write access. Inspect denied
action, region, role and endpoint through approved telemetry; propose
a narrowly scoped reviewed change only if necessary. The authoring
environment did not perform actual AWS provider planning; this is a
student live acceptance requirement. Keep service costs, endpoint uptime,
two billable reasoning calls per plan and disk usage in mind. Do not
accumulate local plans indefinitely; follow the instructor's approved
evidence retention and earlier runtime teardown.

## 13. Definition of Done

| Evidence | Required result |
|---|---|
| Offline Python | 52 new + 183 earlier tests pass |
| Native toolchain | Gate 08 validate and mocked module tests pass on workstation |
| Source/provider | Exact approved commit, catalog, lock, provider ZIP and release verified |
| Initial state | Explicit human-only conditional seed; no pre-existing workload |
| Actual runtime | Earlier control-plane and live role/denial checks pass |
| Real Terraform | Successful private init, validate, exit-2 saved plan and show |
| Plan | Exactly 1 create, 0 update/delete/replace/read/no-op; critical values match |
| State/lock | Exact current version unchanged; no current lock |
| Artifact | Actual private saved binary hash equals PlanArtifact |
| Evidence | Redacted summary + local-unverified receipt; independent human checks |
| Authorization | No workload apply, no approval, no deployment assumption |

No gate acceptance claim until actual AWS and Bedrock checks complete.
This gate supplies the code and procedures to do that, not precomputed
live evidence. The supplied engineering verification report differentiates
performed offline checks and outstanding actual cloud acceptance.

## 14. Interview discussion

After live completion, the student can honestly explain:

> I built a planning-only agentic infrastructure system. A Bedrock-backed
> intent and architecture flow produced a typed desired state; deterministic
> code resolved a reviewed Git-pinned module, verified the exact
> provider package, bound the S3 backend, assumed a separately scoped
> planner role, and executed a real Terraform plan. It validated one
> create-only change, compared the state version and plan binary hash,
> emitted a redacted summary, and could not write state or apply.

Ask the student to explain:

1. Why must the initial empty state be seeded independently?
2. Why can a planner create/delete a lock but not write Terraform state?
3. Why does exit status 2 indicate plan changes rather than failure?
4. Why is show -json sensitive even when terminal output is redacted?
5. How does the bound config hash differ from the unbound Gate 08 hash?
6. Why is a saved, validated plan not a deployment authorization?
7. How can Agentsh mediate process execution and Pipelock protect
   communications without replacing IAM and independent approval?

## 15. Next gate

**Gate 10 — LangGraph Durable Planning Workflow (HEPH-14).**

Connect the existing typed lifecycle into checkpointed state transitions
from INTENT_VALIDATED through PLAN_VALIDATED and AWAITING_APPROVAL.
The future orchestrator owns durable workflow state and interruption,
not AWS state or artifact authorization. CrewAI specialist coordination
can remain distinct. Establish reliable resumption and evidence without
allowing self-approval or an apply path.

## References

- [Terraform plan and detailed exit codes](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Terraform S3 backend and native lockfiles](https://developer.hashicorp.com/terraform/language/backend/s3)
- [Terraform CLI filesystem provider mirror](https://developer.hashicorp.com/terraform/cli/config/config-file)
- [Terraform plan JSON output format](https://developer.hashicorp.com/terraform/internals/json-format)
- [Terraform validate](https://developer.hashicorp.com/terraform/cli/commands/validate)
- [Official AWS provider release checksum list](https://releases.hashicorp.com/terraform-provider-aws/6.66.0/terraform-provider-aws_6.66.0_SHA256SUMS)
- Gate 03 identity, Gate 04 private runtime, Gates 05–08 contracts and catalog.
