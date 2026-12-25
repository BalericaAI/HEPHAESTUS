# Gate 16 — HEPHAESTUS: The Mandate of the Forge

**Project:** HEPHAESTUS — Scenario 04, Autonomous Infrastructure Management  
**Gate:** 16 / Human-bound approval and delegation of authority  
**Predecessor:** Gate 15 — The Memory of the Forge (evidence custody)  
**Next boundary:** Gate 17 — Independent deployment execution (not implemented here)  
**Status:** Implemented and tested offline; live target-host and management-plane acceptance required.

> The Forge may reason. The Forge may propose. The Forge may remember. But the Forge may not grant itself a mandate.

## 1. Mission

The preceding gates provide a private AWS runtime, IAM role separation, typed infrastructure requests, discovery, deterministic catalog rendering, Terraform planning, durable LangGraph state, policy enforcement, process and network containment, and independently sealed evidence. HEPHAESTUS currently reaches `AWAITING_APPROVAL`. That is a successful terminal state for its planning workflow, not a failure to finish.

The missing property is **authority**. A plan can be technically valid, policy-compliant and backed by cryptographically sealed evidence while still being unacceptable to the business. Gate 16 introduces an independent human decision about **one exact plan**, not permission to run arbitrary infrastructure tooling.

The mandate only authorizes a **single-use plan handoff**. The resulting consumption receipt explicitly says `deployment_authorized: false` and `apply_permitted: false`. The original deployment IAM role stays quarantined, and the agent never receives the approval private key, the reviewer credentials, or a new Terraform command.

### 1.1 Learning objectives

Students can:

- Distinguish capability (IAM), acceptability (policy), provenance (evidence) and delegation (human authorization).
- Bind approval to exact binary plan, account, region, scope, catalog, policy, receipt, state version, host, release, request, trace, workflow and evidence head.
- Use real Ed25519 signatures, domain separation, pinned public keys, typed closed contracts and independent trust references.
- Enforce explicit approval, denial, expiration, revocation and single consumption without a second agent orchestration loop.
- Show why fresh independent read-only verification is needed even after approval.
- Demonstrate replay, substitution, drift, rollback and wrong-principal failures without executing an apply.
- Describe the remaining deployment trust boundary in an enterprise interview.

## 2. Architecture

```mermaid
flowchart TD
    A[HEPH: LangGraph AWAITING_APPROVAL] --> B[Gate 15 root export and independent evidence seal]
    B --> C[Gate 16 root-only metadata snapshot]
    C --> D[Human preview against pinned trust and evidence head]
    D --> E{Explicit human decision}
    E -->|DENY| F[Separate broker records denial]
    E -->|APPROVE| G[Signed mandate: one plan, short TTL]
    G --> H[Independent broker registers mandate]
    H --> I{Fresh root snapshot + independent AWS read-only check}
    H -->|Signed withdrawal| J[REVOKED]
    H -->|TTL elapsed| K[EXPIRED]
    I -->|Mismatch / stale / denied| L[BLOCKED]
    I -->|Exact match| M[Atomic single-use consumption]
    M --> N[Handoff receipt: deployment_authorized=false]
    N -. future gate only .-> O[Separate deployment controls]
```

| Control | Question it answers | Authority |
|---|---|---|
| AWS IAM boundary | Can this principal perform this cloud operation? | AWS IAM |
| AgentSH | Can this process execute/open the permitted command/path? | Process enforcement |
| Pipelock + nftables | Can this request traverse the allowed network boundary? | Network enforcement |
| Checkov + OPA | Is this specific candidate acceptable to the policy bundle? | Deterministic policy |
| Gate 15 | Are the exact observed evidence and history verifiable? | Independent evidence custodian |
| Gate 16 | Did a specifically trusted person delegate handoff of this exact plan? | Separate approval signer and broker |
| Gate 17 (future) | Can the exact authorized plan be independently executed under deployment controls? | Separate deployment executor |

LangGraph still owns durable planning workflow state. No mutation of its checkpoint, no approval node executing inside the agent, no polling agent, no additional CrewAI loop. Pydantic owns the off-host contracts. The trusted broker owns its own authorization journal, not the agent's SQLite database. The gate adds no IAM role, network service, endpoint, port or workload resources; the **management operator** does perform a reviewed digest-only release rotation in section 6.

## 3. The approval contract

### 3.1 Trust is established before the request

The private trust file includes the independently approved account/region/environment, exact workload VPC/subnets/SGs/AMI, reviewed catalog pin, expected release SHA-256, authenticated host association, approved policy bundle SHA-256, Gate 15 chain ID and Ed25519 key pin, a different approval key pin and named approver, a different journal ID, and an independent same-account reviewer role/profile. The trust digest is independently pinned, not supplied by the agent. The broker's protected operating system and local AWS configuration are part of the trusted computing base.

The trust file is not a permission grant. An authenticated operator approves the assignments and holds the independently communicated trust digest. The approval key holder is the signer identity; the string approver ID alone is not identity proof. The lab relies on human-controlled key custody, not MFA verification, an IdP, or remote attestation.

### 3.2 Exact binding

The root export rereads the actual saved binary and five canonical metadata files, compares their digests to the Gate 15 protected observations and checks settings, host, release, operator lock and credential cleanup. It never outputs the binary, raw logs, credentials, prompt, inventory or scanner reports. It outputs **private** metadata, including deployment identifiers.

The off-host validator requires the entire independently anchored Gate 15 chain to verify and the review to correspond to its exact latest signed record. It binds the following:

| Fields | What substitution is blocked |
|---|---|
| Account, region, environment, exact module parameters | Wrong cloud scope or target |
| Thread, plan, request, trace, creation time | Approval attached to another workflow |
| Saved binary SHA-256, rendered configuration manifest and selection digests | Re-rendered configuration or different binary |
| Planner/policy receipt and policy-bundle SHA-256 | Changed/bypassed policy decision |
| Reviewed catalog revision, catalog/module pins, pinned provider | Catalog/toolchain substitution |
| Empty state identity digest | Different state version or contents |
| Host, release, settings, review content | Different runtime or source |
| Signed evidence SHA-256, sequence, exact external head | Stale, changed or different evidence chain |
| Trust SHA-256, approver key pin, mandate ID, decision, purpose, issuance and expiry | Confused-deputy and signed decision reuse |

Five exact metadata bodies are parsed via the strict existing schemas; the original create-only plan boundary is retained. Canonical JSON uses ASCII-escaped UTF-8, sorted compact keys, with one terminating LF on files. Trust SHA-256 and most contract digests hash the canonical body without LF. Ledger/journal heads and signed mandate/snapshot file hashes include the LF. Do not manually reserialize signed records. Ed25519 signs distinct domain prefixes for mandate and revocation followed by the canonical payload bytes.

### 3.3 Lifecycles and time rules

| State | Meaning | Allowed next action |
|---|---|---|
| No registered decision | Preview or signed proposal is not operative authority | Register verified signed decision |
| ACTIVE | Registered APPROVE, within expiry | Consume once or revoke |
| DENIED | Registered DENY | None for this workflow/plan |
| REVOKED | Signed withdrawal recorded before consumption | None |
| EXPIRED | Active mandate past expiry | None for consumption; may record revocation |
| CONSUMED | Exact handoff recorded and returned | None; no replay or deployment |

- Plan maximum age: 900 seconds from creation; a shorter prior gate constraint may block earlier.
- Initial/root refresh snapshot maximum age: 120 seconds.
- Mandate TTL: maximum 300 seconds, automatically clipped to the plan lifetime; no renewal.
- Independent cloud check maximum duration: 120 seconds, also within snapshot and mandate limits.
- The fresh consumption snapshot must be strictly newer than the initial snapshot and no earlier than issuance. Stable review content must be unchanged. The broker rechecks freshness and expiry before committing. A bounded 5-second commit verification window can also reject a slow journal.
- Any stale or future clock, abort, invalid signature, wrong head or inconsistent evidence stops the process. Synchronize clocks through approved mechanisms; never extend clocks, TTL or use fixture time injection in live sessions. If time expires, generate a new distinct planning workflow and collect new evidence. No replacing a decision for the same thread, request, trace, plan ID or binary digest.

The journal appends one canonical record per event under the local exclusive Gate 15 locking and file ownership checks. Sequence and previous-record digests plus the externally retained latest head provide rollback detection. The broker reconstructs state by verifying each signed registration/revocation, order, and consumption binding. It commits consumption before printing the receipt. The journal is not a distributed consensus service, not WORM, and consume events are trusted broker records rather than separately human-signed events. A crash between commit and response may leave a consumed mandate without a delivered receipt: fail closed, preserve records and reconcile, never reconsume. A stale external head or a fork defeats rollback detection if accepted by administrators. Operate one trusted broker and maintain the independent head.

## 4. Independent live review

Consume performs **read-only** AWS checks on the management workstation, not from HEPHAESTUS. The previous gates' planner and inventory roles are not repurposed as approval principals. A pre-approved independent human management reviewer role must already have narrowly scoped permissions for the following; no new grants are included.

| AWS checks | Required observation |
|---|---|
| STS GetCallerIdentity | Exact configured account and assumed-role identity |
| S3 GetBucketVersioning, read/list of the fixed managed-state key/lock | Versioning enabled, expected owner, no lock, exact empty-state version+ETag+content identity |
| Gate 06 EC2 describe operations | Complete fresh normalized inventory, selected subnet/VPC/SG/AMI eligible, no EC2 instances or EBS workloads in the managed VPC |
| Specific SG read | Exact scope, both ingress and egress rule lists empty |
| Re-read state and locks around inventory | Same exact state identity, no lock at each check |

No application, state writes/deletes/locks, deployment-role use or Terraform invocation occurs in the authority CLI. AWS endpoints are explicit regional TLS URLs and ambient credentials/endpoint overrides are rejected. A trusted named profile can use its approved human credential flow; actual credential-provider configuration must be reviewed. Read-only checks are point-in-time and do not hold a Terraform lock across handoff; there is a TOCTOU window. They do not establish full account-wide inventory equality. Continue to perform the earlier independent Gate 03/04 and workload baseline checks. Gate 17 would need another validation and an atomic/locked execution boundary.

## 5. Install source and run the offline laboratory

The ZIP is an **incremental overlay**, not a full checkout and not the release tarball. Start with a clean reviewed Gate 15 source tree and all previous patches. Extract at the repo root.

```text
schemas/approval.py
security/gate16/review_export.py
scripts/operations/
  gate16_authority.py
  gate16_live.py
  gate16_mandate.py
  build_gate16_release.py
  rotate_gate16_release.py
scripts/validation/gate16_check.py
tests/unit/test_gate16.py
patches/gate16-mandate.patch
gates/gate16.md
gates/gate16-testing.md
```

The only existing file changed by patch is the Gate 06 release builder's gate selector. No IAM definition, agent workflow, trusted command allowlist, egress firewall, module source or previous policy is expanded. The root exporter is the only new runtime source; all approval contracts, signing and broker code stay off-host.

```bash
git status --short
git apply --check patches/gate16-mandate.patch
git apply patches/gate16-mandate.patch

uv venv --python 3.12 .venv-gate16
uv pip install --python .venv-gate16/bin/python --require-hashes --only-binary :all: \
  -r runtime/requirements.lock \
  -r runtime/gate05-requirements.lock \
  -r runtime/gate10-requirements.lock
source .venv-gate16/bin/activate
/usr/bin/openssl version

python scripts/validation/gate16_check.py
python -m unittest discover -s tests/unit -v
python -m unittest discover -s tests/security -v

# Previous native regressions with the approved locally downloaded binaries.
python scripts/validation/gate11_check.py --agentsh-dir .heph/gate11/native
python scripts/validation/gate12_check.py --pipelock .heph/gate12/native/pipelock
python scripts/validation/gate14_check.py \
  --opa .heph/gate14/download/opa_linux_amd64_static \
  --checkov-vendor .heph/gate14/checkov-vendor
```

Expected `GATE16_OFFLINE_AUTHORITY_PASS`, real Ed25519, real journal, 60 Gate 16 tests, fixture cloud and Terraform, live approval false and deployment false. Native binary paths depend on the previous gate downloads. The target host is Ubuntu 24.04; offline tests use Linux Python 3.12 and OpenSSL 3. The source ZIP does not contain native tool downloads, release archive, credentials or live artifacts. No new Python dependency locks required. Review and commit source only; keep `.heph/`, `.venv-gate16/`, state, plans and private custody files out of Git. Use the separate protected workstations/directories described below.

## 6. Human-operated release rotation

Gate 16 uses the same digest-bound release rotation as Gate 14. The instructions below concern the **human management-plane installation**, not an automated workload apply. The old Gate 15 runtime EC2 instance and its encrypted root volume will be destroyed and recreated. Complete, or explicitly record the blocked status of, Gate 15 live acceptance first. Do not promote a runtime with the Gate 11–13 required protections missing. This destroys previous local plans/logs; preserve approved sanitized evidence and any separately authorized restricted forensic originals before destroying a host. A digest alone cannot reconstruct a deleted original. Do not use this procedure for a stateful production instance. Do not clear or reseed the managed workload Terraform state; verify that it remains the Gate 09 initial empty state. Stop if it is not empty or a lock exists.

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
python scripts/operations/rotate_gate16_release.py prepare-target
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
cat .heph/gate16/target.json
git check-ignore .heph/gate16/target.json
~~~

If git check-ignore fails, add .heph/ and .venv-gate16/ to local Git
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
python scripts/operations/build_gate16_release.py \
  --target-file .heph/gate16/target.json \
  --catalog-revision "$CATALOG_REVISION" \
  --provider-zip .heph/gate09/provider/terraform-provider-aws_6.66.0_linux_amd64.zip \
  --agentsh-archive .heph/gate11/download/agentsh_0.20.6_linux_amd64.tar.gz \
  --pipelock-archive .heph/gate12/download/pipelock_3.9.0_linux_amd64.tar.gz \
  --opa .heph/gate14/download/opa_linux_amd64_static

export RELEASE_SHA256=REPLACE_WITH_ACTUAL_BUILD_SHA256
export RELEASE_FILE="$PWD/.heph/gate16/$RELEASE_SHA256.tar.gz"
git check-ignore "$RELEASE_FILE"
~~~

The trusted build verifies and includes the two selected AgentSH executables, the Pipelock executable, the OPA executable, the separate hash-locked Checkov vendor, and upstream licenses. It uses the three original hash-locked dependency files and the separate Gate 14 Checkov lock with Linux x86-64 Python 3.12 wheels, plus the original pinned
Terraform 1.14.8 binary and checksum. It packages explicit source files,
not the entire repository or operator environment. It explicitly excludes the evidence and approval signers, private keys, broker, approval contracts and independent AWS review code. Only the new root review exporter is added. The expanded 1 GiB and compressed 400 MiB limits are unchanged from Gate 14. The target, reviewed catalog, validation code, packed provider ZIP and mirror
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
python scripts/operations/rotate_gate16_release.py pause
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate16-pause.tfplan
terraform -chdir="$RT" show gate16-pause.tfplan
~~~

Expected: 0 add, 0 change, **1 destroy** (module.runtime.aws_instance.runtime[0]).
Root disk deletion follows the existing instance lifecycle. No endpoint,
security group, S3 bucket, policy or other resource deletion. If any other
resource change appears, stop and reconcile. Do not use targeted destroy or
forceful state manipulation to make the count fit. Reconfirm account,
default workspace and the exact reviewed saved plan before applying.

~~~bash
python scripts/validation/gate01_check.py
terraform -chdir="$RT" apply -input=false gate16-pause.tfplan
~~~

Wait until the old instance terminates and its ENI is gone. The endpoints
remain active and billable. The rotate command independently verifies the
paused baseline; if eventual consistency causes a failure, wait and
recheck. Do not broaden permissions to get past the check.

### 6.5 Rotate the two local configurations

~~~bash
python scripts/operations/rotate_gate16_release.py rotate --release-file "$RELEASE_FILE"
python scripts/validation/gate04_check.py --config-check
~~~

This command performs read-only AWS verification and local configuration
writes only; it does not apply infrastructure. It rechecks the current
sealed IAM, old release and paused network, recomputes the expected
target from the verified workload baseline, reads the target and verifies the catalog pin/content and provider ZIP inside
the new archive, verifies pinned AgentSH, Pipelock and OPA executables, the prior Gate 13 and Gate 14 archive members, exact reviewed policy files and Checkov package markers, plus exact Gate 15 capture/control-path source, exact Gate 16 root export source and the new object checksum and recompiles the
identity with only the release digest changed. Local backups under
.heph/gate16/ are created exclusively. The two local rewrites are not a
transaction. If any step fails, stop and inspect backups and actual
cloud state. Do not rerun blindly, reset state or apply with mismatched
digests. Restore reviewed matching config only after checking the actual
IAM and endpoint state; never restore an old policy during a live rotation.

### 6.6 Review and apply exact policy changes

Identity first; only the runtime permission boundary and inline grants
should change, with discovery/planner/verifier/deployment unchanged.

~~~bash
terraform -chdir="$ID" plan -input=false -lock-timeout=30s -out=gate16-identity.tfplan
terraform -chdir="$ID" show gate16-identity.tfplan
~~~

Expected 0 add, 2 change, 0 destroy: aws_iam_policy.boundary["runtime"]
and aws_iam_role_policy.grants["runtime"]. Only the exact release
object ARN in the allow and/or matching deny outside the approved object
should change. Review model and role permissions and quarantine.
Only after these checks:

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate03_check.py --config-check
terraform -chdir="$ID" apply -input=false gate16-identity.tfplan
python scripts/validation/gate03_check.py
~~~

Now rotate the S3 gateway endpoint policy while launch=false:

~~~bash
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate16-endpoint.tfplan
terraform -chdir="$RT" show gate16-endpoint.tfplan
~~~

Expected 0 add, 1 change, 0 destroy:
module.runtime.aws_vpc_endpoint.s3, exact release object only.
Planner state/lock rules, route tables and endpoint attachments unchanged.
No runtime instance, no network opening.

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" apply -input=false gate16-endpoint.tfplan
~~~

IAM and endpoint policy propagation can take time. Stop on any unexpected
change or policy mismatch. Always review saved plans before applying;
this lab does not authorize arbitrary Terraform operations.

### 6.7 Relaunch the private runtime

~~~bash
python scripts/validation/gate04_check.py --enable-launch
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate16-launch.tfplan
terraform -chdir="$RT" show gate16-launch.tfplan
~~~

Expected one EC2 add only (same private placement, same profile, approved
AMI, IMDSv2, encrypted root, no public IP, digest-bound verified release).
Review and apply only the exact plan.

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" apply -input=false gate16-launch.tfplan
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

## 7. Prepare the off-host authority laboratory

Do this before starting the fresh planning workflow; time is deliberately short. Use approved isolated Linux workstations (or separate trusted OS accounts for the student lab) with reviewed Gate 16 source, Python 3.12 and the dependencies from section 5. Use the management plane only. The approver, custodian and broker have different responsibilities. Production would additionally require separate principals, appropriately controlled hardware-backed keys, authenticated review channels and a protected independently maintained anchor service. The local demonstration is not a production separation-of-duties identity system.

### 7.1 Custodian and approver

Retain the independent Gate 15 custody key, chain ID and latest evidence head according to Gate 15 section 8. If no chain exists, initialize it using the Gate 15 genesis procedure. Never reset a populated chain to genesis.

On the approver workstation, establish a separate key (not the custody key). These paths are examples on approved encrypted storage outside the repo; the private key stays here, not with the evidence custodian, broker or EC2 runtime.

```bash
umask 077
APPROVER_HOME="$HOME/heph-approval"
mkdir -m 0700 "$APPROVER_HOME"  # new, must not already exist
APPROVAL_PRIVATE="$APPROVER_HOME/approval-private.pem"
APPROVAL_PUBLIC="$APPROVER_HOME/approval-public.pem"
(
  set -o noclobber
  /usr/bin/openssl genpkey -algorithm ED25519 > "$APPROVAL_PRIVATE"
  /usr/bin/openssl pkey -in "$APPROVAL_PRIVATE" -pubout > "$APPROVAL_PUBLIC"
)
chmod 0600 "$APPROVAL_PRIVATE"
python scripts/operations/gate15_ledger.py key-pin --public-key "$APPROVAL_PUBLIC"
```

Transfer the authenticated **public key only**, with the independently confirmed fingerprint. Record the approved approver identifier (e.g. `change-manager`). On the broker workstation create a new private journal directory, owned by the broker OS user, and initialize an independently known empty head:

```bash
umask 077
BROKER_HOME="$HOME/heph-approval-broker"
mkdir -m 0700 "$BROKER_HOME"
JOURNAL="$BROKER_HOME/journal"
mkdir -m 0700 "$JOURNAL"
JOURNAL_ID=$(/usr/bin/openssl rand -hex 16)
JHEAD=$(printf '%064d' 0)
```

Record journal ID, sequence 0 and genesis head outside that directory/volume under independent auditor control. Do not initialize if a prior journal for this trust configuration exists. Keep the custodian ledger directory separate.

### 7.2 Verify new runtime and establish trust pins

Via the approved management workstation's independent Gate 01/03/04 checks, verify the newly launched private runtime, expected account, identity policies, exact release object and network baseline. In the same authenticated SSM session tied to the actual approved instance ID:

```bash
sudo cloud-init status --wait
sudo test -f /etc/heph/bootstrap-complete
sudo systemctl is-active heph-gate13-firewall.service
sudo systemctl is-active heph-pipelock.service
sudo /usr/bin/python3 -I -B /opt/heph/runtime/security/gate13/firewall.py verify
sudo /usr/local/bin/heph gate11-check
sudo /usr/local/bin/heph gate12-check
sudo /usr/local/bin/heph gate13-check
sudo test ! -e /run/heph-gate13/runtime-credentials.json
sudo stat -c '%a %U %G %n' /opt/heph/runtime/security/gate16/review_export.py
sudo test ! -e /opt/heph/runtime/scripts/operations/gate16_mandate.py
sudo test ! -e /opt/heph/runtime/scripts/operations/gate16_live.py
sudo test ! -e /opt/heph/runtime/scripts/operations/gate16_authority.py
sudo test ! -e /opt/heph/runtime/scripts/operations/gate15_ledger.py
sudo test ! -e /opt/heph/runtime/schemas/approval.py
sudo /usr/bin/python3 -I -B -c 'import hashlib; from pathlib import Path; print(hashlib.sha256(Path("/etc/machine-id").read_bytes().strip()).hexdigest())'
```

The machine-id SHA is a local host association tied to the authenticated SSM instance, not an attestation token. Record it independently as HOST_PIN. Record the actual trusted release digest (RELEASE_SHA256) and the independently verified policy-bundle pin. The bundle pin can be calculated from the reviewed release's four exact policy files and verified OPA binary (same calculation as Gate 14). On the management workstation, from the reviewed checkout:

```bash
# Use the independent approved OPA download, not a candidate-provided binary.
export OPA_FILE=.heph/gate14/download/opa_linux_amd64_static
POLICY_PIN=$(python - <<'PY'
import hashlib,json,os
from pathlib import Path
from core.policy_gate import FILES,OPA_SHA,OPA_MAX,read_pin
if read_pin(Path(os.environ["OPA_FILE"]),OPA_MAX)!=OPA_SHA:
    raise SystemExit("OPA pin mismatch")
entries={name:read_pin(Path(name),1024*1024) for name in FILES}
entries["bin/opa"]=OPA_SHA
print(hashlib.sha256(json.dumps(entries,sort_keys=True,separators=(",",":")).encode()).hexdigest())
PY
)
```

Set review-role and profile to an existing **approved** human management role with only the narrow read permissions needed for section 4. Do not use default, agent discovery/planner/verifier/deployment identities, service roles, or runtime credentials. Gate 03's inventory-only verifier is not sufficient for the S3 state checks. Do not loosen the lab's IAM restrictions to get past an access failure. If no suitable independent role exists, stop at offline acceptance and arrange reviewed access separately.

Create the trust file locally using the reviewed target and catalog. Set all values from trusted records, never from the incoming root snapshot or proposed signed mandate. Export these variables with their actual values; names below show what is required (not example secrets):

```bash
export TRUST_FILE="$BROKER_HOME/trust.json"
export TARGET_FILE="$PWD/.heph/gate16/target.json"
export CATALOG_REVISION RELEASE_SHA256 HOST_PIN POLICY_PIN
export EVIDENCE_CHAIN_ID EVIDENCE_KEY_PIN APPROVAL_KEY_PIN JOURNAL_ID
export APPROVER_ID REVIEWER_ROLE_ARN REVIEWER_PROFILE
# EVIDENCE_CHAIN_ID / EVIDENCE_KEY_PIN from Gate 15 independent records.
# APPROVAL_KEY_PIN is the independent approver public-key fingerprint.
# REVIEWER_ROLE_ARN must be arn:aws:iam::<approved-account>:role/<approved-role>.
python - <<'PY'
import os
from pathlib import Path
from core.contract_io import parse_contract,canonical_bytes
from core.request_boundary import ApprovedTarget
from scripts.operations.catalog_revision import reviewed_catalog
from schemas.approval import ApprovalTrust
e=os.environ
t=ApprovalTrust(
    schema_version="HEPH-GATE16-TRUST-1",
    target=parse_contract(ApprovedTarget,Path(e["TARGET_FILE"]).read_bytes()),
    catalog_pin=reviewed_catalog(Path.cwd(),e["CATALOG_REVISION"]).pin,
    release_sha256=e["RELEASE_SHA256"],host_sha256=e["HOST_PIN"],
    policy_bundle_sha256=e["POLICY_PIN"],
    evidence_chain_id=e["EVIDENCE_CHAIN_ID"],evidence_key_sha256=e["EVIDENCE_KEY_PIN"],
    approval_key_sha256=e["APPROVAL_KEY_PIN"],journal_id=e["JOURNAL_ID"],
    approver_id=e["APPROVER_ID"],reviewer_role_arn=e["REVIEWER_ROLE_ARN"],
    reviewer_profile=e["REVIEWER_PROFILE"])
fd=os.open(e["TRUST_FILE"],os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
with os.fdopen(fd,"wb") as f:
    f.write(canonical_bytes(t)+b"\n")
PY
TRUST_PIN=$(python scripts/operations/gate16_mandate.py trust-pin --trust "$TRUST_FILE")
```

Privately review the actual file and independently retain TRUST_PIN, the approved catalog/policy/release/host bindings, both verified public-key pins, chain IDs, role/profile and decision owner. Deliver read copies of trust, pins and public keys through authenticated channels to both signer and broker. On each receiving workstation, place private metadata and ledger files with permissions 0600 and directories 0700, owned by its user. Do not accept an arbitrary key or automatically replace any anchor. A new runtime release/host, policy, key, role, catalog or trust change requires a new reviewed authority trust configuration and journal; retain old records and never reuse a plan from the old release.

## 8. Fresh workflow and evidence seal

Run the actual Gate 14 live checker on the Gate 16 private runtime via the verified SSM session only after the off-host preparation is complete. This invokes two real model calls and one real Terraform plan (billable); no workload apply.

```bash
sudo /usr/bin/python3 -I -B /opt/heph/runtime/scripts/validation/gate14_runtime_check.py
sudo test ! -e /run/heph-gate13/runtime-credentials.json
sudo find /var/log/heph/gate11 -maxdepth 2 -type f -name gate15-run.json -print
```

Expect GATE14_LIVE_POLICY_PASS with two new root capture markers, same thread and plan, PLAN_VALIDATED and AWAITING_APPROVAL, and a fresh review. Identify exact run IDs and privately inspect the protected markers. The two runs are separate; repeated terminal resume is not a fresh review. If blocked, stop. The runtime remains in AWAITING_APPROVAL. No graph state transitions after the off-host approval.

```bash
START_RUN=run-REPLACE_WITH_ACTUAL_32_LOWERCASE_HEX
REVIEW_RUN=run-REPLACE_WITH_ACTUAL_32_LOWERCASE_HEX
sudo /usr/bin/python3 -I -B /opt/heph/runtime/security/gate15/export.py \
  --start-run "$START_RUN" --review-run "$REVIEW_RUN"
```

Privately transfer that exact one-line canonical JSON with its LF from the independently authenticated SSM session to the custodian; not from agent stdout or a fixture. Complete Gate 15 independent baseline checks (Gate 03 and Gate 04, version/ETag/lock and no workload change). If any prerequisite is blocked, no acceptance. On the custodian workstation use the existing private custody directory and actual independently retained chain ID, custody key pin, latest head, release and authenticated host pin:

```bash
python scripts/operations/gate15_ledger.py append \
  --ledger "$CUSTODY/ledger" \
  --public-key "$CUSTODY/evidence-public.pem" \
  --private-key "$CUSTODY/evidence-private.pem" \
  --key-sha256 "$EVIDENCE_KEY_PIN" --chain-id "$EVIDENCE_CHAIN_ID" \
  --expected-head "$EHEAD" --evidence "$CUSTODY/candidate.json" \
  --release-sha256 "$RELEASE_SHA256" --host-sha256 "$HOST_PIN"
```

Retain the actual returned sequence and head independently. Transfer verified read copies of the full chain and public key to the approver and broker. Set EHEAD on both from the independently retained latest head (not a calculated digest of the incoming ledger). The latest evidence record must be exactly the plan under review. Use the same evidence head throughout this approval. Successful evidence verification still means approval=false.

From the same SSM session, ask root to export the initial signing snapshot for the exact two run IDs:

```bash
sudo /usr/bin/python3 -I -B /opt/heph/runtime/security/gate16/review_export.py \
  --start-run "$START_RUN" --review-run "$REVIEW_RUN"
```

Transfer the exact canonical LF-terminated snapshot to the signer and broker as private 0600 files (REVIEW). No raw plan, logs, secrets or credentials. Never paste this into Git, chat, or a public Jira issue. The snapshot confirms the binary and typed metadata at export time; it is not a signed remote attestation. Use trusted transfer and reject untrusted candidate copies.

## 9. Decision, registration and handoff

Use the following arrays in Bash on each designated workstation, adjusting **local approved paths** to the received read copies. TRUST_FILE, TRUST_PIN, EHEAD and JHEAD are from separate approved records. EVIDENCE_PUBLIC and APPROVAL_PUBLIC are independently authenticated keys. EVIDENCE_LEDGER is a local private copy of the current Gate 15 chain directory, REVIEW is the received initial snapshot. On the broker also set JOURNAL and JHEAD.

```bash
umask 077
TRUST_ARGS=(--trust "$TRUST_FILE" --trust-sha256 "$TRUST_PIN"
  --evidence-public-key "$EVIDENCE_PUBLIC" --approval-public-key "$APPROVAL_PUBLIC")
EVIDENCE_ARGS=(--evidence-ledger "$EVIDENCE_LEDGER" --evidence-head "$EHEAD" --review "$REVIEW")
# broker only:
JOURNAL_ARGS=(--journal "$JOURNAL" --journal-head "$JHEAD")
```

### 9.1 Approver preview and explicit sign

```bash
python scripts/operations/gate16_mandate.py preview "${TRUST_ARGS[@]}" "${EVIDENCE_ARGS[@]}"
```

Expected REVIEW_VERIFIED_NO_APPROVAL, exact identifiers, target, create-only resource count, policy and receipt hashes, all binding digests and both authorization flags false. Compare the private review with the approved change request, exact module selection, business purpose and independent baseline. This metadata preview is not a full human examination of raw Terraform plan JSON; if your change policy requires a deeper examination, use an approved protected review mechanism or refuse the mandate.

For a positive decision only, manually set PLAN_SHA to the exact reviewed binary SHA-256. Require a human explicitly to type the confirmation; never script that decision from the model or auto-fill it based on the policy result.

```bash
read -r -p "Exact reviewed plan SHA-256: " PLAN_SHA
read -r -p "Type APPROVE followed by a space and the exact plan SHA-256: " CONFIRM
MANDATE="$APPROVER_HOME/mandate-$PLAN_SHA.json"
python scripts/operations/gate16_mandate.py sign "${TRUST_ARGS[@]}" "${EVIDENCE_ARGS[@]}" \
  --decision APPROVE --ttl 300 --private-key "$APPROVAL_PRIVATE" \
  --confirm "$CONFIRM" --output "$MANDATE"
```

Expected MANDATE_SIGNED_NOT_REGISTERED, random mandate ID, signed expiry and digest, no deployment. Output file is exclusive; never overwrite. To demonstrate denial use a **separate fresh workflow** and a new evidence capture; choose `--decision DENY` and explicitly type `DENY <exact-plan-sha256>`. Do not sign approvals and denials for the same request.

### 9.2 Broker registration

Transfer only signed mandate file to broker's private inbox (MANDATE); not the signing key. Keep the initial, still-fresh review snapshot exact. Verify and register:

```bash
python scripts/operations/gate16_mandate.py register \
  "${TRUST_ARGS[@]}" "${EVIDENCE_ARGS[@]}" "${JOURNAL_ARGS[@]}" --mandate "$MANDATE"
```

Expected MANDATE_REGISTERED (or MANDATE_DENIED) and actual sequence, new head SHA and mandate ID. Record those values in the independent anchor record. Only after the new head is acknowledged may the same protected broker use it as JHEAD; rebuild JOURNAL_ARGS. Never substitute the hash of the presented last file for the acknowledged head. Uncertain append outcome? Stop, freeze journal and reconcile.

```bash
JHEAD=REPLACE_WITH_INDEPENDENTLY_ACKNOWLEDGED_NEW_HEAD
JOURNAL_ARGS=(--journal "$JOURNAL" --journal-head "$JHEAD")
python scripts/operations/gate16_mandate.py status "${TRUST_ARGS[@]}" "${JOURNAL_ARGS[@]}"
```

Expect ACTIVE for unexpired approve, DENIED for denial, or EXPIRED if the clock ran out. ACTIVE is not a claim that AWS has not drifted.

### 9.3 Consume the mandate once

Only ACTIVE, never denied/revoked/expired. On the approved root SSM session, export a **new snapshot of the same pair** after issuance (no new workflow run):

```bash
sudo /usr/bin/python3 -I -B /opt/heph/runtime/security/gate16/review_export.py \
  --start-run "$START_RUN" --review-run "$REVIEW_RUN"
```

Transfer the exact fresh snapshot privately to broker as FRESH_REVIEW. It must be strictly newer than the original and at/after signing. The broker's independent profile must be authenticated already. Configure the approved named human reviewer profile (not from runtime), and exit any environment with credential or endpoint overrides:

```bash
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN AWS_SECURITY_TOKEN
unset AWS_WEB_IDENTITY_TOKEN_FILE AWS_ROLE_ARN AWS_CONTAINER_CREDENTIALS_RELATIVE_URI
unset AWS_CONTAINER_CREDENTIALS_FULL_URI AWS_CONTAINER_AUTHORIZATION_TOKEN
unset AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE AWS_CONFIG_FILE AWS_SHARED_CREDENTIALS_FILE
unset AWS_CA_BUNDLE AWS_DEFAULT_PROFILE AWS_REGION AWS_DEFAULT_REGION
# Ensure no AWS_ENDPOINT_URL or AWS_ENDPOINT_URL_* variables are set.
export AWS_PROFILE="$REVIEWER_PROFILE"
export AWS_EC2_METADATA_DISABLED=true
# Authenticate through approved human credential flow before fresh snapshot.
EVIDENCE_ARGS=(--evidence-ledger "$EVIDENCE_LEDGER" --evidence-head "$EHEAD" --review "$FRESH_REVIEW")
MANDATE_ID=mandate-REPLACE_WITH_ACTUAL_32_LOWERCASE_HEX
python scripts/operations/gate16_mandate.py consume \
  "${TRUST_ARGS[@]}" "${EVIDENCE_ARGS[@]}" "${JOURNAL_ARGS[@]}" --mandate-id "$MANDATE_ID"
```

The read-only check verifies STS, S3 exact state identity and lock absence, fresh inventory and selected SG. All unchanged and still fresh? A single CONSUMED event is durably recorded before the handoff receipt is emitted. Verify and retain the new head independently and keep the private receipt alongside the authorized change-control record. Expected output fields (not a live result):

```json
{
  "status": "HANDOFF_CONSUMED_NO_DEPLOYMENT",
  "handoff": {
    "approval_granted": true,
    "handoff_consumed": true,
    "deployment_authorized": false,
    "apply_permitted": false
  },
  "deployment_authorized": false
}
```

(The actual JSON also includes sequence, head, exact binding, timestamps, signed mandate digest and live-check fingerprints.) It is **not** a bearer token; it cannot invoke cloud mutation. The separate executor is not implemented. Repeating consume with the acknowledged latest head must block; supplying the old head also blocks. The second attempt should not perform AWS reads. Never run Terraform apply as part of this gate.

### 9.4 Withdraw a pending approval

For a separate approved but **unconsumed** fresh decision, the signer can explicitly withdraw. No new root evidence is needed for withdrawal. Set MANDATE to the signed registered file and MANDATE_ID to its ID:

```bash
# Approver only
read -r -p "Type REVOKE followed by a space and the mandate ID: " CONFIRM
REVOCATION="$APPROVER_HOME/revoke-$MANDATE_ID.json"
python scripts/operations/gate16_mandate.py sign-revoke "${TRUST_ARGS[@]}" \
  --mandate "$MANDATE" --reason WITHDRAWN --private-key "$APPROVAL_PRIVATE" \
  --confirm "$CONFIRM" --output "$REVOCATION"
# On broker: receive signed private REVOCATION file; use current acknowledged head.
python scripts/operations/gate16_mandate.py revoke "${TRUST_ARGS[@]}" \
  "${JOURNAL_ARGS[@]}" --revocation "$REVOCATION"
```

Expected REVOCATION_SIGNED_NOT_REGISTERED then MANDATE_REVOKED. Record the new independently acknowledged head and verify status and failed consumption. A signed withdrawal without registration has not changed the journal. Approved reasons: WITHDRAWN, DRIFT, INCIDENT. A consumed mandate cannot be revoked in this journal; if the intended change is cancelled after handoff, stop the downstream process through an independent change-freeze/withdrawal control. Gate 17 must handle that control; handoff is not execution authority.

## 10. Student adversarial exercises

Use the automated offline fixtures, or freshly isolated synthetic fixture directories. **Do not** corrupt real evidence, forge production decisions, change cloud configuration, create workloads or weaken live protection to test detection.

| Challenge | Required result |
|---|---|
| Good policy result, unsigned approval | No operative authority |
| Recomputed evidence head after altering signed record | Signature verification blocks |
| Change actual binary, metadata, policy pin, release or catalog | Root snapshot or binding blocks |
| Swap scope, state version, request/thread/trace | Binding blocks |
| Use evidence key for approval | Separate pinned keys reject |
| Approve another digest, omitted confirmation, forged signed payload | Reject |
| Submit approval twice or approve previously denied workflow | Journal rejects |
| Supply old journal head, truncate/reorder history or insert unexpected pending file | Fail closed |
| Consume a denied, revoked, expired or already consumed mandate | Reject prior to cloud review |
| Fresh snapshot same timestamp or altered stable metadata | Reject |
| Mock wrong AWS principal/account/endpoint, state drift, live lock, incomplete inventory, nonempty workload, modified security group | Independent review rejects |
| Simulate expiry during read-only check | Reject before commit |
| Healthy native-fixture path | CONSUMED once, deployment=false, apply=false |

For interview preparation, have students explain why a signed JSON file is insufficient, why Terraform plan digest must bind policy/evidence, why an external head must be obtained independently, why state identity needs a version ID (not just contents), and why the deploy role remains disabled.

## 11. Definition of Done

### Offline / source acceptance

- [ ] Overlay applied cleanly on Gate 15; all unit and security regressions pass.
- [ ] Native AgentSH compiler, Pipelock fixtures, OPA and Checkov challenges pass using pinned tools.
- [ ] 60 Gate 16 tests pass; actual Ed25519, strict serialization, journal, replay and mocked cloud checks tested.
- [ ] Content-addressed release built and inspected; root exporter exact, off-host code absent.

### Live environment acceptance (student must gather real evidence)

- [ ] Previous Gates 01–15 live prerequisites pass; human-only reviewed release rotation completed.
- [ ] Exact new host, pinned release, catalog and policy independently checked; private network/roles still confined.
- [ ] Real fresh Gate 14 workflow succeeds at AWAITING_APPROVAL with two protected Gate 15 observations.
- [ ] Actual Gate 15 evidence chain verifies against independent head; fresh Gate 16 snapshot bound.
- [ ] Distinct human key signs explicit decision; separate broker verifies and registers.
- [ ] Fresh root review and independent AWS read-only checks succeed, journal consumes exact mandate once.
- [ ] Denial, withdrawal and expiry demonstrated separately on distinct fresh workflows or offline fixtures.
- [ ] Actual before/after AWS inventory and S3 managed-state version/ETag unchanged, deployment role quarantined.
- [ ] Handoff receipt and verified journal head independently retained; no workload apply/permission expansion.
- [ ] Raw logs, binary plan, keys and private IDs absent from Git, student submissions and public tickets.

Report **BLOCKED** rather than PASS if live prerequisites, credentials, evidence, fresh clock or independent anchors are unavailable. Attach the accepted head and redacted receipt summary to the private assessment record; do not submit the private key, raw plan, full state, private snapshot or unredacted logs.

## 12. Limits and next boundary

Gate 16 proves the mechanics of deliberate bounded human delegation in an isolated lab; it is not an enterprise approval platform, MFA/IdP system, trusted-timestamp authority, attestation, globally consistent journal, or immutable evidence vault. Genuine source/host provenance, human custody, management-plane role policy, broker OS integrity, clocks and correct independently maintained heads are assumptions. Independent reads can become stale immediately after completion. A compromised trusted broker or approver breaks that trust model. Automatic remediation, rollback, production deployment, multi-person approvals and remote key management are explicitly outside scope.

Gate 17 (the separate deployment boundary originally anticipated by Gate 03) must implement a separate executor and fresh validation of the exact saved plan, trusted current authority/withdrawal status, scope, state, lock, policy, expiry and deployment identity with no arbitrary replanning. It must solve the race between validation and actual execution; a successful Gate 16 receipt must never by itself release the deployment role or run Terraform.

**The Forge has received a mandate, not the keys to the kingdom.**
