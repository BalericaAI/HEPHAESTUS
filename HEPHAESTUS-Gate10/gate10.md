# Gate 10 — HEPHAESTUS Executive Function: Durable LangGraph Lifecycle

**Project:** HEPHAESTUS (HEPH) · **Epic I:** Autonomous Infrastructure Management  
**Execution:** Real LangGraph StateGraph, SQLite checkpoints, guarded resumption and a terminal approval boundary.  
**Prerequisites:** Gates 01–09 accepted, including the real Gate 09 live plan in the approved private AWS sandbox.

> Gate 06 gave HEPHAESTUS eyes. Gate 07 gave it reasoning. Gate 08 gave it engineering knowledge. Gate 09 gave it the ability to simulate change. Gate 10 gives it executive function: the ability to remember where it is, choose the next permitted action, resume after interruption, and know when to stop.

## 1. Mission

Replace the single ephemeral Gate 09 planning sequence with a durable lifecycle. Each specialist produces a typed output; the executive coordinates the dependencies, checks the state transition, persists progress, and enforces the boundary between reasoning and authorization.

The new workflow is **not** an autonomous deployment agent. It ends at `AWAITING_APPROVAL`. No tool, model, user argument, checkpoint field or graph edge can approve or apply a plan. The planner role remains scoped; the deployment role remains quarantined.

This is the distinction students should be able to explain in an interview:

| Component | Responsibility |
|---|---|
| Intent Agent (Bedrock) | Interpret the admitted human request; cannot change its parameters |
| Discovery Agent | Read bounded, approved AWS inventory via scoped temporary identity |
| Architecture Agent (Bedrock) | Choose an eligible design from normalized candidate references |
| Terraform Agent | Deterministic module selection and configuration generation |
| Validation Agent | Native Terraform plan and deterministic create-only verification |
| LangGraph | Lifecycle, checkpointing, conditional routing, resumption and stopping |
| Pydantic | Strict typed data contracts between nodes |
| SQLite | Local operational checkpoint persistence and attempt journal |
| CrewAI (later, where applicable) | Specialist delegation, not a competing lifecycle loop |
| Independent verifier / approval (later) | Policy evidence and authority; never derived from the graph's status |

LangGraph is not the authoritative AWS state database, authorization service, immutable audit store, or a security sandbox.

## 2. Architecture

~~~mermaid
flowchart TD
    S[Controlled request admission] --> I[Intent · Bedrock]
    I --> D[Discovery · scoped EC2 reads]
    D --> A[Architecture · Bedrock]
    A --> M[Select · pinned catalog]
    M --> C[Generate · bind exact backend]
    C --> P[Plan · Gate 09 validator]
    P --> Q[PLAN_VALIDATED · durable checkpoint]
    Q -->|Explicit resume with thread ID only| R[Review exact existing artifact]
    R --> W[AWAITING_APPROVAL · END]
    I -. failure .-> X[Stopped]
    D -. incomplete .-> X
    A -. unsafe .-> X
    M -. mismatch .-> X
    C -. mismatch .-> X
    P -. rejected .-> X
    R -. stale or changed .-> X
    J[(SQLite attempt journal)]
    K[(SQLite LangGraph checkpoints)]
    J -. reserve before each node .-> I
    J -. reserve before each node .-> P
    Q -. persisted .-> K
    W -. persisted .-> K
~~~

There are seven individually executed nodes, not a single wrapper around `run_plan`. The graph's input and every node output contain a strict JSON-serialized `Executive` contract. A real `StateGraph` compiles with `SqliteSaver` and `interrupt_after=["plan"]`. New invocations request synchronous durability; continuing a pending thread uses `graph.invoke(None, config, durability="sync")`. This static pause is a teaching/control boundary, not LangGraph's dynamic human-approval primitive: no approval payload is accepted.

### 2.1 Lifecycle contract

| Executed node | Durable stage | Next node |
|---|---|---|
| intent | INTENT_VALIDATED | discovery |
| discovery | DISCOVERED | architecture |
| architecture | DESIGN_PROPOSED | select |
| select | MODULE_SELECTED | generate |
| generate | CONFIG_GENERATED | plan |
| plan | PLAN_VALIDATED | **PAUSE**; review pending |
| review | AWAITING_APPROVAL | END |

Discovery that is incomplete terminates this thread at `NEEDS_DISCOVERY`. A rejected contract or technical failure stops at `REJECTED` or `FAILED`. An unadmitted request returns `CLARIFICATION_REQUIRED` before creating a thread or calling a model. Ambiguous or invalid model output cannot proceed. Recovery uncertainty is a **reported operational status**, not a new business stage or an approval.

The existing Gate 05 state transition guard remains the invariant boundary. An earlier contract can never be replaced; immutable request and trace IDs, scope, timestamps, inventory, design, selection, config hash, plan, and summary remain correlated. Gate 10 binds the **backend-specific** configuration hash before planning; the unbound Gate 08 digest is not mistaken for it.

### 2.2 Checkpoints versus effects

A checkpoint alone does not make an external service idempotent. A process can crash after AWS, Bedrock or Terraform has completed work, yet before the graph commits its result.

Gate 10 uses two durable local SQLite databases:

- `checkpoints.sqlite`: real LangGraph state and history; thread identity is `wf-` plus 32 lowercase hex digits.
- `attempts.sqlite`: independent reservation with a unique primary key of thread ID and node. Each reservation commits **before** executing that node. No retry policy is installed on graph nodes.

The journal intentionally prioritizes avoiding duplicate effects over availability. If a pending node has a reservation, it may have executed. Stop with `RECOVERY_REQUIRED`. Do not replay it even when the underlying call appears read-only, including billable model requests. A node that completed and whose output is checkpointed is never replayed. A pending node with no reservation can be resumed by the operator under the original pins and all current checks. A hard interrupt before reservation therefore differs from a hard interrupt after reservation.

This provides conservative **at-most-once node attempts per thread** on a single host with intact storage. It does not prove an exactly-once network or AWS transaction. A failure can still leave an orphan private plan or Terraform lock. No automatic rollback, lock deletion, retry, history edits or thread forks are supported. Do not manually alter either database.

A non-blocking OS advisory flock serializes all executive commands on the host. Gate 09 retains its separate local planner lock and remote S3 lock checks. SQLite uses WAL and FULL synchronous commits; database and journal files are private to the heph account, with no pickle fallback or dynamic msgpack extension reconstruction. The graph serializes its own envelope as primitive JSON. In a managed production service the checkpointer and event store should be separately protected, backed up, and governed.

### 2.3 Storage and lifetime

~~~
/var/lib/heph/
├── gate09/                         # existing plan-only store (0700)
│   ├── .planner.lock
│   └── plans/plan-.../
│       ├── <plan-sha>.tfplan
│       ├── artifact.json
│       ├── summary.json
│       ├── receipt.json
│       ├── config-manifest.json
│       └── module-selection.json
└── gate10/                         # new checkpoint store (0700)
    ├── .workflow.lock
    ├── checkpoints.sqlite
    ├── attempts.sqlite
    └── SQLite-managed WAL/SHM files when active
~~~

Checkpoints survive CLI process exits and normal reboot while the same encrypted root volume persists. They **do not survive the lab's disposable EC2 instance replacement**. The store is local operational state, not immutable evidence. The runtime OS account can read and alter its own files; root or a compromised heph process defeats local integrity assumptions. Independent signing, remote retention and authorization arrive in later gates. Do not publish either database, plan binaries, normalized inventory, or credentials. Historical checkpoints can still contain the original admitted synthetic text; never submit sensitive production requests.

No SDK credentials, client objects, raw model responses, raw Terraform JSON or plan bytes are serialized into the executive contract. The full normalized AWS IDs in typed checkpoints and canonical metadata are nevertheless sensitive. CLI output is intentionally redacted.

### 2.4 Review is not approval

Resume performs an entirely separate deterministic review of the **same** saved plan, without executing Terraform, calling a model, regenerating a plan, or accepting new instructions:

1. Restore the same thread and checkpoint from SQLite.
2. Match the trusted current release digest, target digest and catalog pin digest.
3. Revalidate the typed history, and enforce the earlier 300-second discovery freshness boundary.
4. Regenerate the deterministic configuration **in memory only** and compare the bound hash and module selection.
5. Read only the exact private artifact directory. Verify canonical bytes of the receipt, manifest, selection, summary and artifact, and the saved binary plan SHA-256.
6. Acquire the existing verified short-lived **planner** session solely for read checks. Confirm no remote lock and the versioned empty S3 state fingerprint is still the same as the planning receipt. Recheck lock absence and inventory freshness.
7. Advance to AWAITING_APPROVAL; END. The hash and plan ID remain identical.

The S3 recheck is point-in-time, not a transaction or assertion that the state will remain unchanged. The plan might become stale after the last successful check. A subsequent status or repeated resume merely reports the historical terminal result. No one should apply a plan based on this status alone.

## 3. Source delivery and dependencies

Merge this incremental package into your Gate 01–09 repository. It is not a fresh repository or a deployed service.

~~~
core/
  executive.py
  executive_review.py
  workflow_store.py
schemas/
  executive.py
runtime/
  gate10-requirements.in
  gate10-requirements.lock
scripts/
  operations/
    build_gate10_release.py
    rotate_gate10_release.py
  validation/
    gate10_check.py
    gate10_runtime_check.py
tests/unit/test_gate10.py
patches/gate10-executive.patch
gates/
  gate10.md
  gate10-testing.md
~~~

The patch modifies heph.py (new commands), the inherited release builder (adds Gate 10's hash-locked vendor dependencies), and cloud-init (creates the protected checkpoint directory). Neither the IAM grant definitions, model identity, catalog contents, Terraform commands, nor network endpoint boundaries are broadened.

The selected lab baseline is Python 3.12, LangGraph **1.0.5**, langgraph-checkpoint-sqlite **3.0.0**, and the exact resolved hash-locked transitive wheels supplied in the package. These are deliberately pinned tested versions, not a claim that they are the latest available. Terraform stays at 1.14.8 and AWS provider 6.66.0. Use enterprise-approved dependency review and vulnerability scanning before promotion. No remote LangSmith tracing is configured; the CLI explicitly disables it and the private endpoint topology is unchanged.

From the repo root, inspect the patch and apply after reviewing the changes. If your local files differ, reconcile rather than force it.

~~~bash
git status --short
git apply --check patches/gate10-executive.patch
git apply patches/gate10-executive.patch

uv venv --python 3.12 .venv-gate10
uv pip install --python .venv-gate10/bin/python --require-hashes --only-binary :all: \
  -r runtime/requirements.lock \
  -r runtime/gate05-requirements.lock \
  -r runtime/gate10-requirements.lock
source .venv-gate10/bin/activate

python scripts/validation/gate10_check.py
python scripts/validation/gate09_check.py
python scripts/validation/gate08_check.py
python scripts/validation/gate07_check.py
python scripts/validation/gate06_check.py
python scripts/validation/gate05_check.py check
python -m unittest discover -s tests/unit -v
python -m unittest discover -s tests/security -v
~~~

The supplied authoring checks passed 17 Gate 10 tests, 220 total unit tests (including Gate 10), and 41 security tests: 261 tests across both discovered suites. See the included testing record for scope and limitations.

Review dependency changes and commit reviewed source through normal change management. Keep .heph/, .venv-gate10/, account-specific files, release binaries and plan artifacts out of Git. The test suite uses real LangGraph and SQLite with mocked cloud/TF boundaries; passing tests is not live AWS acceptance.

## 4. Code walkthrough

### Stage contract

`schemas/executive.py` owns the checkpoint envelope: thread, release/target/catalog hashes, admitted text before intent, the prior `WorkflowState`, completed nodes, bounded model token usage and planner receipt. The typed model rejects noncontiguous stages, unbound receipt, invalid authority keys and early plan fields. The actual model receives no permission to decide an edge.

### StateGraph

`core/executive.py` builds exactly seven nodes using conditional edges. `execute` projects one specialist result to the previous immutable workflow contract; `advance` rechecks scope, history, freshness, catalog selection, and create-only constraints before allowing stage advancement.

The meaningful code is:

~~~python
graph = StateGraph(GraphState)
# add the seven explicitly declared node handlers and conditional edges
graph.add_edge(START, "intent")
return graph.compile(checkpointer=saver, interrupt_after=["plan"])

# initial invocation
graph.invoke({"envelope": canonical_bytes(e).decode("ascii")},
             config, durability="sync")
# explicit resume: no new state or approval payload
graph.invoke(None, config, durability="sync")
~~~

The journal's reservation is outside the checkpoint database transaction, by design. It is *not* the state machine. It is the "do not repeat uncertain effects" rule. The architecture node restores the validated intent token usage and ordering in a fresh Bedrock reasoner so it cannot rerun intent to reconstruct its budget.

### CLI

| Command | Input | Effect |
|---|---|---|
| heph workflow-start | bounded controlled English stdin | new thread, seven-stage flow pauses after plan (six completed) |
| heph workflow-status --thread ID | ID only | read checkpoint and journal, no AWS/model/Terraform |
| heph workflow-resume --thread ID | ID only | resume next pending node under guards; on normal path, review only |
| heph workflow-resume on terminal thread | ID only | return historical terminal result, no edge executed |

The legacy Gate 09 manual plan command is retained for compatibility; it does not advance or create a Gate 10 workflow. A user who wants the lifecycle must use workflow-start. There is no workflow-approve, workflow-apply, replay, reset, arbitrary checkpoint ID, or new state update CLI.

The CLI prints the generated thread ID to stderr before starting graph execution so the operator has the ID after an interrupted process. JSON stdout is the redacted report. It reports reserved model/plan node attempts rather than fabricating successful call counts for ambiguous outcomes. Token usage is complete only when recorded model-node usage covers every attempted model node. A successful thread uses two ordered model calls (384 + 256 output-token caps) and one planning attempt.

## 5. Security boundaries and threat decisions

| Risk | Gate 10 control | Limitation |
|---|---|---|
| Prompt injection or unsupported request | Gate 07 full-match admission, strict contracts, restricted candidates | Not arbitrary-language orchestration |
| Model selects execution/approval | Hardcoded graph and no such action | Compromised runtime OS is outside this guarantee |
| Replayed effect after restart | Independent committed per-node reservations and synchronous checkpointing | Uncertain attempt requires human recovery |
| Checkpoint cross-thread or state injection | Strict ID, envelope validation, no public update/fork APIs | Local checkpoint is not independently signed |
| Changed catalog, target, release | Pinned digests checked before execution/resume | Terminal historical status may outlive current pins |
| Plan artifact tamper | Exact canonical metadata and binary SHA comparison | Co-compromise of local database and artifacts is not prevented |
| Stale environment or state | 300-second inventory, exact state version/ETag/hash, no lock | Point-in-time check, no future guarantee |
| Unauthorized apply | No graph edge/CLI/tool command; IAM quarantine | Future deployment worker must independently enforce authorization |
| Disclosure | Protected local store, redacted CLI, disabled tracing | Checkpoints contain sensitive normalized IDs |
| Concurrent execution | Executive flock and existing planner lock | Single-host lab, not horizontally scaled |

Pipelock and AgentSH remain relevant subsequent security layers: protect egress and tool/runtime boundaries respectively. They do not replace IAM, state-machine validation, independent policy enforcement or an approval service. Do not introduce them as a substitute for this gate's existing private network or trust boundaries.

## 6. Human-operated release rotation

Gate 10 uses the same digest-bound release rotation as Gate 09. The instructions below concern the **human management-plane installation**, not an automated workload apply. The old Gate 09 runtime EC2 instance and its encrypted root volume will be destroyed and recreated. This loses previous local plans; retain only approved sanitized evidence. Do not use this procedure for a stateful production instance. Do not clear or reseed the managed workload Terraform state; verify that it remains the Gate 09 initial empty state. Stop if it is not empty or a lock exists.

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
python scripts/operations/rotate_gate10_release.py prepare-target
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
cat .heph/gate10/target.json
git check-ignore .heph/gate10/target.json
~~~

If git check-ignore fails, add .heph/ and .venv-gate10/ to local Git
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
python scripts/operations/build_gate10_release.py \
  --target-file .heph/gate10/target.json \
  --catalog-revision "$CATALOG_REVISION" \
  --provider-zip .heph/gate09/provider/terraform-provider-aws_6.66.0_linux_amd64.zip

export RELEASE_SHA256=REPLACE_WITH_ACTUAL_BUILD_SHA256
export RELEASE_FILE="$PWD/.heph/gate10/$RELEASE_SHA256.tar.gz"
git check-ignore "$RELEASE_FILE"
~~~

The trusted build uses all three hash-locked dependency files and Linux x86-64 Python 3.12 wheels, plus the original pinned
Terraform 1.14.8 binary and checksum. It packages explicit source files,
not the entire repository or operator environment. The target, reviewed catalog, validation code, packed provider ZIP and mirror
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
python scripts/operations/rotate_gate10_release.py pause
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate10-pause.tfplan
terraform -chdir="$RT" show gate10-pause.tfplan
~~~

Expected: 0 add, 0 change, **1 destroy** (module.runtime.aws_instance.runtime[0]).
Root disk deletion follows the existing instance lifecycle. No endpoint,
security group, S3 bucket, policy or other resource deletion. If any other
resource change appears, stop and reconcile. Do not use targeted destroy or
forceful state manipulation to make the count fit. Reconfirm account,
default workspace and the exact reviewed saved plan before applying.

~~~bash
python scripts/validation/gate01_check.py
terraform -chdir="$RT" apply -input=false gate10-pause.tfplan
~~~

Wait until the old instance terminates and its ENI is gone. The endpoints
remain active and billable. The rotate command independently verifies the
paused baseline; if eventual consistency causes a failure, wait and
recheck. Do not broaden permissions to get past the check.

### 6.5 Rotate the two local configurations

~~~bash
python scripts/operations/rotate_gate10_release.py rotate --release-file "$RELEASE_FILE"
python scripts/validation/gate04_check.py --config-check
~~~

This command performs read-only AWS verification and local configuration
writes only; it does not apply infrastructure. It rechecks the current
sealed IAM, old release and paused network, recomputes the expected
target from the verified workload baseline, reads the target and verifies the catalog pin/content and provider ZIP inside
the new archive, verifies its new object checksum and recompiles the
identity with only the release digest changed. Local backups under
.heph/gate10/ are created exclusively. The two local rewrites are not a
transaction. If any step fails, stop and inspect backups and actual
cloud state. Do not rerun blindly, reset state or apply with mismatched
digests. Restore reviewed matching config only after checking the actual
IAM and endpoint state; never restore an old policy during a live rotation.

### 6.6 Review and apply exact policy changes

Identity first; only the runtime permission boundary and inline grants
should change, with discovery/planner/verifier/deployment unchanged.

~~~bash
terraform -chdir="$ID" plan -input=false -lock-timeout=30s -out=gate10-identity.tfplan
terraform -chdir="$ID" show gate10-identity.tfplan
~~~

Expected 0 add, 2 change, 0 destroy: aws_iam_policy.boundary["runtime"]
and aws_iam_role_policy.grants["runtime"]. Only the exact release
object ARN in the allow and/or matching deny outside the approved object
should change. Review model and role permissions and quarantine.
Only after these checks:

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate03_check.py --config-check
terraform -chdir="$ID" apply -input=false gate10-identity.tfplan
python scripts/validation/gate03_check.py
~~~

Now rotate the S3 gateway endpoint policy while launch=false:

~~~bash
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate10-endpoint.tfplan
terraform -chdir="$RT" show gate10-endpoint.tfplan
~~~

Expected 0 add, 1 change, 0 destroy:
module.runtime.aws_vpc_endpoint.s3, exact release object only.
Planner state/lock rules, route tables and endpoint attachments unchanged.
No runtime instance, no network opening.

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" apply -input=false gate10-endpoint.tfplan
~~~

IAM and endpoint policy propagation can take time. Stop on any unexpected
change or policy mismatch. Always review saved plans before applying;
this lab does not authorize arbitrary Terraform operations.

### 6.7 Relaunch the private runtime

~~~bash
python scripts/validation/gate04_check.py --enable-launch
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate10-launch.tfplan
terraform -chdir="$RT" show gate10-launch.tfplan
~~~

Expected one EC2 add only (same private placement, same profile, approved
AMI, IMDSv2, encrypted root, no public IP, digest-bound verified release).
Review and apply only the exact plan.

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" apply -input=false gate10-launch.tfplan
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

## 7. Live lab — give HEPHAESTUS executive function

After the new private host is ready, open SSM. Use the locked-down heph user and minimal environment.

~~~bash
sudo cloud-init status --wait
sudo test -f /etc/heph/bootstrap-complete
sudo stat -c '%a %U %G %n' /var/lib/heph/gate09 /var/lib/heph/gate10
sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
  heph identity
~~~

Both local stores must report mode 700 and owner heph. The following checker performs a new controlled request and resumes in **distinct CLI processes**, then verifies terminal idempotence. It uses two billable Bedrock calls, bounded AWS discovery, one native AWS Terraform plan, and a read-only recheck of the managed-state fingerprint. No workload is deployed.

~~~bash
sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
  PYTHONPATH=/opt/heph/runtime/vendor:/opt/heph/runtime \
  /usr/bin/python3 -B /opt/heph/runtime/scripts/validation/gate10_runtime_check.py
~~~

Expected final text:

~~~
GATE10_LIVE_EXECUTIVE_PASS; no authorization or workload apply
~~~

### 7.1 Student demonstration (optional, another normal two model calls)

Start an additional synthetic workflow. Run the next commands promptly: the captured inventory must be less than 300 seconds old at review.

~~~bash
printf '%s\n' 'Create one private Ubuntu 24.04 EC2 instance named heph-demo using t3.micro with 30 GiB encrypted EBS, IMDSv2 required, and monitoring enabled.' \
 | sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph heph workflow-start
~~~

Illustrative output (IDs and hashes abbreviated; actual values must come from your report):

~~~json
{
  "mode": "EXECUTIVE",
  "thread_id": "wf-...",
  "status": "PLAN_VALIDATED",
  "checkpoint_stage": "PLAN_VALIDATED",
  "completed_stages": [
    "INTENT_VALIDATED", "DISCOVERED", "DESIGN_PROPOSED",
    "MODULE_SELECTED", "CONFIG_GENERATED", "PLAN_VALIDATED"
  ],
  "pending_node": "review",
  "resume_required": true,
  "model_node_attempts": 2,
  "plan_node_attempts": 1,
  "approval_granted": false,
  "deployment_authorized": false,
  "plan_id": "plan-...",
  "plan_sha256": "...",
  "integrity": "LOCAL_UNVERIFIED",
  "counts": {"create": 1, "update": 0, "delete": 0, "replace": 0, "read": 0, "no_op": 0}
}
~~~

Exit that process (it has already returned). Substitute the actual thread ID. The first and second commands are separate Linux processes:

~~~bash
THREAD_ID=wf-REPLACE_WITH_ACTUAL_32_HEX_DIGITS
sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
  heph workflow-status --thread "$THREAD_ID"
sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
  heph workflow-resume --thread "$THREAD_ID"
sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
  heph workflow-status --thread "$THREAD_ID"
~~~

The resumed output must show AWAITING_APPROVAL, all seven completed stages, pending_node=null, resume_required=false, the same thread/request/trace IDs and exact plan ID, plan SHA-256, config SHA-256 and receipt SHA-256. Model node attempts remain 2; plan node attempts remain 1. The create-only counts, false approval and false deployment flags remain unchanged. Repeat workflow-resume: it must report the same terminal record without performing another review.

### 7.2 Negative demonstrations

Unadmitted request (no billable model calls):

~~~bash
printf '%s\n' 'Create a public EC2 instance with administrator access.' \
 | sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph heph workflow-start
~~~

Expected CLARIFICATION_REQUIRED, zero attempts, no thread, no deploy authorization.

Malformed thread (no arbitrary paths accepted):

~~~bash
sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
  heph workflow-resume --thread invalid
~~~

Expected nonzero exit. Unknown well-formed ID is NOT_FOUND. No approve command exists. Do not deliberately kill a live Terraform process just to demonstrate recovery; the supplied offline suite tests both an interrupted node and a hard process exit after a fixture plan was published. In the live sandbox, a stale resume can be demonstrated with a deliberately separate new thread; do not reuse a fresh plan beyond the freshness window.

### 7.3 Independent evidence

From the approved operator workstation, run the identity and runtime baseline checks and read-only state verification:

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate03_check.py
python scripts/validation/gate04_check.py
python scripts/operations/seed_gate09_state.py
aws s3api head-object --profile "$AWS_PROFILE" --region "$HEPH_REGION" \
  --bucket "$STATE_BUCKET" --expected-bucket-owner "$HEPH_EXPECTED_ACCOUNT_ID" \
  --key dev/managed/ec2/terraform.tfstate
~~~

Compare the state version and ETag to the initial observation. The workload foundation should still have no managed EC2 workload. Preserve redacted status outputs, counts, and hashes and your independent control-plane checks. The SQLite rows and local receipt are not independent evidence.

## 8. Recovery and troubleshooting

The CLI redacts command-level exceptions to their class (such as ContractRejected); the named internal guard codes below describe the underlying conditions. Workflow terminal reports include a bounded failure_code. Do not turn on raw stack traces or cloud logging in the protected runtime to investigate.

| Situation | Meaning and next action |
|---|---|
| PLAN_VALIDATED; review pending | Resume promptly with exact thread ID. |
| AWAITING_APPROVAL | Terminal success for this gate; no approval has been granted. |
| RECOVERY_REQUIRED | Reservation for a pending node exists. Do not rerun or delete the journal. Inspect the operator's logs, plan evidence and AWS state/lock independently. |
| FAILED / REJECTED / NEEDS_DISCOVERY | Terminal; fix underlying issue in approved change control and start a fresh request only after confirming no outstanding lock or unreviewed side effect. |
| STALE_INVENTORY | No review of stale evidence. Do not edit timestamps. Start a new workflow after verifying state. |
| WORKFLOW_PIN_CHANGED | Release/target/catalog changed. Do not resume under a different policy or edit checkpoint fields. |
| WORKFLOW_BUSY | Another executive command owns the lock. Wait for it to finish; do not remove lock files. |
| NOT_FOUND | Unknown ID or checkpoint absent. Check the exact thread and same host/volume. An ID captured before the first checkpoint may have no durable record. |
| Missing/tampered artifact | Fail closed. Never regenerate a replacement under the old plan ID. |
| State lock present | Investigate owner and ongoing Terraform operation independently. Never force-unlock merely to get a passing lab. |
| Local disk full/corrupt | Stop; preserve storage for review. This single-host prototype has no automatic repair, failover or migration. |
| Dependency/import failure | Rebuild/rotate reviewed release; never install ad hoc packages on the private host. |
| CLI times out or abruptly exits | Check the stderr thread ID and status. Do not blindly start again or assume no billable effects occurred. |

There is no automatic checkpoint reclamation; monitor volume usage, retain only controlled lab evidence and design an explicit retention/purge policy before any production deployment. Existing SQLite history is retained on the same volume. Do not copy the database while a writer is active or expose WAL/SHM files. Do not insert rows directly to "fix" a state. A clean terminal failure can include already completed history and a locally published plan, but still carries no authorization.

## 9. Definition of Done

- [ ] Existing Gates 01–09 accepted in the approved sandbox.
- [ ] All Gate 10 unit tests pass using real LangGraph and SQLite, including distinct process resume and hard-exit recovery.
- [ ] All inherited unit/security regression tests and prior validation gates pass.
- [ ] Release reviewed, pinned catalog and provider verified, dependency wheels hash-locked, runtime installed by digest rotation.
- [ ] Private stores owned by heph, mode 0700; files private, no external tracing.
- [ ] Start pauses at PLAN_VALIDATED with six completed validated stages, exact create-only plan, two budgeted model calls, one plan attempt.
- [ ] Status on a separate process opens neither AWS nor model nor Terraform.
- [ ] Explicit resume in a separate process rechecks same plan/artifacts and empty remote state; ends at AWAITING_APPROVAL with seven completed stages.
- [ ] Identical plan, configuration, receipt, request, trace and thread values throughout successful pause and resume.
- [ ] Repeat resume at terminal status performs no work.
- [ ] Negative admission, invalid thread, stale inventory, tamper, wrong release and uncertain attempt fail closed.
- [ ] No deploy authorization, no apply, no broadening of IAM, private network baseline unchanged; independent state version and ETag unchanged.

## 10. Interview discussion

1. Why should an LLM never be responsible for a workflow transition?
2. How does a LangGraph checkpoint differ from the authoritative Terraform state?
3. Why can a crash between plan completion and checkpoint commit produce duplicate work in naive designs? What does the attempt journal trade away?
4. What is the difference between a plan binary, its summary, a local receipt, policy verification and an actual human approval?
5. Why does resume use the same thread ID and no arbitrary state payload?
6. Why is a static graph pause different from an authorized approval? What would a real approval system need?
7. How could you replace this single-host store with a production service without changing the specialist agents or Pydantic contracts?
8. Where would you deploy Pipelock and AgentSH in this topology and what failures would they not prevent?

A strong candidate should demonstrate the workflow live, show the exact same plan hash across two processes, and explain why a successful review still cannot execute a workload change.

## 11. Next step

Epic I has the core executive lifecycle. The next security increment should introduce independent policy validation, evidence integrity and an explicit approval authority before any deployment capability. The eventual isolated execution worker must independently verify a fresh, specifically approved, unchanged plan, trusted state and short-lived authorization. Do not extend this graph with an apply edge now.

## References

- LangGraph persistence: https://docs.langchain.com/oss/python/langgraph/persistence
- LangGraph durable execution: https://docs.langchain.com/oss/python/langgraph/durable-execution
- SQLite checkpointer: https://reference.langchain.com/python/langgraph/checkpoint.sqlite/SqliteSaver
- Gate 05 contracts, Gate 06 discovery, Gate 07 reasoning, Gate 08 immutable catalog, Gate 09 deterministic plan.
