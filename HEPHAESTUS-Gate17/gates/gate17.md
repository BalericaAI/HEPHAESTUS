# Gate 17 — HEPHAESTUS: The Hammer of the Forge

**Project:** HEPHAESTUS — Scenario 04, Autonomous Infrastructure Management  
**Gate:** 17 / Independent, authorized deployment execution  
**Epic:** III — controlled infrastructure actuation  
**Predecessor:** Gate 16 — The Mandate of the Forge  
**Status:** Implemented and offline-tested; dedicated live AWS sandbox acceptance required.

> The Hammer strikes only where the Mandate permits.

## 1. Mission

HEPHAESTUS has reached the point at which it can interpret an infrastructure request, discover AWS, select an approved deterministic module, produce a Terraform plan, check policy, preserve evidence and receive a human-bound mandate.

Until now, its deployment role has been quarantined. Gate 16 intentionally produced a **single-use handoff**, not authority to apply infrastructure. Gate 17 introduces an independent executor that can perform one tightly bounded change in a dedicated sandbox: create exactly one private Ubuntu 24.04 EC2 instance and its encrypted root volume using the exact previously approved saved Terraform binary. No general-purpose infrastructure action, update, replacement or destruction is admitted.

**The executor is not the agent.** HEPHAESTUS retains its original restricted runtime, discovery and planner roles and its terminal `AWAITING_APPROVAL` graph state. The management-plane executor is separately provisioned, separately authenticated and never accessible to AgentSH or the LLM. A policy verdict, a sealed evidence record, and a handoff receipt alone are each insufficient for execution.

### Learning objectives

- Separate intent, planning, policy, custody, approval, handoff, execution and independent verification.
- Explain why a saved plan must be the **exact binary**, not a fresh plan with similar resource counts.
- Validate the embedded configuration, module paths, provider pin, prior state, binary digest, native JSON and native policy decisions independently.
- Use distinct short-lived IAM identities, scoped state permissions, an absolute change window and an externally anchored one-attempt journal.
- Keep Terraform locking enabled and distinguish stale-plan detection from full atomic change control.
- Verify actual cloud postconditions rather than treating an exit code as truth.
- Understand failure ambiguity, incident handling and controlled teardown without automatic retries or rollback.

## 2. Architecture and trust boundaries

```mermaid
flowchart TD
    A[HEPH planning runtime: AWAITING_APPROVAL] --> B[Gate15 sealed evidence]
    B --> C[Gate16 signed mandate registered and consumed]
    A --> D[Root-only encrypted exact-plan export]
    C --> E[Fresh post-handoff root snapshot]
    D --> F[Separate executor: decrypt and verify binary]
    E --> G[Human signs separate execution ticket]
    G --> F
    F --> H[Reconstruct reviewed config, inspect archive, native show, Checkov and OPA]
    H --> I[Independent AWS reviewer: exact state and empty workload]
    I --> J[Durable ATTEMPTED event and independently acknowledged head]
    J --> K[Assume time-windowed deployment role, 900s session]
    K --> L[Init fixed S3 backend, final read-only state and scope check]
    L --> M[Fixed terraform apply review.tfplan: lock enabled]
    M --> N[Independent reviewer: state, EC2, network and EBS postconditions]
    N -->|All verified| P[APPLIED_VERIFIED]
    N -->|Any uncertainty| Q[APPLY_UNCERTAIN: freeze and investigate]
    J -->|No ack / stale / preflight fail| R[ABORTED_BEFORE_APPLY: no retry]
```

| Domain | Principal / owner | Does not possess |
|---|---|---|
| HEPHAESTUS | Existing private EC2 runtime and bounded tool roles | Apply command, execution role trust, signer or decryption key |
| Gate 15 custodian | Separate evidence key | Approval or execution authority |
| Gate 16 approver | Independent human Ed25519 key | Deployment credentials |
| Gate 16 authority broker | Separate anchored journal | Apply path |
| Gate 17 reviewer | Existing approved human read-only profile, not discovery/planner | Cloud mutation |
| Gate 17 executor | Dedicated non-root Linux operator identity and named AWS bootstrap role | Agent checkpoint control or approval private key |
| Gate 17 temporary deployment role | 900-second STS session, exact account, region, target envelope and state key | IAM changes, arbitrary EC2 changes, termination, state deletion or new roles |
| Independent administrator | Change-window and role provisioning / expiry / incident procedure | Automatic agent delegation |
| Independent anchor custodian | Current accepted evidence, approval and execution journal heads | Permission to run Terraform |

No CrewAI or LangGraph second execution loop is added. LangGraph remains responsible for the planning lifecycle. The independent execution journal is deliberately separate; it is not an agent checkpoint or business data store.

## 3. Exact authorization contract

An execution trust configuration pins the entire Gate 16 ApprovalTrust digest, exact approved executor role/profile (distinct from reviewer and HEPH roles), independent execution journal ID, role-policy bundle digest, toolchain release digest, and fixed UTC change window (maximum 45 minutes). Deploying role name and path are fixed. Its signed execution ticket uses the existing **human approval key** with a new domain-separated message, not the evidence key. The new purpose is `APPLY_EXACT_SAVED_PLAN_ONCE`.

The executor reconstructs the full Gate 15 chain and Gate 16 journal against independent current heads. Exactly the latest approval event must be the consumed handoff for this still-unexpired APPROVE mandate. A new root snapshot captured strictly after that handoff must have the same stable binding as the approved plan. The ticket binds:

- Full Gate 16 `PlanBinding`: account, region, plan, thread, request, trace, binary, config, policy, state, release, host and evidence.
- Gate 16 trust, exact signed mandate file digest, exact consumed handoff digest, latest Gate 16 journal head and exact fresh snapshot digest.
- Independent execution trust digest, execution journal ID and prior execution head, unique execution ID, issuance, expiry and fixed purpose.
- An explicit human confirmation `EXECUTE <plan-sha256> <mandate-id>` and signed acknowledgement of the exclusive change window.

A ticket is limited to **180 seconds**, clipped to the original Gate 16 mandate expiry and end of the approved window. A root snapshot must still be within 120 seconds at admission. The original plan retains its 900-second age bound. Nothing renews a stale mandate. The ticket must be valid when the fixed apply begins; an in-flight apply may legitimately finish after the ticket's launch deadline, within the separate IAM window and temporary credential duration. If this distinction is unacceptable, do not use the lab design.

### 3.1 At-most-one attempted apply, not exactly-once distributed execution

The separate Gate 17 journal validates every signed ticket, cancellation, event order, unique IDs, plan binary digest, and previous-record SHA-256 against the newest independently retained head. The local exclusive lock spans verification and execution. The broker writes and fsyncs `ATTEMPTED` before obtaining mutation credentials. A human records the newly committed head in the independent anchor system and types `ACK <new-head>` while the lock is held. No noninteractive ACK path is provided.

| Record / state | Meaning | Further behavior |
|---|---|---|
| Signed ticket only | Authorization candidate, not attempted | Can cancel or admit after checks |
| CANCELLED | Human-signed pre-attempt withdrawal recorded | Terminal, no apply |
| ATTEMPTED | One execution reservation durably recorded | No second attempt, even if result missing |
| ABORTED_BEFORE_APPLY | Failed after reservation, before invocation | Terminal; reconcile, new workflow if appropriate |
| APPLY_UNCERTAIN | Apply call failed, timed out or postconditions not verified | Freeze, inspect state and real AWS, no retry |
| APPLIED_VERIFIED | Native exit success plus independent state/cloud checks | Terminal; retain evidence |

If local process dies between attempt and result, the state is ATTEMPTED/unknown. If a result acknowledgement fails, retain the already accepted ATTEMPTED head and reconcile; do not select an arbitrary newer hash from the journal. Journal results are trusted executor observations, not individually human-signed. The local journal is tamper-evident relative to the independently retained accepted head, not immutable or globally consistent. A compromised independent executor host, stale anchor or malicious trusted administrator is outside this lab's guarantees.

Cancellation is a distinct Ed25519-signed event recorded **before** ATTEMPTED. While a command holds the local execution lock it cannot be cancelled through the journal; use the independent incident/change-freeze procedure if needed. Revocation of credentials during a running apply can itself cause a partial cloud operation. Do not treat cancellation as atomic rollback.

## 4. The Hammer's fixed Terraform command

The original runtime export is a new root-only program. It rechecks the existing Gate 15 protected observation pair, exact saved binary and Gate 16 metadata under the operator lock with runtime credential absence. It encrypts the binary in memory with OpenSSL CMS AES-256-GCM to the independently verified executor recipient certificate, returning only base64 ciphertext. It never prints raw plan bytes, signs approvals, accesses AWS or applies.

The separate executor decrypts to private memory, verifies the SHA-256, creates a dedicated private persistent work directory, reconstructs the deterministic configuration with the exact reviewed catalog, and compares its manifest to the original unbound and backend-bound digests. The pinned Terraform 1.14.8 and packed AWS 6.66.0 toolchain comes from the exact reviewed release installed on the separate executor. No arbitrary providers, plugins or downloaded modules.

The 1.14.8 archive inspection checks exact member set, file-size bounds, module list, embedded source file bytes, lockfile, empty prior and refreshed state, serial and lineage, with no extra config, symlinks or traversal. It independently reruns native `terraform show -json` and requires the digest of its exact output to equal the Gate 14 policy receipt. The existing plan parser must still describe one create, zero updates/destroys/replacements/reads; Checkov and OPA must again pass with the exact policy-bundle pin. The root snapshot is authenticated through the existing independent operator channel, not remote attestation.

The only mutation command exposed by the fixed toolchain is:

```bash
terraform apply -input=false -no-color -lock-timeout=0s -parallelism=1 review.tfplan
```

The executor calls the pinned binary via an argument array and a cleaned environment, never a shell. There is no plan, destroy, `-target`, `-replace`, `-refresh-only`, variables, workspace changes, `-lock=false`, unapproved endpoint, command or automatic apply retry. Saved-plan apply does not ask Terraform's interactive approval question: the ticket and anchor controls are the independent authorization.

### 4.1 Native state lock and residual race

The S3 backend is the existing exact managed key, default workspace, versioned encrypted bucket and `use_lockfile=true`. Terraform itself acquires the lock and checks stale state (lineage and serial). Before launching the command, Gate 17 independently checks the exact S3 object version, ETag, bytes, serial/lineage, versioning, owner, lock absence and current read-only inventory and selected targets. It rechecks the staged plan and reviewed file tree immediately before execution.

**Important boundary:** Terraform's lock is acquired inside the apply process, after the external preflight. Native stale-plan checks are not a compare-and-swap on the independently approved S3 VersionId; nor do they lock every AWS resource or IAM policy. The lab requires an administrator-enforced exclusive sandbox change window (no other writers, agents, pipelines, human changes or role reconfiguration to these state/target resources) plus native Terraform locking. No arbitrary tenant, production, concurrent-controller or strict race-free claim. If an exclusive window cannot be enforced, **do not execute**. Do not release or bypass the Terraform lock to work around this boundary.

## 5. Source installation and offline validation

The downloadable ZIP is an incremental overlay on the reviewed Gates 01–16 source, not a complete repository or prebuilt runtime archive. Unzip at repository root.

```text
schemas/execution.py
security/gate17/plan_export.py
scripts/operations/
  gate17_authority.py
  gate17_role.py
  gate17_live.py
  gate17_toolchain.py
  gate17_execute.py
  install_gate17_toolchain.py
  build_gate17_release.py
  rotate_gate17_release.py
scripts/validation/gate17_check.py
tests/unit/test_gate17.py
patches/gate17-execution.patch
gates/gate17.md
gates/gate17-testing.md
```

The only existing file patched is the Gate 06 release builder's gate selector. Only the root encrypted exporter is added to the agent runtime release. All approver, execution, installer and independent AWS code remain on reviewed off-host source. No agent allowlist, firewall, catalog, prior role policy or checkpoint changes.

```bash
git status --short
git apply --check patches/gate17-execution.patch
git apply patches/gate17-execution.patch

uv venv --python 3.12 .venv-gate17
uv pip install --python .venv-gate17/bin/python --require-hashes --only-binary :all: \
  -r runtime/requirements.lock \
  -r runtime/gate05-requirements.lock \
  -r runtime/gate10-requirements.lock
source .venv-gate17/bin/activate
python scripts/validation/gate17_check.py
python -m unittest discover -s tests/unit -v
python -m unittest discover -s tests/security -v
# Optional after section 7 toolchain installation; harmless local terraform_data only:
python scripts/validation/gate17_check.py --native-root /opt/heph-executor/toolchain
```

The native validator generates a brand-new isolated local fixture using Terraform's built-in terraform_data provider. It applies that local fixture once, checks local state and rejects its stale replay. It does not use the AWS provider, cloud state, credentials or HEPH plan. The normal test suite uses actual OpenSSL crypto and filesystem journals, real fixture LangGraph workflows and explicit AWS/Terraform mocks. Native AWS provider handshake and live apply must be verified on the actual designated executor host. Do not claim a native local Terraform pass validates AWS IAM/provider compatibility.

Review and commit source; never commit .heph/, .venv-gate17/, local plan/ciphertext, private target/state, raw logs, signed private artefacts, keys or temporary work directory.

## 6. Human-operated release rotation

Gate 17 uses the same digest-bound release rotation as Gate 14. The instructions below concern the **human management-plane installation**, not an automated workload apply. The old Gate 16 runtime EC2 instance and its encrypted root volume will be destroyed and recreated. Complete, or explicitly record the blocked status of, Gate 16 live acceptance first. Do not promote a runtime with the Gate 11–13 required protections missing. This destroys previous local plans/logs; preserve approved sanitized evidence and any separately authorized restricted forensic originals before destroying a host. A digest alone cannot reconstruct a deleted original. Do not use this procedure for a stateful production instance. Do not clear or reseed the managed workload Terraform state; verify that it remains the Gate 09 initial empty state. Stop if it is not empty or a lock exists.

### 6.1 Verify prerequisites and generate approved target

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
# Read-only Gate 09 empty-state verification; do not pass the creation flag.
python scripts/operations/seed_gate09_state.py
STATE_BUCKET="heph-dev-tfstate-$HEPH_EXPECTED_ACCOUNT_ID-$HEPH_REGION"
# Privately record the initial version ID and ETag for later comparison.
aws s3api head-object --profile "$AWS_PROFILE" --region "$HEPH_REGION" \
  --bucket "$STATE_BUCKET" --expected-bucket-owner "$HEPH_EXPECTED_ACCOUNT_ID" \
  --key dev/managed/ec2/terraform.tfstate
python scripts/operations/rotate_gate17_release.py prepare-target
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
cat .heph/gate17/target.json
git check-ignore .heph/gate17/target.json
~~~

If git check-ignore fails, add .heph/ and .venv-gate17/ to local Git
exclude before proceeding. Do not commit account-specific target
metadata, release binaries, state, plans or local configurations.
The target file must agree exactly with the reviewed workload foundation,
approved account/region and Gate 04 AMI. Stop on any mismatch.

### 6.2 Build the new content-addressed archive

Set the full independently reviewed Git commit containing the unchanged exact Gate 08 catalog. Do not substitute a branch name or the example build's synthetic fixture commit.

~~~bash
export CATALOG_REVISION=REPLACE_WITH_FULL_REVIEWED_COMMIT_SHA
git show --stat "$CATALOG_REVISION"
git ls-tree -r "$CATALOG_REVISION" -- infra/terraform/catalog
~~~

~~~bash
python scripts/operations/fetch_gate09_provider.py
python scripts/operations/fetch_gate11_agentsh.py
python scripts/operations/fetch_gate12_pipelock.py
python scripts/operations/fetch_gate14_opa.py
python scripts/operations/build_gate17_release.py \
  --target-file .heph/gate17/target.json \
  --catalog-revision "$CATALOG_REVISION" \
  --provider-zip .heph/gate09/provider/terraform-provider-aws_6.66.0_linux_amd64.zip \
  --agentsh-archive .heph/gate11/download/agentsh_0.20.6_linux_amd64.tar.gz \
  --pipelock-archive .heph/gate12/download/pipelock_3.9.0_linux_amd64.tar.gz \
  --opa .heph/gate14/download/opa_linux_amd64_static

export RELEASE_SHA256=REPLACE_WITH_ACTUAL_BUILD_SHA256
export RELEASE_FILE="$PWD/.heph/gate17/$RELEASE_SHA256.tar.gz"
git check-ignore "$RELEASE_FILE"
~~~

The trusted build verifies and includes the two selected AgentSH executables, the Pipelock executable, the OPA executable, the separate hash-locked Checkov vendor, and upstream licenses. It uses the three original hash-locked dependency files and the separate Gate 14 Checkov lock with Linux x86-64 Python 3.12 wheels, plus the original pinned
Terraform 1.14.8 binary and checksum. It packages explicit source files,
not the entire repository or operator environment. It explicitly excludes the evidence and approval signers, private keys, broker, approval contracts and independent AWS review code. Only the new root encrypted plan exporter is added; the Gate 17 executor, schemas, private keys and policy builder stay off-host. The expanded 1 GiB and compressed 400 MiB limits are unchanged from Gate 14. The target, reviewed catalog, validation code, packed provider ZIP and mirror
configuration are included in the digest. Use approved package and binary sources. The
release is content-addressed but not asserted bitwise reproducible.

### 6.3 Upload the new release object before rotation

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

### 6.4 Pause and remove only the old runtime instance

~~~bash
python scripts/operations/rotate_gate17_release.py pause
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate17-pause.tfplan
terraform -chdir="$RT" show gate17-pause.tfplan
~~~

Expected: 0 add, 0 change, **1 destroy** (module.runtime.aws_instance.runtime[0]).
Root disk deletion follows the existing instance lifecycle. No endpoint,
security group, S3 bucket, policy or other resource deletion. If any other
resource change appears, stop and reconcile. Do not use targeted destroy or
forceful state manipulation to make the count fit. Reconfirm account,
default workspace and the exact reviewed saved plan before applying.

~~~bash
python scripts/validation/gate01_check.py
terraform -chdir="$RT" apply -input=false gate17-pause.tfplan
~~~

Wait until the old instance terminates and its ENI is gone. The endpoints
remain active and billable. The rotate command independently verifies the
paused baseline; if eventual consistency causes a failure, wait and
recheck. Do not broaden permissions to get past the check.

### 6.5 Rotate the two local configurations

~~~bash
python scripts/operations/rotate_gate17_release.py rotate --release-file "$RELEASE_FILE"
python scripts/validation/gate04_check.py --config-check
~~~

This command performs read-only AWS verification and local configuration
writes only; it does not apply infrastructure. It rechecks the current
sealed IAM, old release and paused network, recomputes the expected
target from the verified workload baseline, reads the target and verifies the catalog pin/content and provider ZIP inside
the new archive, verifies pinned AgentSH, Pipelock and OPA executables, the prior Gate 13 and Gate 14 archive members, exact reviewed policy files and Checkov package markers, plus exact Gate 15 capture/control-path source, exact Gate 16 and Gate 17 root export sources and the new object checksum and recompiles the
identity with only the release digest changed. Local backups under
.heph/gate17/ are created exclusively. The two local rewrites are not a
transaction. If any step fails, stop and inspect backups and actual
cloud state. Do not rerun blindly, reset state or apply with mismatched
digests. Restore reviewed matching config only after checking the actual
IAM and endpoint state; never restore an old policy during a live rotation.

### 6.6 Review and apply exact policy changes

Identity first; only the runtime permission boundary and inline grants
should change, with discovery/planner/verifier/deployment unchanged.

~~~bash
terraform -chdir="$ID" plan -input=false -lock-timeout=30s -out=gate17-identity.tfplan
terraform -chdir="$ID" show gate17-identity.tfplan
~~~

Expected 0 add, 2 change, 0 destroy: aws_iam_policy.boundary["runtime"]
and aws_iam_role_policy.grants["runtime"]. Only the exact release
object ARN in the allow and/or matching deny outside the approved object
should change. Review model and role permissions and quarantine.
Only after these checks:

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate03_check.py --config-check
terraform -chdir="$ID" apply -input=false gate17-identity.tfplan
python scripts/validation/gate03_check.py
~~~

Now rotate the S3 gateway endpoint policy while launch=false:

~~~bash
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate17-endpoint.tfplan
terraform -chdir="$RT" show gate17-endpoint.tfplan
~~~

Expected 0 add, 1 change, 0 destroy:
module.runtime.aws_vpc_endpoint.s3, exact release object only.
Planner state/lock rules, route tables and endpoint attachments unchanged.
No runtime instance, no network opening.

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" apply -input=false gate17-endpoint.tfplan
~~~

IAM and endpoint policy propagation can take time. Stop on any unexpected
change or policy mismatch. Always review saved plans before applying;
this lab does not authorize arbitrary Terraform operations.

### 6.7 Relaunch the private runtime

~~~bash
python scripts/validation/gate04_check.py --enable-launch
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate17-launch.tfplan
terraform -chdir="$RT" show gate17-launch.tfplan
~~~

Expected one EC2 add only (same private placement, same profile, approved
AMI, IMDSv2, encrypted root, no public IP, digest-bound verified release).
Review and apply only the exact plan.

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" apply -input=false gate17-launch.tfplan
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

## 7. Establish the independent executor BEFORE starting the planning workflow

Use a **dedicated Linux x86-64 Ubuntu 24.04/Python 3.12 management host**, separate from HEPHAESTUS (recommend at least 8 GiB RAM and 10 GiB available encrypted disk for temporary work and the packed/unpacked provider, including recovery files). It has no agent UID or agent runtime. The executor OS account is non-root, exclusively controlled by the approved operator. The trusted repo checkout and installed toolchain must be protected from other users; private work storage outside the repo is owned by the executor with 0700 directories and 0600 files. Use approved TLS/DNS, a synchronized clock and authenticated management channels. No shared classroom credentials.

### 7.1 Install the exact same reviewed runtime release as a read-only toolchain

On the separate executor, independently obtain the exact reviewed Gate 17 release from section 6 through the approved administrator transfer. Verify its SHA-256 against the retained release pin, not a value in a candidate. Root must execute the installer from a **reviewed, root-controlled copy** of the Gate 17 source (including its fixed bootstrap module), not a mutable agent/user checkout.

```bash
# On executor, use the actual separately retained digest and approved paths.
sudo /usr/bin/python3 -I -B /path/to/reviewed-root-owned-checkout/scripts/operations/install_gate17_toolchain.py \
  --release "$RELEASE_FILE" --expected-sha256 "$RELEASE_SHA256"

sudo stat -c '%a %U %G %n' /opt/heph-executor/toolchain/bin/terraform \
  /opt/heph-executor/toolchain/bin/opa \
  /opt/heph-executor/toolchain/release.sha256
/opt/heph-executor/toolchain/bin/terraform version
python scripts/validation/gate17_check.py --native-root /opt/heph-executor/toolchain
```

The installed protected toolchain includes native Terraform 1.14.8, the pinned packed AWS 6.66.0 provider, pinned policy engines and lockfiles, catalog, and exact source. The installer refuses to overwrite an existing toolchain; provision a clean executor or perform a separately reviewed root-owned replacement while idle, not an in-place mutation during execution. It refuses an actual HEPH runtime host. The separate executor verifies the root-protected marker, Terraform binary SHA-256, provider ZIP hash, catalog and policy pin. A root-compromised executor invalidates these assumptions.

**Mandatory provider smoke test on this actual executor before any live workflow.** Use an isolated local config and the exact installed packed mirror, no cloud credentials or backend. The AWS provider is substantial; a successful checksum/install does not prove the provider process can start on this host. On the actual designated host, this must pass even though the offline lab environment's native provider handshake did not.

```bash
umask 077
PROBE=$(mktemp -d)
mkdir -m 0700 "$PROBE/home" "$PROBE/tmp"
cat > "$PROBE/main.tf" <<'EOF'
terraform {
  required_version = "= 1.14.8"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "= 6.66.0"
    }
  }
}
EOF
cp /opt/heph-executor/toolchain/infra/terraform/catalog/.terraform.lock.hcl "$PROBE/"
cat > "$PROBE/home/terraform.rc" <<'EOF'
disable_checkpoint = true
provider_installation {
  filesystem_mirror {
    path = "/opt/heph-executor/toolchain/provider-mirror"
    include = ["registry.terraform.io/hashicorp/aws"]
  }
}
EOF
TF=/opt/heph-executor/toolchain/bin/terraform
(
  set -e
  cd "$PROBE"
  env -i PATH=/usr/bin:/bin HOME="$PROBE/home" TMPDIR="$PROBE/tmp" \
    TF_CLI_CONFIG_FILE="$PROBE/home/terraform.rc" AWS_CONFIG_FILE=/dev/null \
    AWS_SHARED_CREDENTIALS_FILE=/dev/null AWS_EC2_METADATA_DISABLED=true \
    "$TF" init -backend=false -input=false -lockfile=readonly -no-color
  env -i PATH=/usr/bin:/bin HOME="$PROBE/home" TMPDIR="$PROBE/tmp" \
    TF_CLI_CONFIG_FILE="$PROBE/home/terraform.rc" AWS_CONFIG_FILE=/dev/null \
    AWS_SHARED_CREDENTIALS_FILE=/dev/null AWS_EC2_METADATA_DISABLED=true \
    "$TF" providers schema -json >/dev/null
)
```

Require both commands success; if not, stop and investigate host architecture, disk, memory, filesystem execution permissions, native plugin startup and pinned dependencies. Do not turn off checking or choose a different provider to pass. The directory contains synthetic config and binaries only; remove the exact temporary probe directory after confirming no useful diagnostic must be retained. Do not treat this as a cloud apply test.

### 7.2 Private transfer and journal directories

On the independent executor as the non-root operator, use approved encrypted storage outside the repo:

```bash
umask 077
EXEC_HOME="$HOME/heph-execution"
mkdir -m 0700 "$EXEC_HOME" || exit 1   # must be new
mkdir -m 0700 "$EXEC_HOME/work" "$EXEC_HOME/journal"
XJOURNAL="$EXEC_HOME/journal"
XJOURNAL_ID=$(/usr/bin/openssl rand -hex 16)
XHEAD=$(printf '%064d' 0)
# Recipient key is only for transport; it is NOT the approval signing key.
(
  set -e
  test ! -e "$EXEC_HOME/recipient-private.pem"
  test ! -e "$EXEC_HOME/recipient-cert.pem"
  /usr/bin/openssl req -x509 -newkey rsa:3072 -nodes -days 2 \
    -subj '/CN=heph-gate17-executor' \
    -keyout "$EXEC_HOME/recipient-private.pem" -out "$EXEC_HOME/recipient-cert.pem"
)
chmod 0600 "$EXEC_HOME/recipient-private.pem"
sha256sum "$EXEC_HOME/recipient-cert.pem"
base64 -w0 "$EXEC_HOME/recipient-cert.pem"
```

Retain the exact authenticated certificate byte SHA and its single-line base64 representation through the independently authenticated operator channel; the cert is public, private key stays on executor only. The RSA certificate is self-signed for this pinned recipient transport, not a public PKI identity proof. Treat the decrypted plan as sensitive; plan data may embed input values or state. Do not paste plan bytes into a public channel, SSM transcript, Jira, Git or class submission. Use only the encrypted ciphertext through the approved SSM transfer procedure.

The independent anchor custodian retains execution journal ID, sequence 0, genesis head and later accepted heads **outside the executor's writable volume**. Never recreate an existing journal or reset its head in order to retry. Establish separate private custodian/approval/execution directories, not a shared writable filesystem. For the classroom, separate trusted OS users and separately controlled anchor records can simulate roles; organizational assurance needs actual distinct identities and protected storage.

### 7.3 Gate 16 trust on the newly rotated host

Follow Gate 16 sections 7–8 using the **Gate 17 release and fresh host**. Before starting workflow, confirm the required Gate 11–15 live controls via SSM, record machine-id SHA in authenticated instance context, prepare evidence and approval keys and anchors, compute independent policy-bundle pin, and construct the new Gate 16 trust using .heph/gate17/target.json instead of the Gate 16 target path and the actual Gate 17 release digest.

No prior mandate or binary from the destroyed Gate 16 host can authorize this release. The Gate 15 custody chain can retain earlier records; its latest actual evidence for approval must correspond to this new workflow. Name the approved Gate 16 reviewer as the read-only role with existing inventory and S3 access, not the runtime roles. It needs read-only postcondition calls (DescribeInstances, DescribeVolumes, DescribeSecurityGroups, exact state read/versioning/list), not cloud-write permission.

On the trusted SSM session, verify the new exporter is protected and there is no executor or authority source on the runtime:

```bash
sudo stat -c '%a %U %G %n' /opt/heph/runtime/security/gate17/plan_export.py
sudo test ! -e /opt/heph/runtime/scripts/operations/gate17_execute.py
sudo test ! -e /opt/heph/runtime/scripts/operations/gate17_role.py
sudo test ! -e /opt/heph/runtime/schemas/execution.py
sudo test ! -e /opt/heph/runtime/scripts/operations/gate16_mandate.py
sudo test ! -e /run/heph-gate13/runtime-credentials.json
```

## 8. Create the bounded human-only deployment role

### 8.1 Explicit privilege decision

The existing Gate 03 `/heph/dev/heph-dev-deployment` stays **fully quarantined**; original runtime, discovery, planner, verifier and endpoint policies stay intact. Instead add a separately named role `/heph-gate17/heph-gate17-execution` for the dedicated executor, with a reviewed permissions boundary and inline grant generated from this approved target. No runtime instance profile is attached, no trust to HEPH principals, no new network access from runtime. The executor bootstrap role must be pre-existing, same-account, independent of Gate 16 reviewer, using an approved short-lived named human profile. Its own policy should allow only exact IAM read operations on the new role/boundary and STS AssumeRole of that specific role; no independent EC2/state mutation or IAM write access. The IAM administrator who provisions this role is **not** the agent or executor operator.

A prerequisite is a real independently administered exclusive change window: freeze other automation and human writers for the managed state key and target resources, prevent concurrent workload changes, prevent agent runs during final review/apply, keep external approval and execution heads consistent. Review account SCPs, bucket policies, session policies and all other principals. IAM cannot inspect a Terraform plan file or signature, restrict launches to exactly one API call, or enforce plan-specific human consent by itself. The trusted executor and operational separation enforce those properties. The role envelope is broader than one selected plan (approved target subnets/SG/AMI and allowed small instance types). It is not safe to expose this role to a general-purpose agent or untrusted human.

### 8.2 Generate and inspect the policy files (no cloud changes)

The admin uses the independently verified Gate 16 trust file and pin. Establish a fixed UTC start and expiry (maximum 45 minutes), allowing time for IAM propagation and the short-lived ticket. There must be at least 660 seconds left in the approved window at role assumption; otherwise the executor rejects the attempt.

```bash
# Set actual values before proceeding:
# APPROVAL_TRUST_FILE, APPROVAL_TRUST_PIN, EXECUTOR_ROLE_ARN, EXECUTOR_PROFILE,
# WINDOW_START (UTC YYYY-MM-DDTHH:MM:SSZ), WINDOW_END (same, <=45 min later).
umask 077
POLICY_DIR="$HOME/heph-gate17-policy-review"
mkdir -m 0700 "$POLICY_DIR" || exit 1   # must be new
python scripts/operations/gate17_execute.py role-bundle \
  --approval-trust "$APPROVAL_TRUST_FILE" --approval-trust-sha256 "$APPROVAL_TRUST_PIN" \
  --executor-role-arn "$EXECUTOR_ROLE_ARN" \
  --window-starts-at "$WINDOW_START" --window-expires-at "$WINDOW_END" \
  > "$POLICY_DIR/bundle.json"

export POLICY_DIR
python - <<'PY'
import json,os
from pathlib import Path
d=Path(os.environ["POLICY_DIR"]);data=json.loads((d/"bundle.json").read_text())
for kind in ("trust","grants","boundary"):
    with (d/(kind+".json")).open("x") as f:
        json.dump(data["bundle"][kind],f,sort_keys=True,separators=(",",":"))
print("ROLE_BUNDLE_SHA256="+data["bundle_sha256"])
PY
```

Independently review the role bundle digest and policy with your administrator. The compiler refuses bundles exceeding the IAM policy-size limit (e.g., an oversized approved target list); do not truncate or widen a failed policy. The policies allow regional EC2 Describe* (read-only), specific image/subnet/group resources for RunInstances, constrained private ENI, small approved instance types with IMDSv2 and project tags, encrypted gp3 20–50 GB volume, launch-time tagging only, exact state read/write and lock lifecycle. They explicitly deny unlisted actions, wrong region/time/bucket/object/prefix/owner, arbitrary tag mutations and state deletion. No iam:PassRole, create/attach role, EC2 terminate/update, SSM, Bedrock, internet policy change, state version deletion or other state key. The packed provider can still request an unsupported action: if so, the operation fails closed; **do not add broad permissions to make the apply succeed**. This is an engineering candidate requiring actual AWS IAM policy validation and live sandbox acceptance.

Use IAM Access Analyzer validation if available to the approved administrator. Review actual findings and stop on errors, security warnings or unexpected scope. A successful syntax check is not proof of all runtime permissions or AWS provider behavior.

### 8.3 Provision only the independently reviewed new role

Human administrator only, from approved admin profile/account. This action changes IAM and is **not performed by the executor**. Confirm Gate 01 identity, exact target and exclusive change window. Account is the approved sandbox ID. These commands assume new role/policy names do not exist. If they exist, stop and reconcile their ownership, state and old session expiration; do not overwrite an existing role or policy from a prior lab.

```bash
python scripts/validation/gate01_check.py
# Set ADMIN_PROFILE, HEPH_EXPECTED_ACCOUNT_ID, HEPH_REGION to approved values.
aws sts get-caller-identity --profile "$ADMIN_PROFILE" --region "$HEPH_REGION"
BOUNDARY_ARN="arn:aws:iam::$HEPH_EXPECTED_ACCOUNT_ID:policy/heph-gate17/heph-gate17-execution-boundary"
(
set -e
aws iam create-policy --profile "$ADMIN_PROFILE" \
  --path /heph-gate17/ --policy-name heph-gate17-execution-boundary \
  --policy-document "file://$POLICY_DIR/boundary.json"
aws iam create-role --profile "$ADMIN_PROFILE" \
  --path /heph-gate17/ --role-name heph-gate17-execution \
  --assume-role-policy-document "file://$POLICY_DIR/trust.json" \
  --permissions-boundary "$BOUNDARY_ARN" --max-session-duration 3600
aws iam put-role-policy --profile "$ADMIN_PROFILE" --role-name heph-gate17-execution \
  --policy-name heph-gate17-execution --policy-document "file://$POLICY_DIR/grants.json"
)
```

Review returned identity/ARN and exact readback. Require no attached managed grant policies, no extra inline grants, no instance profile, exact boundary default version, exact time-windowed trust to pre-approved executor. Gate 17 verifies these via IAM API before ATTEMPTED and again before assuming the role. Independent reviewer remains read-only. No broad test trust and no temporary HEPH role assumption. If IAM propagation is incomplete or policies disagree, stop and review, never make the trust wildcard. Gate 03/04 checks must still pass for original roles/runtime before proceeding.

### 8.4 Create independent ExecutionTrust

On trusted reviewed source, create private typed trust from independently approved values. Transfer authenticated public keys and read-only copies of Gate 16 trust and execution trust to the approver and executor, keeping private signing and transport keys separate. A change to any trust pin/window/role/policy requires a separately reviewed trust configuration and journal, not automatic rollover.

```bash
export EXECUTION_TRUST_FILE="$EXEC_HOME/execution-trust.json"
export APPROVAL_TRUST_FILE APPROVAL_TRUST_PIN EXECUTOR_ROLE_ARN EXECUTOR_PROFILE
export XJOURNAL_ID WINDOW_START WINDOW_END RELEASE_SHA256
export ROLE_BUNDLE_SHA256   # actual independently reviewed bundle digest
python - <<'PY'
import os
from pathlib import Path
from scripts.operations import gate16_authority as a,gate17_role as r
from core.contract_io import digest
from schemas.approval import ApprovalTrust
from schemas.execution import ExecutionTrust
e=os.environ
ap=a.read_model(ApprovalTrust,Path(e["APPROVAL_TRUST_FILE"]))
assert digest(ap)==e["APPROVAL_TRUST_PIN"]
t=ExecutionTrust(schema_version="HEPH-GATE17-TRUST-1",approval_trust_sha256=digest(ap),
    execution_journal_id=e["XJOURNAL_ID"],executor_role_arn=e["EXECUTOR_ROLE_ARN"],
    executor_profile=e["EXECUTOR_PROFILE"],window_starts_at=e["WINDOW_START"],
    window_expires_at=e["WINDOW_END"],role_bundle_sha256=e["ROLE_BUNDLE_SHA256"],
    toolchain_release_sha256=e["RELEASE_SHA256"],deployment_role_name=r.ROLE_NAME)
r.check_trust(t,ap)
fd=os.open(e["EXECUTION_TRUST_FILE"],os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
with os.fdopen(fd,"wb") as f:f.write(a.dump(t))
PY
EXECUTION_TRUST_PIN=$(python scripts/operations/gate17_execute.py trust-pin --execution-trust "$EXECUTION_TRUST_FILE")
```

Retain the actual trust digest, role-bundle pin, independently verified key pins, chain IDs and exact accepted heads outside the ledgers. Never calculate expected heads from the incoming journal files. Review the exclusive window and confirm the executor host IAM read/assume permissions work before starting. This local lab's signer identity is key custody, not MFA or IdP verification.

## 9. Generate, seal, hand off and encrypt one exact plan

**Prepare everything in sections 7–8 before the run.** The 15-minute plan, five-minute Gate 16 mandate, and two-minute root snapshot bounds are deliberate; plan transfer, signer, custodian, reviewer, executor and anchor custodian should be coordinated. If time runs out, stop and make a brand-new workflow if the protected state is still independently verified empty. No TTL override or clock manipulation.

1. Via the approved SSM session, run the actual Gate 14 live checker once on the new runtime; expect two protected Gate 15 markers, PLAN_VALIDATED then AWAITING_APPROVAL. Retain exact start/review run IDs and binary digest. Complete Gate 15 independent identity/network/workload baseline and exact state checks; seal the evidence against the current independently retained chain head. Do not start a second agent workflow.
2. Before signing the short-lived mandate, encrypt the exact saved plan for the independent executor. The approved root operator receives the authenticated CERT_B64 and CERT_PIN from the separate executor, and PLAN_SHA from the reviewed run. These are not model-supplied values. In SSM:


```bash
# On the dedicated HEPH runtime through approved authenticated SSM.
# START_RUN/REVIEW_RUN are actual protected run identifiers.
sudo /usr/bin/python3 -I -B /opt/heph/runtime/security/gate17/plan_export.py \
  --start-run "$START_RUN" --review-run "$REVIEW_RUN" \
  --plan-sha256 "$PLAN_SHA" --recipient-cert-base64 "$CERT_B64" --cert-sha256 "$CERT_PIN"
```

Expect only base64 ciphertext from CMS, no plan or credential. Transfer complete ciphertext (not prompt, echo, SSM status line or error text) through the approved encrypted artifact channel into `$EXEC_HOME/plan.cms.b64` with 0600 permissions. A normal terminal may wrap lines; whitespace is permitted on ciphertext decoding, truncation/mutation is not. An SSM transcript may retain ciphertext, so follow the organization's retention rules and protect corresponding private key. Never transfer the unencrypted plan. A digest mismatch or CMS failure blocks execution. If the plan is too large for your approved transfer method, stop and arrange a reviewed transfer instead of weakening runtime egress.

3. Complete Gate 16 sections 8–9 on this same exact plan: fresh root snapshot, actual explicit APPROVE, broker register, then a newer protected snapshot and independent AWS reviewer consume. Keep the real consumed journal head AHEAD independently acknowledged. Handoff itself still says deployment_authorized=false. Transfer verifiable private read copies of current full evidence ledger and approval journal through trusted channels to approver/executor.
4. After the CONSUMED timestamp (strictly later, UTC seconds granularity), take a new snapshot of the exact same two run IDs:

```bash
sudo /usr/bin/python3 -I -B /opt/heph/runtime/security/gate16/review_export.py \
  --start-run "$START_RUN" --review-run "$REVIEW_RUN"
```

Transfer exact LF-terminated root snapshot REVIEW to signer and executor. It is private, and must be fresh; keep the exact snapshot identical for authorization and execution. It is not another workflow resume. Do not advance the evidence or Gate 16 journal while executing these steps.

## 10. Authorize and execute

### 10.1 Argument setup

On each workstation, use local approved paths to the trust files, independently pinned heads and public keys; all chains remain distinct private directories. Variables EHEAD, AHEAD, XHEAD are **independently retained current heads**, not calculated from received files. The initial XHEAD is all zeros only for a genuinely new empty execution journal.

```bash
TRUST_ARGS=(--approval-trust "$APPROVAL_TRUST_FILE" --approval-trust-sha256 "$APPROVAL_TRUST_PIN"
    --execution-trust "$EXECUTION_TRUST_FILE" --execution-trust-sha256 "$EXECUTION_TRUST_PIN"
    --evidence-public-key "$EVIDENCE_PUBLIC" --approval-public-key "$APPROVAL_PUBLIC")
EVIDENCE_ARGS=(--evidence-ledger "$EVIDENCE_LEDGER" --evidence-head "$EHEAD"
    --authority-journal "$AUTHORITY_JOURNAL" --authority-head "$AHEAD"
    --review "$REVIEW" --mandate-id "$MANDATE_ID")
JOURNAL_ARGS=(--execution-journal "$XJOURNAL" --execution-head "$XHEAD")
```

### 10.2 Human approval signer (not executor)

```bash
python scripts/operations/gate17_execute.py preview "${TRUST_ARGS[@]}" "${EVIDENCE_ARGS[@]}" "${JOURNAL_ARGS[@]}"
```

Review actual binding, selection, business request, exact binary SHA and handoff SHA; confirm independent evidence and approval heads and the approved change window. A preview is not authorization. If your change control requires deeper raw plan inspection, arrange a separate confidential review or deny.

```bash
read -r -p "Type EXECUTE followed by the exact plan SHA and mandate ID: " CONFIRM
TICKET="$APPROVER_HOME/execution-ticket-$MANDATE_ID.json"
python scripts/operations/gate17_execute.py authorize "${TRUST_ARGS[@]}" "${EVIDENCE_ARGS[@]}" "${JOURNAL_ARGS[@]}" \
  --private-key "$APPROVAL_PRIVATE" --confirm "$CONFIRM" --output "$TICKET"
```

Expected EXECUTION_TICKET_SIGNED_NOT_ATTEMPTED with short expiry, execution ID and ticket SHA. Distinct signature domain from Gate 16. Transfer only signed ticket and verified public keys to independent executor. Do not transfer signing key or prompt the agent to approve.

### 10.3 Independent executor (non-root interactive terminal only)

Review current change-window controls; ensure no other automation/writers to target resources, no concurrent HEPH run, and actual IAM role remains as approved. The executor's named profile and reviewer's named profile must already be authenticated through the approved human credential flow. The code explicitly opens each profile; do not inject ambient credentials or configure endpoint/proxy overrides.

```bash
umask 077
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN AWS_SECURITY_TOKEN
unset AWS_WEB_IDENTITY_TOKEN_FILE AWS_ROLE_ARN AWS_CONTAINER_CREDENTIALS_RELATIVE_URI
unset AWS_CONTAINER_CREDENTIALS_FULL_URI AWS_CONTAINER_AUTHORIZATION_TOKEN
unset AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE AWS_CONFIG_FILE AWS_SHARED_CREDENTIALS_FILE
unset AWS_CA_BUNDLE AWS_DEFAULT_PROFILE AWS_REGION AWS_DEFAULT_REGION
unset HTTP_PROXY HTTPS_PROXY ALL_PROXY http_proxy https_proxy all_proxy
# Ensure no AWS_ENDPOINT_URL or AWS_ENDPOINT_URL_* overrides.
export AWS_EC2_METADATA_DISABLED=true
read -r -p "Confirm EXECUTE followed by exact plan SHA and mandate ID: " CONFIRM
python scripts/operations/gate17_execute.py execute "${TRUST_ARGS[@]}" "${EVIDENCE_ARGS[@]}" "${JOURNAL_ARGS[@]}" \
  --ticket "$TICKET" --encrypted-plan "$EXEC_HOME/plan.cms.b64" \
  --recipient-cert "$EXEC_HOME/recipient-cert.pem" --recipient-private-key "$EXEC_HOME/recipient-private.pem" \
  --work-parent "$EXEC_HOME/work" --confirm "$CONFIRM"
```

The executor reads the exact three anchored chains, verifies the Ed25519 decision, decrypts and verifies the saved binary, inspects embedded config and prior state, re-renders config, re-scans exact plan, verifies the selected target, IAM role, state and empty workload. It validates native tools, policy and all expected IDs. Before acquiring any mutation credentials it emits:

```text
status: ATTEMPT_RECORDED_AWAITING_INDEPENDENT_ANCHOR
sequence: <actual new sequence>
head_sha256: <actual committed ATTEMPTED record hash>
apply_invoked: false
```

**Do not simply copy the displayed hash into the terminal.** The independent anchor custodian records and acknowledges this exact newly committed middle head through the approved separate channel. Only then the executor operator types `ACK <actual-new-head-sha256>` within 30 seconds. The signature and snapshot must remain current. This ceremony is deliberately human interactive; no scripted ACK or automatic bypass. Abort if independent acknowledgement cannot be obtained.

The broker then checks IAM again, assumes only the exact temporary deployment role for 900 seconds, verifies STS identity, initializes the fixed backend with no replan or migration, checks the exact state version/lineage and lock/inventory again through the independent reviewer, validates staged plan bytes, and invokes the fixed command once. Subprocess credentials are delivered only via a clean temporary environment, not Terraform config, argv or any returned output. Terraform holds its native state lock. The apply subprocess has a bounded 600s timeout. A real EC2 instance/root disk and CloudWatch detailed-monitoring costs begin if successful. No public IP, inbound/outbound SG rules, IAM instance profile, SSH key or user data. Verify cost approval before execution.

### 10.4 Independently verify the result

Exit code zero alone is not success. The reviewer reads exact managed S3 state and checks new version, same lineage, strictly advanced serial, expected single managed resource at module.workload.aws_instance.this, exact account/region, no lock and unchanged version/content over subsequent verification. It independently verifies exactly one nonterminated workload VPC instance (running, expected ID, AMI/type/subnet/SG, no public IP/association or IAM profile/key), monitoring, IMDSv2, source-dest-check, expected tags, empty SG rules, one attached encrypted gp3 root volume with exact size and delete-on-termination. No arbitrary replay. These are scoped point-in-time postconditions; they are not a complete account-level security assessment.

Expected on **actual live success** (illustrative fields, not an observed cloud result):

```json
{
  "status": "APPLIED_VERIFIED",
  "result": {
    "status": "APPLIED_VERIFIED",
    "apply_invoked": true,
    "state_sha256": "<actual resulting state identity SHA>",
    "instance_sha256": "<actual instance identifier SHA>",
    "finished_at": "<actual UTC timestamp>"
  }
}
```

The real output also includes execution ID, journal sequence/head and private work directory. Independently acknowledge the result head and retain the exact journal records, reviewed scope, prior/new state identity references, approved release, ticket/mandate, root ciphertext and permitted protected evidence according to institutional policy. No raw plan or unredacted state/public submission. Verify actual AWS resources from the trusted management plane, not only from the receipt. The agent remains AWAITING_APPROVAL because execution authority and status reside in the independent journal. A future integration can ingest a separately validated sanitized receipt without granting the agent authority.

## 11. Cancellation, recovery and cleanup

### 11.1 Cancel before ATTEMPTED

On approver workstation, sign cancellation for the exact ticket with the same independently pinned approval key, distinct cancellation domain; transfer it to the executor. Cancellation can record withdrawal even after ticket expiry if not yet attempted.

```bash
read -r -p "Type CANCEL plus exact execution ID: " CANCEL_CONFIRM
python scripts/operations/gate17_execute.py sign-cancel "${TRUST_ARGS[@]}" \
  --ticket "$TICKET" --private-key "$APPROVAL_PRIVATE" \
  --confirm "$CANCEL_CONFIRM" --reason WITHDRAWN --output "$CANCELLATION"
# Executor: use separately acknowledged current XHEAD and the transferred signed file.
python scripts/operations/gate17_execute.py cancel "${TRUST_ARGS[@]}" "${JOURNAL_ARGS[@]}" \
  --ticket "$TICKET" --cancellation "$CANCELLATION"
```

Expected EXECUTION_CANCELLED; preserve new head. If already ATTEMPTED, this action is blocked; follow incident/change-freeze procedure instead. A signed but unregistered cancellation is not operative in the journal; coordinate independent notification.

### 11.2 Recovery (no retry)

After any action that may have changed journal state, update XHEAD from the independent anchor system, rebuild JOURNAL_ARGS and verify status:

```bash
python scripts/operations/gate17_execute.py status "${TRUST_ARGS[@]}" "${JOURNAL_ARGS[@]}"
```

- No ATTEMPTED record, known unchanged state: an expired ticket is no longer usable; only a fresh independently reviewed workflow.
- ATTEMPTED without result: **unknown** whether mutation happened. Freeze, retain original artifacts and exact independently anchored ATTEMPTED head.
- ABORTED_BEFORE_APPLY: journal terminal; do not reuse ticket even if no cloud write.
- APPLY_UNCERTAIN: even an error, timeout, process kill or failure to verify may have created real resources or written state. Do not re-run apply, destroy, reseed state, force-unlock, edit/import state, try to infer the expected head from the presented directory, or weaken IAM controls.
- A failed write/acknowledgement may leave a .pending or already-durable event. Stop and reconcile independently. Do not delete a pending marker just to proceed.

Under approved incident/change-control procedure, inspect actual AWS STS/IAM, managed state version and lock, actual EC2/EBS and CloudTrail records. Preserve local work directory and restricted Terraform recovery state if present; the tool deliberately does not auto-delete it. If state and inventory disagree, use separate authorized recovery procedures and evidence. Any subsequent remediation/new change requires fresh human review; no agent rollback privilege.

### 11.3 Role closure and human-controlled teardown

AWS denies non-identity operations outside the absolute change window, including existing assumed sessions; expiry is not permission to leave unwanted infrastructure. When no operation is running and investigation is complete, administrator disables further assumption/grants and waits for outstanding 900s sessions to expire before removing the dedicated role and boundary. Verify exact role ownership and attached policies; use approved admin procedures to remove only the gate's inline grant, role and boundary. Do not touch the quarantined original deployment role or delete the state bucket/key.

The created instance, root volume and detailed monitoring incur charges. The independent administrator must separately review and approve teardown using the actual managed state and reviewed configuration under a new change record. If there is any uncertainty, reconcile resources and state before teardown. No automatic destroy or reset/reseed to initial state in Gate 17. The executor has no termination or state deletion permission. Retain state versions and required forensic evidence. Subsequent create-only training exercises may require a newly provisioned sandbox/state lineage rather than reusing or clearing the original.

## 12. Acceptance criteria

### Offline

- [ ] Overlay applies cleanly on Gates 01–16; complete unit and security regression suite passes.
- [ ] Native Gate 11/12/14 checks pass; real Gate 17 Ed25519 and CMS tests pass.
- [ ] Actual pinned Terraform local saved-plan apply succeeds and stale replay fails.
- [ ] Release builds and safely extracts, exact exporter present; executor/signing/approval code excluded from agent runtime.
- [ ] Negative tests block signature, replay, archive tamper, state drift, policy denial, invalid IAM role, wrong clock, cancellation, lock and failed postconditions.
- [ ] Actual native AWS provider smoke test passes on independent designated executor before going live.

### Live (no fabricated success allowed)

- [ ] Previous required live gates pass, new Gate 17 runtime digest/host trusted, and isolated executor toolchain/profiles verified.
- [ ] Exact change window and independent policy review approved; original deployment role quarantined.
- [ ] Fresh workflow and Gate 15 signed evidence; Gate 16 valid consumed mandate; fresh root snapshot; separate execution decision.
- [ ] Encrypted exact plan transferred and verified, deterministic archive/config and native policy rerun passes.
- [ ] Independent read-only checks pass; ATTEMPTED head independently acknowledged before temporary mutation credentials; exact saved-plan invocation once with native locking.
- [ ] Actual managed state advances and independent cloud postconditions pass; APPLIED_VERIFIED only on success.
- [ ] Replay/cancellation/failure exercises performed using offline fixtures, not production or a second real apply.
- [ ] Role window closes and approved human cost/cleanup/recovery plan recorded.

Gate 17 is NOT live-accepted when only local fixture tests pass. Report BLOCKED or APPLY_UNCERTAIN when appropriate. A new independent executor, scoped role boundary and real native saved-plan execution mechanism have been implemented; AWS provider/platform compatibility, actual IAM policy evaluation and live sandbox exercise remain required. No claim of remote attestation, true exactly-once distributed execution, atomic AWS inventory lock, complete enterprise change management, trusted timestamp, immutable journals, mandatory MFA or unrestricted autonomous deployment.

## 13. Interview question

> A policy-compliant AI-generated Terraform plan is approved, then the S3 state object or AWS security group changes before execution. How does your design prevent the autonomous agent from deploying, what exactly is independently revalidated, and what is the residual race between the preflight and Terraform's native state lock?

A strong answer distinguishes the agent's capabilities, signed decision, evidence custody, IAM role, state/version validation, lock and native stale plan detection, third-party change freeze, one-attempt journal and real postconditions. It explicitly refuses production deployment without stronger coordination and does not claim that a valid signature means cloud state is safe.

**The Hammer is finally capable of acting—but the Forge cannot wield it on its own terms.**

## References for student review

- [HashiCorp Terraform apply command — saved plan mode and locking](https://developer.hashicorp.com/terraform/cli/commands/apply)
- [HashiCorp S3 backend — state and lockfile IAM permissions](https://developer.hashicorp.com/terraform/language/backend/s3)
- [AWS EC2 service authorization reference — actions, resources and condition keys](https://docs.aws.amazon.com/service-authorization/latest/reference/list_amazonec2.html)
- [AWS EC2 tag-on-create authorization](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/supported-iam-actions-tagging.html)
- [AWS EC2 resource-level launch policy example](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_examples_ec2_instances-subnet.html)

These references explain the underlying native controls; they do not certify the lab's generated policy or real AWS behavior.
