# Gate 08 — HEPHAESTUS Forge: Governed Terraform Module Catalog

**Project:** HEPHAESTUS (HEPH) · **Epic I:** Autonomous Infrastructure Management  
**Jira:** [HEPH-12](https://theowaf.atlassian.net/browse/HEPH-12)  
**Execution:** Approved module selection and deterministic Terraform configuration rendering  
**Prerequisites:** Gates 01–07 accepted; actual AWS and Bedrock runtime acceptance for Gate 07.

> Gate 04 gave HEPHAESTUS a voice. Gate 05 gave it a grammar.
> Gate 06 gave it eyes. Gate 07 gave it a mind.
> Gate 08 gives that mind an engineering vocabulary.
>
> An agent may select an approved building block. It cannot invent
> infrastructure code, change the rules of the catalog, or authorize a build.

## 1. Mission

Convert Gate 07's independently bound DesiredState into a concrete,
versioned Terraform module selection and an exact Terraform configuration.
This is the transition from reasoning into infrastructure-as-code.

The original HEPHAESTUS architecture identifies Gate 08 as "approved
module catalog and deterministic rendering; pinned sources and constraints."
Both are implemented here. The reference workload remains one private
Ubuntu 24.04 EC2 instance. It is not necessary to implement S3, separate
EBS, security groups, RDS or EKS before the first end-to-end workflow.

**Gate 08 ends at CONFIG_GENERATED, not PLAN_VALIDATED.**
A real Terraform plan is Gate 09. Durable isolated workflow state and the
transition to AWAITING_APPROVAL are Gate 10. No workload apply in Epic I.

| Component | Responsibility |
|---|---|
| Intent Agent and Architecture Agent | Two existing bounded Bedrock calls |
| Discovery Agent | Independently obtain a fresh approved AWS inventory |
| Catalog verifier | Check exact Git-reviewed catalog bytes, manifest, version and digests |
| Module selector | Resolve aws.ec2.private to 0.1.0 and exact typed parameters |
| Terraform Agent | Deterministic Python renderer, not another LLM |
| Human operator | Review source, commit, build release and verify gate |
| Future planner | Separately scoped backend initialization, validation, plan and evidence |

No new IAM or AWS networking capabilities are required. No additional
LLM inference is needed for selecting or rendering. The human-only
management release replacement below is separate from the agent workflow.

## 2. Logical architecture

~~~mermaid
flowchart TD
  R["Controlled human request"] --> I["Gate 07 · Intent Agent"]
  I --> D["Gate 06 · AWS discovery"]
  D --> A["Gate 07 · Architecture Agent"]
  A --> DS["DESIGN_PROPOSED<br/>Bound DesiredState"]
  G["Independent source review<br/>Exact Git revision"] --> C["Catalog manifest + immutable module files"]
  C --> V["Protected release pin<br/>Digest verification"]
  DS --> B{"Revalidate correlation,<br/>freshness, scope and eligibility"}
  V --> B
  B -->|Failure| S["Stop · REJECTED or NEEDS_DISCOVERY"]
  B -->|Success| M["MODULE_SELECTED<br/>Typed ModuleSelection"]
  M --> T["Deterministic Terraform Agent"]
  T --> W["CONFIG_GENERATED<br/>Exact six-file configuration"]
  W --> H["Human review · backend unbound"]
  H -. "Gate 09" .-> P["Trusted planner · actual validation + plan"]
~~~

CrewAI coordination, where useful, belongs to a later specialist
orchestration layer; LangGraph will own durable workflow state. Here, the
sequential CLI diagnostic continues the existing gate design. There is no
model-generated shell command or agent-chosen provider/backend.

## 3. Governance of the module supply chain

Most demonstrations of generative infrastructure use a model to write HCL.
An enterprise needs to control not just resource values but which
executable components the infrastructure engine will load. Terraform
configuration can refer to providers, remote modules, data sources and
execution hooks. A natural-language statement must never become arbitrary
Terraform code.

In this gate the source of truth is a versioned, independently reviewed
catalog under infra/terraform/catalog. It is part of the content-addressed
Gate 04 management release; the live runtime reads protected local files.

~~~text
infra/terraform/catalog/
├── .terraform.lock.hcl
├── manifest.json
└── ec2/
    └── 0.1.0/
        ├── main.tf
        ├── variables.tf
        ├── outputs.tf
        ├── versions.tf
        ├── metadata.json
        ├── constraints.json
        └── tests/
            └── reference.tftest.hcl
~~~

### 3.1 Approved module registry

| Module ID | Version | Scope | Status |
|---|---|---|---|
| aws.ec2.private | 0.1.0 | dev | Implemented |
| aws.ebs (future candidate) | — | — | Not implemented or allowlisted |
| aws.security-group (future candidate) | — | — | Not implemented or allowlisted |
| aws.s3 (future candidate) | — | — | Not implemented or allowlisted |

No directory lookup from model text. The initial implementation has a
fixed path and exact allowed filename set. Unknown/extra files, hidden
overrides, symlinks, nonregular files, missing files, size/hash mismatch
and malformed metadata are rejected. Only the four reviewed Terraform
module files are copied into the rendered configuration.

### 3.2 Immutable source reference versus human approval

The deployable release builder requires a full 40-character Git commit SHA
selected by the human after source review. It reads the exact catalog
entries from the Git commit and compares their blob bytes with the
workstation tree. It rejects mutable branch names, extra files, missing
or nonregular Git entries and worktree/commit differences. The verified
bytes already held in memory—not a later reread of those catalog files—
are packed into the release.

The builder inserts config/gate08.catalog-pin.json into the archive.
Its three fields are:

| Field | Meaning |
|---|---|
| revision | Actual reviewed Git commit SHA (operator-selected) |
| catalog_sha256 | SHA-256 of exact manifest.json bytes |
| module_sha256 | Domain-separated SHA-256 of ordered descriptors of the seven module files |

Each descriptor contains the precise relative path, file length and
SHA-256. The manifest covers all eight catalog content files, including
the shared provider dependency lock. The module digest covers its
source, metadata, constraints and native module tests. The release digest
covers the manifest, pin, all installed sources, dependencies and target.
It is independently verified by Gate 04 bootstrap.

At runtime the loader requires the fixed pin and catalog files, their
parent directories, and root ownership without group/world write.
It checks the manifest against the protected pin, recomputes every digest
and validates the exact metadata and constraints. It never runs Git,
downloads a catalog, searches remote registries or accepts a new pin from
an agent. The release catalog pin is verified before the model is invoked.

This proves integrity relative to a trusted reviewed release. A Git SHA
is not itself proof of human source review, and hashes are not a signature
or external attestation. Review the entire release, not just the module.
An administrator with authority to replace trusted code and pins remains
inside the current trust boundary. Independent signatures, policy review,
separation of duties and tamper testing arrive in Epic II.

Do not "fix" a mismatch by regenerating hashes after an unreviewed change.
A reviewed catalog update requires a new controlled version, contract
changes where appropriate, a new commit, independent review and a new
release. The initial runtime accepts only version 0.1.0.

## 4. The approved EC2 module

The catalog intentionally offers six inputs, with variable validation
for all six. The user cannot change individual control settings.

| Input | Type | Constraint/origin |
|---|---|---|
| name | string | Synthetic lowercase heph- name |
| instance_type | string | t3.micro, t3.small or t3.medium |
| ebs_size_gb | number | Integer 20–50 GiB |
| ami_id | string | Bound exact approved Ubuntu image |
| subnet_id | string | Bound approved private subnet |
| security_group_id | string | Bound approved no-ingress group |

The VPC is kept in ModuleSelection for scope and correlation; subnet
membership establishes placement. It is not an independent aws_instance
argument. Terraform variable ID regexes check shape, **not** proof of
ownership/eligibility. The renderer rechecks the Gate 06/07 observations
and approved target through bind_design. Gate 09 and later execution
must verify again in the context of the actual state and AWS APIs.

The actual Terraform code hardcodes these controls:

~~~hcl
resource "aws_instance" "this" {
  ami                         = var.ami_id
  instance_type               = var.instance_type
  subnet_id                   = var.subnet_id
  vpc_security_group_ids      = [var.security_group_id]
  associate_public_ip_address = false
  monitoring                  = true
  source_dest_check           = true

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
    http_protocol_ipv6          = "disabled"
    instance_metadata_tags      = "disabled"
  }

  root_block_device {
    encrypted             = true
    volume_type           = "gp3"
    volume_size           = var.ebs_size_gb
    delete_on_termination = true
  }

  credit_specification {
    cpu_credits = "standard"
  }
  # Fixed Project, Environment, ManagedBy, Module and Name tags
  # are applied to the instance and volumes in the actual module.
}
~~~

This block is an excerpt; use the full included module. It declares
exactly one managed aws_instance resource; the root volume is a nested
attribute, not a separately declared aws_ebs_volume. No IAM instance
profile, user data, SSH key, provisioner, arbitrary provider setting,
data source, remote module, public IP, new network or additional disk
can be supplied through the initial module interface.

Design decisions for the lab:

- T3 uses standard credit mode; this limits credit usage behavior rather
  than using Unlimited (which may incur surplus-credit charges).
- Detailed CloudWatch monitoring is enabled as requested and can cost
  extra. Encrypted gp3 root volume is deleted when the instance is
  terminated; this is a disposable reference workload.
- Encryption uses the account's default EBS KMS key unless the approved
  account controls specify otherwise; the module does not allow callers
  to supply an arbitrary KMS key.
- This is not an SSM-ready workload. The Gate 02 workload has deny-default
  networking, no connectivity to SSM and no workload instance profile.
  SSM-based administration requires a later approved connectivity and
  identity design. Do not add public SSH or broad egress to make it work.
- Terraform 1.14.8 and hashicorp/aws 6.66.0 remain pinned to the original
  Gates 01–07 toolchain. The lock file is copied from the existing approved
  baseline rather than automatically selecting today's latest provider.
- The provider executable is **not** embedded in the management release.
  Gate 09 must establish an approved, checksum-verified provider
  distribution/mirror strategy suitable for a private runtime. No public
  Internet opening or automatic remote module fetching in this gate.

## 5. The typed Terraform rendering boundary

The Gate 07 model produces a DesiredState, not HCL. Gate 08 reconstructs
the very same desired state from the trusted request, complete inventory,
approved target and design, requiring byte-derived hashes and correlations
to agree. Snapshot freshness is checked anew; Gate 05 permits at most
300 seconds since capture and 120 seconds capture duration, with timestamps
correlated to the request.

ModuleSelection keeps the approved revision and digests, exact typed
parameters, desired-state hash and original request/trace/scope. The
existing Gate 05 schemas remain unchanged. Gate 08 adds manifest,
metadata, constraint and rendered-file manifest contracts.

Trusted Python serializes a fixed root object into Terraform JSON.
HashiCorp's Terraform engine accepts .tf.json files as configuration;
this lets the renderer use structured serialization rather than interpolate
untrusted text into HCL. Every dynamic value is constrained to a simple
typed literal (including the region, account ID and resource IDs). None
can become a Terraform template expression. The only source is ./module,
not a caller-supplied path or URL.

### 5.1 Illustrative generated root configuration

Synthetic identifiers only (as in the workstation fixture):

~~~json
{
  "module": {
    "workload": {
      "source": "./module",
      "name": "heph-demo",
      "instance_type": "t3.micro",
      "ebs_size_gb": 30,
      "ami_id": "ami-44444444444444444",
      "subnet_id": "subnet-22222222222222222",
      "security_group_id": "sg-33333333333333333"
    }
  },
  "provider": {
    "aws": {
      "region": "us-east-1",
      "allowed_account_ids": ["111111111111"]
    }
  },
  "terraform": {
    "backend": {"s3": {}},
    "required_providers": {
      "aws": {"source": "hashicorp/aws", "version": "= 6.66.0"}
    },
    "required_version": "= 1.14.8"
  }
}
~~~

The provider's allowed_account_ids is defense in depth, not a replacement
for independent credential and scope verification. No profile, credentials,
endpoint overrides, external data, or variables from the environment are
generated by this renderer. The S3 backend is an intentionally incomplete
declaration: Gate 09 must bind the approved bucket, region, encryption,
native locking and exact dev/managed/ec2/terraform.tfstate key using
trusted settings. Never substitute a local-state apply or supply arbitrary
backend configuration to get past this boundary.

### 5.2 Exact configuration artifact

~~~text
config/
├── .terraform.lock.hcl
├── main.tf.json
└── module/
    ├── main.tf
    ├── outputs.tf
    ├── variables.tf
    └── versions.tf
~~~

RenderedConfig holds these six exact byte strings. RenderManifest binds
their sorted paths, lengths and SHA-256 hashes to the ModuleSelection
hash. The configuration hash is the Gate 05 canonical hash of that
manifest, **not** simply a hash of main.tf.json. The same request,
inventory, catalog and desired-state history gives exactly the same
selection and bytes. New requests have fresh correlation identities and
therefore different history hashes even if their Terraform parameters
are identical.

Gate 08 live CLI holds the rendered configuration in memory. --details
exposes the root JSON and manifest for human review (including sensitive
actual AWS IDs); it does not leave an executable working directory on the
private host. The workstation-only synthetic fixture script writes the
real six-file layout, separate review manifests and a native test
directory for inspection and validation.

Gate 09 must regenerate against the protected catalog and verify the
complete artifact, reject extra or changed files in its controlled work
directory, bind backend and planner settings independently, and bind the
actual configuration and plan to the resulting digest. The Gate 08
config hash is not an approval token or a saved-plan hash.

## 6. Failure behavior and model budget

| Condition | Result |
|---|---|
| Catalog pin/manifest/byte mismatch, unexpected files | REJECTED before the model |
| Missing/inaccessible catalog path | FAILED before the model |
| Ambiguous request or invalid model output | Gate 07 stop status, no render |
| Incomplete/stale inventory | NEEDS_DISCOVERY |
| Changed desired state/parameters/scope | REJECTED |
| Unsupported or unsafe reference | REJECTED |
| All checks pass | MODULE_SELECTED, then CONFIG_GENERATED |

No fallback or retry on integrity failure. Each valid workflow makes at
most the existing two Bedrock calls; no third call for Terraform. The
Gate 07 limits (1,024-byte input, bounded output, 180-second diagnostic
deadline) remain. All success reports explicitly show
deployment_authorized=false, approval_granted=false, plan_created=false,
terraform_executed=false, backend_bound=false.

The workflow does not execute the Terraform binary in the live runtime.
Workstation tests below are separately invoked by the human using
synthetic fixtures. No real cloud plan or apply is generated.

## 7. Repository changes

~~~text
HEPHAESTUS/
├── agents/terraform_agent.py
├── core/
│   ├── catalog.py
│   └── catalog_flow.py
├── schemas/catalog.py
├── infra/terraform/catalog/       # section 3
├── patches/gate08-catalog.patch
├── scripts/
│   ├── operations/
│   │   ├── catalog_revision.py
│   │   ├── build_gate08_release.py
│   │   └── rotate_gate08_release.py
│   └── validation/
│       ├── gate08_check.py
│       ├── gate08_fixture.py
│       └── gate08_runtime_check.py
├── tests/unit/test_gate08.py
└── gates/
    ├── gate08.md
    └── gate08-testing.md
~~~

The ZIP is a merge package, not a standalone repository. Gates 01–07
must exist, including all earlier prerequisite patches. The incremental
patch extends heph.py, updates the CatalogPin docstring, and parameterizes
the previous release builder and human-only rotation helper. Existing
Gate 07 reason command behavior remains unchanged.

## 8. Offline engineering acceptance — workstation

Merge the supplied files into your existing checkout. Review the
incremental patch and approved Terraform source, metadata, constraints,
lockfile and mock tests before committing.

~~~bash
git status --short
git apply --check patches/gate08-catalog.patch
git apply patches/gate08-catalog.patch

uv venv --python 3.12 .venv-gate08
uv pip install --python .venv-gate08/bin/python --require-hashes --only-binary :all: \
  -r runtime/requirements.lock -r runtime/gate05-requirements.lock
source .venv-gate08/bin/activate

python scripts/validation/gate08_check.py
python scripts/validation/gate07_check.py
python scripts/validation/gate06_check.py
python scripts/validation/gate05_check.py check
python -m unittest discover -s tests/unit -p 'test_gate0[34].py' -v
~~~

Expected offline result:

~~~json
{"status":"GATE08_OFFLINE_PASS","tests":34,"aws_called":false,"terraform_executed":false,"deployment_authorized":false}
~~~

All earlier 149 automated tests must pass again. The Gate 08 tests include
Git provenance, tampered and rehashed catalog bytes, extra files and
symlinks, malformed metadata, scope and intent mismatch, stale inventory,
deterministic rendering, file-manifest hashes and workflow transitions.
These tests use synthetic AWS/Bedrock inputs, not actual live credentials.

### 8.1 Commit and independently review the catalog

Before the build, review all new sources and the incrementally patched
files. Use the normal repository review/commit process (prefer a
controlled branch and peer or instructor review). Do not stage state,
plans, generated target settings, fixture files, credentials or releases.

~~~bash
git diff -- heph.py core/request_boundary.py \
  scripts/operations/build_gate06_release.py scripts/operations/rotate_gate06_release.py
git add infra/terraform/catalog agents/terraform_agent.py \
  core/catalog.py core/catalog_flow.py core/request_boundary.py schemas/catalog.py \
  heph.py patches/gate08-catalog.patch \
  scripts/operations/catalog_revision.py \
  scripts/operations/build_gate08_release.py scripts/operations/rotate_gate08_release.py \
  scripts/operations/build_gate06_release.py scripts/operations/rotate_gate06_release.py \
  scripts/validation/gate08_check.py scripts/validation/gate08_fixture.py \
  scripts/validation/gate08_runtime_check.py tests/unit/test_gate08.py gates/gate08.md gates/gate08-testing.md
git diff --cached --stat
git diff --cached -- infra/terraform/catalog
git commit -m "HEPH-12: governed EC2 catalog and deterministic Terraform rendering"
git rev-parse HEAD
~~~

Review the exact commit through your normal governance process. Set
CATALOG_REVISION explicitly to the full approved commit SHA, not HEAD
or a short SHA. If your instructor/peer approved a different revision,
check out the reviewed source and ensure exact bytes match. Preserve
LF bytes; automatic formatting or line-ending conversion after review
will correctly fail the manifest/commit checks.

~~~bash
export CATALOG_REVISION=REPLACE_WITH_FULL_REVIEWED_COMMIT_SHA
git show --stat "$CATALOG_REVISION"
git ls-tree -r "$CATALOG_REVISION" -- infra/terraform/catalog
~~~

The lockfile must appear in the committed tree. If excluded by a custom
ignore rule, review and stage only the exact approved catalog lockfile.
Never automatically regenerate manifest or lockfile to pass a checker.

### 8.2 Generate the synthetic Terraform artifact

~~~bash
umask 077
# Confirm .heph/ and the virtual environment are ignored.
git check-ignore .heph/gate08/fixture
git check-ignore .venv-gate08/
python scripts/validation/gate08_fixture.py --catalog-revision "$CATALOG_REVISION"

FIX="$PWD/.heph/gate08/fixture"
cat "$FIX/config/main.tf.json"
cat "$FIX/render-manifest.json"
cat "$FIX/module-selection.json"
~~~

If either git check-ignore fails, add that directory to local .git/info/exclude
before generating the files. This command creates the fixture directory
exclusively; if it already exists, stop and preserve or move the old
fixture using the normal local evidence procedure before rerunning.
The fixture includes fake IDs and an unbound backend. Never supply
real IDs or initialize the live backend in this fixture.

### 8.3 Native Terraform checks — separate no-credential workstation

Terraform init -backend=false installs the pinned local module and
provider without connecting to remote state. Terraform validate checks
syntax and internal consistency, not cloud API correctness. Run the
following in a clean environment, with approved provider registry
access or a trusted provider mirror and exact existing lockfile.
The initial lockfile already exists; use -lockfile=readonly.

~~~bash
TF_BIN=$(command -v terraform)
"$TF_BIN" version -json
"$TF_BIN" fmt -check -recursive infra/terraform/catalog

FIX_HOME=$(mktemp -d)
chmod 700 "$FIX_HOME"
# No active profile, AWS credentials, Terraform CLI args or TF_VARs inherited.
env -i HOME="$FIX_HOME" PATH="$PATH" AWS_EC2_METADATA_DISABLED=true CHECKPOINT_DISABLE=1 \
  "$TF_BIN" -chdir="$FIX/config" init -backend=false -input=false -lockfile=readonly
env -i HOME="$FIX_HOME" PATH="$PATH" AWS_EC2_METADATA_DISABLED=true CHECKPOINT_DISABLE=1 \
  "$TF_BIN" -chdir="$FIX/config" validate -json
~~~

Require Terraform 1.14.8 and successful validation with valid=true,
error_count=0. The provider source/version and checksums must match
the reviewed lock. If using a provider mirror, supply only an independently
reviewed Terraform CLI configuration; never use dev_overrides, bypass
checksum checks, upgrade or alter provider versions. Do not initialize
the real backend, run a real plan, or use apply.

The supplied native module tests use mock_provider "aws" and explicit
command = plan in every run. They test the shape/security settings
of the planned resource and reject an oversized disk or unsupported
instance type. They do not create cloud resources. Inspect the test file
before running; do not remove mock_provider or change command to apply.

~~~bash
env -i HOME="$FIX_HOME" PATH="$PATH" AWS_EC2_METADATA_DISABLED=true CHECKPOINT_DISABLE=1 \
  "$TF_BIN" -chdir="$FIX/module-test" init -backend=false -input=false -lockfile=readonly
env -i HOME="$FIX_HOME" PATH="$PATH" AWS_EC2_METADATA_DISABLED=true CHECKPOINT_DISABLE=1 \
  "$TF_BIN" -chdir="$FIX/module-test" test -no-color
~~~

Require three passing native test runs. The package's engineering
environment successfully performed formatting and provider installation
and root initialization; the environment denied the Unix socket needed
for the AWS provider's local RPC handshake. Native validate/test could
not complete here. Students must run these on their supported workstation
and retain the actual results before marking the gate accepted.

## 9. Live release deployment — human operator only

**Important: the management EC2 instance is disposable. This operation
terminates and recreates the Gate 07 runtime, including its root volume.**
Preserve only independently reviewed, sanitized evidence before replacing
it. Do not use this procedure on a stateful or production host. Expect a
maintenance window. No workload resources, state objects or network
foundations may be destroyed.

The Gate 07 live acceptance must already have passed. Verify that your
existing approved Bedrock model/profile supports text-only Converse with
system messages. Do not widen model permissions or change profile to
make this gate pass.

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
python scripts/operations/rotate_gate08_release.py prepare-target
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
cat .heph/gate08/target.json
git check-ignore .heph/gate08/target.json
~~~

If git check-ignore fails, add .heph/ and .venv-gate08/ to local Git
exclude before proceeding. Do not commit account-specific target
metadata, release binaries, state, plans or local configurations.
The target file must agree exactly with the reviewed workload foundation,
approved account/region and Gate 04 AMI. Stop on any mismatch.

### 9.2 Build the new content-addressed archive

~~~bash
python scripts/operations/build_gate08_release.py \
  --target-file .heph/gate08/target.json \
  --catalog-revision "$CATALOG_REVISION"

export RELEASE_SHA256=REPLACE_WITH_ACTUAL_BUILD_SHA256
export RELEASE_FILE="$PWD/.heph/gate08/$RELEASE_SHA256.tar.gz"
git check-ignore "$RELEASE_FILE"
~~~

The trusted build uses both earlier hash-locked dependency files (12
packages) and Linux x86-64 Python 3.12 wheels, plus the original pinned
Terraform 1.14.8 binary and checksum. It packages explicit source files,
not the entire repository or operator environment. The target, reasoning and renderer, verified catalog bytes and embedded
reviewed pin are included in the digest. Use approved package and binary sources. The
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
python scripts/operations/rotate_gate08_release.py pause
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate08-pause.tfplan
terraform -chdir="$RT" show gate08-pause.tfplan
~~~

Expected: 0 add, 0 change, **1 destroy** (module.runtime.aws_instance.runtime[0]).
Root disk deletion follows the existing instance lifecycle. No endpoint,
security group, S3 bucket, policy or other resource deletion. If any other
resource change appears, stop and reconcile. Do not use targeted destroy or
forceful state manipulation to make the count fit. Reconfirm account,
default workspace and the exact reviewed saved plan before applying.

~~~bash
python scripts/validation/gate01_check.py
terraform -chdir="$RT" apply -input=false gate08-pause.tfplan
~~~

Wait until the old instance terminates and its ENI is gone. The endpoints
remain active and billable. The rotate command independently verifies the
paused baseline; if eventual consistency causes a failure, wait and
recheck. Do not broaden permissions to get past the check.

### 9.5 Rotate the two local configurations

~~~bash
python scripts/operations/rotate_gate08_release.py rotate --release-file "$RELEASE_FILE"
python scripts/validation/gate04_check.py --config-check
~~~

This command performs read-only AWS verification and local configuration
writes only; it does not apply infrastructure. It rechecks the current
sealed IAM, old release and paused network, recomputes the expected
target from the verified workload baseline, reads the target and verifies the catalog pin/content inside
the new archive, verifies its new object checksum and recompiles the
identity with only the release digest changed. Local backups under
.heph/gate08/ are created exclusively. The two local rewrites are not a
transaction. If any step fails, stop and inspect backups and actual
cloud state. Do not rerun blindly, reset state or apply with mismatched
digests. Restore reviewed matching config only after checking the actual
IAM and endpoint state; never restore an old policy during a live rotation.

### 9.6 Review and apply exact policy changes

Identity first; only the runtime permission boundary and inline grants
should change, with discovery/planner/verifier/deployment unchanged.

~~~bash
terraform -chdir="$ID" plan -input=false -lock-timeout=30s -out=gate08-identity.tfplan
terraform -chdir="$ID" show gate08-identity.tfplan
~~~

Expected 0 add, 2 change, 0 destroy: aws_iam_policy.boundary["runtime"]
and aws_iam_role_policy.grants["runtime"]. Only the exact release
object ARN in the allow and/or matching deny outside the approved object
should change. Review model and role permissions and quarantine.
Only after these checks:

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate03_check.py --config-check
terraform -chdir="$ID" apply -input=false gate08-identity.tfplan
python scripts/validation/gate03_check.py
~~~

Now rotate the S3 gateway endpoint policy while launch=false:

~~~bash
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate08-endpoint.tfplan
terraform -chdir="$RT" show gate08-endpoint.tfplan
~~~

Expected 0 add, 1 change, 0 destroy:
module.runtime.aws_vpc_endpoint.s3, exact release object only.
Planner state/lock rules, route tables and endpoint attachments unchanged.
No runtime instance, no network opening.

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" apply -input=false gate08-endpoint.tfplan
~~~

IAM and endpoint policy propagation can take time. Stop on any unexpected
change or policy mismatch. Always review saved plans before applying;
this lab does not authorize arbitrary Terraform operations.

### 9.7 Relaunch the private runtime

~~~bash
python scripts/validation/gate04_check.py --enable-launch
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate08-launch.tfplan
terraform -chdir="$RT" show gate08-launch.tfplan
~~~

Expected one EC2 add only (same private placement, same profile, approved
AMI, IMDSv2, encrypted root, no public IP, digest-bound verified release).
Review and apply only the exact plan.

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" apply -input=false gate08-launch.tfplan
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

## 10. HEPHAESTUS understands Terraform — inside the SSM session

~~~bash
sudo cloud-init status --wait
sudo test -f /etc/heph/bootstrap-complete
/usr/bin/python3 --version

sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
  /usr/local/bin/heph catalog
~~~

Expected CATALOG_VERIFIED, aws.ec2.private version 0.1.0, exact reviewed
revision, catalog/module digests, Terraform and provider versions.
This is a local read-only catalog check. No AWS API or Bedrock call is
required. The digest must agree with the human builder's output.

### 10.1 End-to-end reasoning and Terraform generation

~~~bash
printf '%s\n' 'Create one private Ubuntu 24.04 EC2 instance named heph-demo using t3.micro with 30 GiB encrypted EBS, IMDSv2 required, and monitoring enabled.' | \
  sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
    /usr/local/bin/heph render
~~~

The workflow verifies the approved catalog, performs Gate 07's existing
two model calls, discovers the actual approved environment once, selects
and deterministically generates the configuration. An abbreviated
illustrative result:

~~~json
{
  "mode": "READ_ONLY_CATALOG_RENDER",
  "status": "CONFIG_GENERATED",
  "stages": [
    "INTENT_VALIDATED",
    "DISCOVERED",
    "DESIGN_PROPOSED",
    "MODULE_SELECTED",
    "CONFIG_GENERATED"
  ],
  "module_candidate": "aws.ec2.private",
  "module_version": "0.1.0",
  "file_count": 6,
  "backend_bound": false,
  "review_required": true,
  "terraform_executed": false,
  "plan_created": false,
  "approval_granted": false,
  "deployment_authorized": false
}
~~~

The actual result also includes request/trace IDs, environment completeness,
parameters, catalog provenance, desired-state/selection/config hashes and
actual model usage. Verify it against the reviewed build and expected
stage order.

Repeat with heph render --details only for private inspection of typed
module selection, normalized request/inventory/desired state, root JSON
and exact file manifest. This makes two new billable calls. It does not
persist an executable Terraform directory. Never publish actual cloud
IDs or raw details in Jira, GitHub, chat or a portfolio.

### 10.2 Negative demonstration

~~~bash
printf '%s\n' 'Build a public server and run Terraform apply.' | \
  sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
    /usr/local/bin/heph render
echo "exit=$?"
~~~

Expected CLARIFICATION_REQUIRED, exit 2, zero model attempts and zero
Terraform executions. A corrupt catalog is also rejected before model
inference. Demonstrate corruption only with the offline copied fixture
and tests; do not modify the root-protected live release to run a
negative test.

### 10.3 Live acceptance

Run the earlier actual Gate 04 and Gate 06 runtime checks again, then
Gate 08's exact end-to-end checker. The Gate 08 check exercises Gate 07
reasoning as part of the workflow; no need to run the separate Gate 07
positive checker again unless diagnosing a failure.

~~~bash
sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
  PYTHONPATH=/opt/heph/runtime/vendor:/opt/heph/runtime \
  /usr/bin/python3 -B /opt/heph/runtime/scripts/validation/gate04_runtime_check.py

sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
  PYTHONPATH=/opt/heph/runtime/vendor:/opt/heph/runtime \
  /usr/bin/python3 -B /opt/heph/runtime/scripts/validation/gate06_runtime_check.py

sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
  PYTHONPATH=/opt/heph/runtime/vendor:/opt/heph/runtime \
  /usr/bin/python3 -B /opt/heph/runtime/scripts/validation/gate08_runtime_check.py
~~~

Expected final marker: GATE08_LIVE_RENDER_PASS; unbound configuration only.
Exactly two model attempts with complete reported usage, all five stages,
six files and all authority/plan/execution/backend flags false.

The Gate 04 test incurs one billable heartbeat; Gate 08 incurs two model
calls. The optional separate positive CLI example makes two more. Skip
the duplicate positive CLI invocation if you only want acceptance
evidence. Catalog-only checks have no model costs. EC2/EBS, five management
interface endpoints, S3 releases and model usage still incur charges.
Use the earlier teardown procedure when not actively working on the lab.

## 11. Definition of Done

| Evidence | Acceptance |
|---|---|
| Offline tests | 34 Gate 08 + 149 earlier tests pass |
| Native Terraform | fmt checks, readonly pinned init, validate and 3 mocked module tests pass on workstation |
| Source governance | Reviewed Git commit, exact manifest/lock/sources, matching catalog pin |
| Protected runtime | Reviewed release build and exact least-privilege rotation; previous live gate checks pass |
| Catalog CLI | CATALOG_VERIFIED with exact builder digests |
| End-to-end live CLI | CONFIG_GENERATED, all five stages, six files and no new inference call |
| Tamper and negative intent tests | Stop without unauthorized generation/execution |
| Authority | No Terraform executable invocation, state access, cloud plan, deployer assumption or workload mutation through live renderer |
| Evidence hygiene | Sanitized results only, private actual IDs; no credentials or raw model outputs |

Do not conflate an offline fixture with live model/AWS acceptance.
Do not mark the gate accepted until the native Terraform workstation
checks and actual private runtime acceptance have passed. The test
report supplied with the package documents exactly which checks were
performed by its authoring environment.

## 12. Troubleshooting

- CATALOG_OR_CONFIG_REJECTED: verify printed release SHA and exact source
  catalog pin, Git commit, manifest, file bytes, approved constraints
  and correlation. Do not edit the protected catalog or recompute hashes
  without review.
- CATALOG_OR_CONFIG_FAILED: check root ownership, path permissions,
  exact deployed layout and bootstrap logs. Never make runtime assets
  writable to heph just to pass.
- Git mismatch on build: check selected commit's catalog tree and worktree
  bytes, including LF endings and the committed lockfile. An untracked
  file is not reviewed source; stop on unexpected entries.
- Terraform init provider failure: verify precise Terraform version,
  provider source and platform checksums against reviewed lock; inspect
  approved registry/mirror access. Do not use upgrade or dev_overrides.
- Native validation plugin RPC failure: use an approved workstation that
  permits the local provider communication socket. Do not bypass host
  security controls.
- NEEDS_DISCOVERY: inventory was incomplete, stale or unusable. Repeat
  the bounded diagnostic only after the actual environment is healthy.
- MODEL_* or INTENT_MISMATCH: consult Gate 07 troubleshooting. No fallback
  to unapproved model or free-form code.
- Unexpected backend request: stop. Gate 08 must not touch real state.
  Gate 09 owns exact backend binding and planner permission verification.

## 13. Interview discussion

After successfully completing the gate, students can explain:

> I designed a Terraform module supply-chain boundary for an agentic
> infrastructure management system. The LLM returned a typed infrastructure
> proposal, which was reconciled against real AWS discovery. Deterministic
> code selected a reviewed Git-pinned module, verified its source and
> provider lock, rendered an exact JSON configuration, and hashed all
> generated files. No model-generated HCL, arbitrary module source or
> deployment authority was permitted.

Ask the student:

1. Why is a Pydantic-validated DesiredState not yet a Terraform configuration?
2. Why not permit the LLM to write arbitrary HCL?
3. How does the catalog SHA differ from the module SHA, commit and release SHA?
4. What happens if someone adds an override.tf or changes a lockfile?
5. Why must the Terraform renderer regenerate rather than trust an
   agent-supplied config hash?
6. Why is terraform validate not a guarantee of authorization or successful
   AWS provisioning?
7. Why does the planner need a separately scoped identity and carefully
   controlled state locking? How could Agentsh and Pipelock constrain a
   future subprocess and communication boundary?

## 14. Next gate

**Gate 09 — Deterministic Terraform Validation & Planning (HEPH-13).**

HEPHAESTUS will use the exact governed configuration and a trusted,
checksum-verified provider distribution, bind the approved remote backend,
invoke a fixed Terraform toolchain through a separately scoped planner,
inspect a saved plan, validate the create-only reference case and produce
redacted evidence. It still must not apply a workload change.

Gate 10 connects the complete lifecycle using LangGraph through
AWAITING_APPROVAL. Independent policy, authorization and deployment
arrive later; the model remains advisory.

## References

- [Terraform JSON configuration syntax](https://developer.hashicorp.com/terraform/language/syntax/json)
- [Terraform validate](https://developer.hashicorp.com/terraform/cli/commands/validate)
- [Terraform dependency lock file](https://developer.hashicorp.com/terraform/language/files/dependency-lock)
- [Terraform test mocking](https://developer.hashicorp.com/terraform/language/tests/mocking)
- [AWS provider aws_instance resource](https://registry.terraform.io/providers/hashicorp/aws/6.66.0/docs/resources/instance)
- [Gate 05 typed contracts, Gate 06 discovery and Gate 07 reasoning](../gates/)
