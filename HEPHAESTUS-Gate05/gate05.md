# Gate 05 — Schemas & Data Contracts

**Project:** HEPHAESTUS (HEPH) · **Epic I:** Autonomous Infrastructure Management  
**Jira:** [HEPH-9](https://theowaf.atlassian.net/browse/HEPH-9)  
**Execution mode:** Offline, deterministic Python 3.12  
**Prerequisite:** Gates 01–04; complete Gate 04 live acceptance separately.

> Gate 04 gave HEPHAESTUS a voice. Gate 05 gives it a grammar.
>
> A valid answer is not an authorized action.

## 1. Mission

Create the language HEPHAESTUS will use to express infrastructure intent,
inventory, architectural proposals, module selections, Terraform planning
metadata, evidence, and workflow state. Use strict Pydantic models to divide
untrusted reasoning from deterministic infrastructure tooling.

Students will follow a simulated EC2 request through every contract to
AWAITING_APPROVAL, then demonstrate that malformed, unsafe, stale, substituted
and out-of-scope inputs cannot progress through the same guards.

**This is a schema engineering milestone.** There is no new AWS infrastructure,
IAM policy, inference request, generated HCL, real plan, actual approval,
deployment worker, LangGraph checkpoint, or CrewAI runtime in Gate 05.
The demo deliberately uses synthetic AWS IDs, a simulated clock, placeholder
catalog and plan digests, and an explicit non-authoritative evidence label.
Gate 06 will supply real inventory. Gate 07 will supply actual model proposals.
Do not present the Gate 05 demonstration as a deployed agent.

## 2. Learning objectives

After this gate students should be able to:

1. Distinguish a model-generated proposal from a trusted request envelope.
2. Implement strict, nested Pydantic validation rather than informal dictionaries.
3. Generate correlation IDs without trusting identifiers supplied by a model.
4. Normalize resource relationships and distinguish partial discovery from
   a valid empty inventory.
5. Resolve resource references against trusted inventory and an operator allowlist.
6. Bind request, design, module, configuration, plan and summary metadata with digests.
7. Enforce a deterministic, plan-only workflow transition rule.
8. Export versioned JSON Schema and detect incompatible schema drift.
9. Explain why validation, identity, authorization, execution containment and
   independent evidence are distinct controls.

## 3. Architectural placement

~~~mermaid
flowchart TD
    HUMAN["Authenticated requester — future trusted handler"] --> CTX["Trusted scope and identity"]
    HUMAN --> LLM["Intent reasoning — Gate 07"]
    LLM -->|Untrusted JSON only| P["IntentProposal / strict validation"]
    P --> B["bind_request"]
    CTX --> B
    B --> R["InfrastructureRequest"]
    R --> D["InventorySnapshot — deterministic discovery / Gate 06"]
    D --> F{"Complete, fresh, same scope?"}
    F -->|No| NEED["NEEDS_DISCOVERY / stop"]
    F -->|Yes| ARCH["EC2Design proposal — Gate 07"]
    ARCH --> DB["bind_design"]
    R --> DB
    D --> DB
    TRUST["Approved operator target allowlist"] --> DB
    DB --> DES["DesiredState"]
    DES --> SELECT["Deterministic module selection — Gate 08"]
    PIN["Trusted catalog pin"] --> SELECT
    SELECT --> MODULE["ModuleSelection"]
    MODULE --> PLAN["PlanArtifact and PlanSummary — Gate 09"]
    PLAN --> WF["Workflow transition guard — Gate 10 LangGraph"]
    WF --> WAIT["AWAITING_APPROVAL — terminal in Epic I"]
    WF --> EVID["EvidenceEvent — local, unverified"]
    P -->|Malformed / unsafe| REJECT["Reject"]
    WAIT -. "No apply path" .-> STOP["Deployment authority quarantined"]
~~~

Gate 05 supplies the boxes that describe and validate data, not the future
services that produce real data or execute actions. LangGraph will own durable
workflow state and controlled transitions in Gate 10; the persistent artifact
store will own business artifacts. CrewAI can coordinate specialist reasoning
agents when the workflow requires them. Neither framework bypasses the
deterministic guards or the Gate 03 IAM boundaries.

### 3.1 Trust assignments

| Contract or input | Producer in the eventual live design | Trust rule |
|---|---|---|
| IntentProposal | Intent model | Untrusted JSON |
| InfrastructureRequest | Trusted handler | Scope and requester independently verified, IDs generated |
| InventorySnapshot | Scoped discovery service | Verify provenance, completeness, timestamps and graph |
| EC2Design | Architecture model | Untrusted selection and rationale |
| DesiredState | Deterministic binding | Preserve original requested parameters; resolve approved IDs |
| ModuleSelection | Trusted catalog selector | Immutable reviewed revision and source digest |
| PlanArtifact | Deterministic planner | Compute digests from real protected bytes, never model values |
| PlanSummary | Redacting deterministic plan parser | No raw state, plan, credentials or user data |
| EvidenceEvent | Deterministic producer | Local unverified until independent storage/verification |
| WorkflowState | Trusted workflow engine | Validate state AND permitted transition, never model input |

A JSON payload cannot establish that it was emitted by the producer listed here.
Producer names, scope, timestamps and hash strings are claims until the
producer and artifact are authenticated through the appropriate trust boundary.
Never accept a model-generated InfrastructureRequest, InventorySnapshot,
DesiredState, ModuleSelection, PlanArtifact, EvidenceEvent or WorkflowState
as authoritative simply because its schema validates.

## 4. Repository additions

Merge the package into your existing repository root. No existing Gate 02,
03 or 04 files are overwritten by this package. If your Gate 01 contains
placeholder schema files, review and merge rather than blindly overwriting
customizations.

~~~text
HEPHAESTUS/
├── core/
│   ├── contract_io.py
│   ├── correlation.py
│   ├── request_boundary.py
│   └── workflow_contract.py
├── schemas/
│   ├── __init__.py
│   ├── common.py
│   ├── request.py
│   ├── inventory.py
│   ├── desired_state.py
│   ├── module_selection.py
│   ├── plan.py
│   ├── evidence.py
│   └── workflow_state.py
├── docs/schemas/                         # 10 generated JSON Schemas
├── runtime/
│   ├── gate05-requirements.in
│   └── gate05-requirements.lock
├── scripts/validation/
│   ├── gate05_check.py
│   └── gate05_demo.py
├── tests/
│   ├── unit/test_gate05_contracts.py
│   ├── security/test_gate05_security.py
│   └── fixtures/gate05/
│       ├── intent-valid.json
│       ├── intent-invalid-public.json
│       ├── design-valid.json
│       └── inventory-observations.json
└── gates/
    ├── gate05.md
    └── gate05-testing.md
~~~

The later decision.py (Gate 14), approval.py (Gate 16), and execution.py
(Gate 17) are intentionally absent. A model should not be able to submit an
approval flag or transition into an execution state during Epic I.

## 5. Set up the offline validation environment

From the repository root on the approved operator workstation (Python 3.12
and trusted uv installation required):

~~~bash
git status --short
python3.12 --version
uv venv --python 3.12 .venv-gate05
uv pip install --python .venv-gate05/bin/python \
  --require-hashes --only-binary :all: \
  -r runtime/gate05-requirements.lock

source .venv-gate05/bin/activate
python -c 'import pydantic; print(pydantic.__version__)'
~~~

Expected Pydantic version is 2.13.4. The lock pins Pydantic, pydantic-core,
annotated-types, typing-extensions and typing-inspection, with verified
distribution hashes. Use your organization's approved package source (or
reviewed offline wheelhouse) and verify dependency changes before building
a release. The workstation can fetch approved dependencies; the deployed
private host remains isolated.

Add .venv-gate05/ to your local/global Git exclude if not covered by the
repository's existing rules. Do not commit virtual environments.

Gate 05 uses a **separate workstation environment and lock** so no Gate 04
runtime archive, instance, root pyproject, state key, IAM role or S3 endpoint
policy needs to change. Do not SSH into the host, install from the Internet,
or copy unreviewed packages there. The next runtime release will have to
merge dependency locks, stage the approved Linux Python 3.12 wheels, include
schemas/core sources in the release, and follow Gate 04's hash-bound release
and identity process. A host running Gate 04 alone does not have Gate 05
schemas or a new CLI command.

## 6. Inspect the strict base layer

Read schemas/common.py and core/contract_io.py.

~~~python
class Contract(BaseModel):
    model_config = ConfigDict(
        strict=True,
        extra="forbid",
        frozen=True,
        validate_default=True,
        revalidate_instances="always",
        hide_input_in_errors=True,
        allow_inf_nan=False,
    )
~~~

| Feature | Effect in these models |
|---|---|
| strict | Reject type coercion such as string "30" for an integer |
| extra forbid | Reject unknown or injected fields rather than ignore them |
| frozen | Prevent normal mutation after validation; nested models are frozen and arrays become tuples |
| validate_default | Validate defaults |
| revalidate_instances | Recheck incoming model instances instead of assuming they are valid |
| hide_input_in_errors | Reduce accidental raw-input display; not sufficient by itself |
| allow_inf_nan false | Reject nonfinite numeric values |

The wire entry point is parse_contract(model, raw_bytes), not an arbitrary
model constructor or model_construct. It additionally rejects duplicate JSON
keys at every level, non-object roots, invalid UTF-8, comments/trailing data,
nonfinite constants, inputs larger than 512 KiB and nesting deeper than 32.
It uses Pydantic strict JSON validation (JSON arrays can become immutable
tuples). It never repairs malformed text or strips Markdown fences to make
a model answer pass.

The CLI emits stable rejection codes rather than Pydantic error dumps,
potentially attacker-controlled field names, input text, secrets or invalid
values. Frozen models are not an isolation mechanism against arbitrary
Python execution. model_construct and model_copy(update=...) can bypass
normal validation; never expose them as a wire ingestion path. Revalidate
trusted Python instances at transition boundaries.

References: [Pydantic strict mode](https://docs.pydantic.dev/latest/concepts/strict_mode/),
[Pydantic configuration](https://docs.pydantic.dev/latest/api/config/),
[Pydantic model validation](https://docs.pydantic.dev/latest/concepts/models/).

## 7. Contract 01 — infrastructure intent

### 7.1 Untrusted intent proposal

For the first reference scenario a cloud engineer wants one private Ubuntu
EC2 instance. A future LLM converts natural language into the following
narrow JSON, but today's fixture substitutes for the LLM.

~~~json
{
  "schema_version": "1.0",
  "resource_type": "ec2",
  "parameters": {
    "name": "heph-demo",
    "instance_type": "t3.micro",
    "operating_system": "ubuntu-24.04",
    "subnet_type": "private",
    "public_ip": false,
    "ebs_encrypted": true,
    "ebs_size_gb": 30,
    "imds_tokens": "required",
    "monitoring": true
  }
}
~~~

The explicit Gate 05 reference limits are:

- One EC2 instance, t3.micro/small/medium, x86-64 Ubuntu 24.04.
- Private subnet; no public IP, encrypted 20–50 GiB volume, IMDSv2 required.
- Monitoring required (specific implementation and any costs reviewed later).
- Bounded lowercase logical name with no path syntax.
- Only dev scope, pinned by trusted context.
- No arbitrary AMI or security group at intent stage, IAM role, user_data,
  provider URL, shell command, HCL, backend, credentials or approval field.
- EBS-only, S3 and standalone security-group requests are future catalog
  capabilities, not implemented request types.

These are lab design limits, not a claim that a small instance is sufficient
for every enterprise workload. The approved catalog will ultimately enforce
resource lifecycle and cost restrictions. No spend is incurred by this test.

Run:

~~~bash
python scripts/validation/gate05_check.py validate-intent \
  tests/fixtures/gate05/intent-valid.json
~~~

Expected:

~~~json
{"status":"SCHEMA_VALID","resource_type":"ec2","deployment_authorized":false}
~~~

### 7.2 Trusted infrastructure request

core/request_boundary.py adds the fields the LLM is not entitled to choose:

| Field | Source |
|---|---|
| request_id | Trusted handler-generated UUID4, req- prefix |
| trace_id | Trusted handler-generated UUID4, trace- prefix |
| requester_ref | Identity verified by a future authenticated request handler |
| scope | Approved AWS account, region and dev environment |
| received_at | Trusted UTC clock |
| schema_version | Fixed supported version 1.0 |
| resource_type, parameters | Validated intent proposal |

The bind_request function **does not perform authentication**. Its trusted_scope
and authenticated_requester arguments are integration preconditions; callers
must obtain them from verified configuration and authenticated principal
context. The supplied demo uses synthetic values. No requester is an
approver just because a reference string resembles an administrator.

## 8. Contract 02 — inventory and relationships

InventorySnapshot carries scope, request/trace IDs, inventory ID, capture
start/end timestamps, completeness, resource records, edges and typed
discovery errors. It is a projection of discoveries, not an arbitrary dump of
AWS SDK responses.

| Record type | Normalized fields |
|---|---|
| vpc | VPC ID |
| subnet | VPC ID, AZ, private/public/unknown route classification, auto-public-IP flag |
| security_group | VPC ID, NONE/RESTRICTED/PUBLIC/UNKNOWN ingress classification |
| ami | Image ID, owner, architecture, OS classification, state |
| ec2 | Instance ID, subnet ID, security-group IDs, state |
| ebs | Volume ID, single attachment reference or none, encryption, size |
| route_table | Route table ID and VPC ID |

References use AWS resource ID shape patterns. A well-formed AWS ID is
not evidence of its existence or ownership. Edges must correspond exactly
to declared relationships (IN_VPC, IN_SUBNET, USES_SECURITY_GROUP, ATTACHED_TO).
Duplicate records, duplicate edges, wrong types, dangling edges and
cross-VPC instance/group membership are rejected. A partial snapshot can
contain missing referenced records but only edges whose endpoints exist.

| Completeness | Result |
|---|---|
| COMPLETE | No recorded errors; all declared graph references resolve |
| PARTIAL | Explicit errors; normalized but not usable for design |
| FAILED | Explicit errors; no usable resource records or edges |

An empty COMPLETE snapshot is structurally valid, but not adequate to
select required workload resources. Gate 06 must actually implement scoped
API access, pagination, caps, normalized classification, and coverage checks.
The model cannot assert that the collector has queried every required API.
If a resource cannot be faithfully represented (e.g. EBS multi-attach),
the collector must fail closed rather than invent a single attachment.
Route and ingress classifications are currently fixture claims; later
collection must derive them from actual routing/rules and scope.

### 8.1 Temporal and scope checks

The deterministic guard rejects a snapshot if the request and trace IDs or
scope do not match, or if discovery is incomplete, starts before the request,
finishes in the future, takes more than 120 seconds, or began more than 300
seconds before the trusted current time. These are intentionally conservative
lab bounds. They do not eliminate time-of-check/time-of-use risk. Repeat
fresh discovery and later revalidate artifacts before any real execution.

## 9. Contract 03 — desired state

The EC2Design input contains only the supported module ID, VPC ID, subnet ID,
security group ID, AMI ID and bounded rationale. The rationale is untrusted
text, never a command, authority, policy or executable expression.

bind_design verifies all four referenced resources are both observed and
explicitly approved by a separate ApprovedTarget object. It ensures the
subnet and security group belong to the workload VPC, that the subnet
is classified private and does not auto-assign public IPs, the security
group has no ingress, and the image is available, x86-64 Ubuntu 24.04 with
the approved owner. Gate 06 will supply the real observed and approved
information. No network path or access conclusion can be inferred from
the synthetic fixture.

It produces DesiredState by retaining the original request parameters and
attaching the inventory ID, request digest and inventory digest. The design
cannot quietly change t3.micro to an expensive instance or public IP, or
switch from the approved workload VPC to the management VPC.

## 10. Contract 04 — module selection

ModuleSelection contains the fixed initial module aws.ec2.private version
0.1.0, catalog revision, catalog digest, module source digest, the digest of
the bound DesiredState and validated module parameters.

select_module is deterministic; the identical desired state and trusted
pin yield identical selection. No model-controlled path, remote module URL,
revision, provider configuration or executable source is accepted.

Gate 08 will load and verify the actual immutable catalog. The pin in
Gate 05 is deliberately synthetic. Correctly shaped SHA-256 strings do not
prove that any corresponding source exists.

## 11. Contracts 05 and 06 — plan and summary

PlanArtifact establishes the future metadata boundary around a saved plan:
plan ID, request/trace/scope, timestamp, source commit, selected-module
digest, configuration digest, saved-plan digest, summary digest, toolchain
versions, fixed managed EC2 state key, protected object reference.

The artifact key is strictly plans/<plan_id>/<plan_sha256>.tfplan, never a
user-provided local path or S3 destination. The actual storage resolver
and planner arrive at Gate 09. A plan digest must be computed over a real
saved plan's bytes by the planner, not generated by a model or chosen
by the requester.

PlanSummary contains only bounded typed change records and their
counts, correlated plan identity, and a redaction-status label. Counts
must equal the individual actions. Delete, update, replace, read and
no-op can be represented for reporting but the initial workflow accepts
only one aws_instance create and no other actions. This deliberately
narrow reference rule excludes even a no-op from Gate 05 acceptance;
later support for an idempotent repeat must be explicit.

The redaction label is not a proof of redaction; Gate 09 must implement
the actual deterministic sanitizer. Never send binary plans, raw
terraform show -json, raw state, credentials or unreviewed outputs to a
model, GitHub, Jira or an interviewer.

### 11.1 Integrity chain

~~~text
InfrastructureRequest ──sha256──┐
InventorySnapshot ──────sha256──┴──> DesiredState
                                      └──sha256──> ModuleSelection
                                                     └──sha256──> PlanArtifact
Configuration bytes ───────────────────────────sha256──────────────> |
Saved plan bytes ──────────────────────────────sha256──────────────> |
PlanSummary ───────────────────────────────────sha256──────────────> |
WorkflowState ─────────────────────────────────sha256─────────────> EvidenceEvent
~~~

contract_io.digest computes SHA-256 over locally defined canonical JSON:
sorted keys, compact separators, ASCII escapes, no NaN; array order
preserved. Gate 06 should emit a stable inventory/edge order. This
encoding is deterministic for these Python contracts, not a standardized
cross-language signing format. A digest detects changes relative to a
trusted original; it cannot authenticate a producer or stop someone
who can rewrite all the data and all the digests. Gate 15 introduces
independent integrity protection.

## 12. Contract 07 — evidence

EvidenceEvent includes event ID, scope, request/trace IDs, producer,
event type, time, outcome, subject digest and optional plan ID. The
producer and event type must agree; a plan-stage event needs a plan ID,
and early events must not claim one.

All Gate 05 evidence is explicitly LOCAL_UNVERIFIED. There are no signing
keys, immutable remote sinks, retention policy or independent cloud
receipts in this gate. Gate 12 and later evidence gates extend this
boundary, Gate 15 verifies independent integrity, and actual AWS
CloudTrail records remain separate from agent claims.

## 13. Contract 08 — workflow state

~~~mermaid
stateDiagram-v2
    [*] --> INTENT_VALIDATED: trusted handler
    INTENT_VALIDATED --> NEEDS_DISCOVERY: incomplete or stale
    NEEDS_DISCOVERY --> DISCOVERED: fresh complete snapshot
    INTENT_VALIDATED --> DISCOVERED
    DISCOVERED --> DESIGN_PROPOSED
    DESIGN_PROPOSED --> MODULE_SELECTED
    MODULE_SELECTED --> CONFIG_GENERATED
    CONFIG_GENERATED --> PLAN_VALIDATED
    PLAN_VALIDATED --> AWAITING_APPROVAL
    INTENT_VALIDATED --> REJECTED
    DISCOVERED --> FAILED
    CONFIG_GENERATED --> FAILED
    AWAITING_APPROVAL --> [*]
    FAILED --> [*]
    REJECTED --> [*]
~~~

RECEIVED is intentionally not persisted as a raw unvalidated request in
this contract; initial wire rejection is handled by the request handler.
A validated workflow starts at INTENT_VALIDATED. Explicit MODULE_SELECTED
makes the catalog boundary visible before configuration generation.
All nonterminal states may transition to a controlled failure or rejection.
NEEDS_DISCOVERY allows one recovery transition to a fresh DISCOVERED state
or failure/rejection; no unbounded loop is implemented.

Each state must have exactly the artifacts accumulated up to that stage.
Request, scope, trace ID, references, artifact digests and timestamps
must agree. The previous validated state is passed to advance, which
checks permitted transitions, trusted target and catalog pin, stable
history, fresh inventory and supported plan actions.

**A structurally valid WorkflowState alone is not a transition receipt.**
Always call the transition guard against the actual trusted previous
state and independently supplied context. Do not use a state loaded
from model output as the previous state. No persistence, concurrency
control, atomic compare-and-set or replay protection is implemented here.
Gate 10 will implement a durable LangGraph workflow, checkpointer and
trusted state transitions. AWAITING_APPROVAL, REJECTED and FAILED are
terminal in the Gate 05 transition table. No APPROVED, EXECUTING or
COMPLETED state exists.

## 14. Run the demonstration

~~~bash
python scripts/validation/gate05_check.py demo
~~~

Expected shape (identifiers and model digests vary per run; simulated
clock and fixture data are fixed):

~~~json
{
  "mode": "SYNTHETIC_OFFLINE",
  "stages": [
    "INTENT_VALIDATED",
    "DISCOVERED",
    "DESIGN_PROPOSED",
    "MODULE_SELECTED",
    "CONFIG_GENERATED",
    "PLAN_VALIDATED",
    "AWAITING_APPROVAL"
  ],
  "status": "AWAITING_APPROVAL",
  "plan_artifact_exists": false,
  "aws_called": false,
  "deployment_authorized": false,
  "evidence_integrity": "LOCAL_UNVERIFIED"
}
~~~

The actual CLI also prints request_id, trace_id and state_sha256.
Students should explain every transition and which future service
will replace its synthetic fixture with independently sourced data.

## 15. Negative testing exercises

### A. Change the public IP

~~~bash
python scripts/validation/gate05_check.py validate-intent \
  tests/fixtures/gate05/intent-invalid-public.json
echo $?
~~~

Expected rejection with SCHEMA_INVALID and exit 2.

### B. Inject authorization

Generate a modified payload from the approved synthetic fixture without
editing the committed source:

~~~bash
python -c 'import json; p=json.load(open("tests/fixtures/gate05/intent-valid.json")); p["approval"]=True; print(json.dumps(p))' | \
  python scripts/validation/gate05_check.py validate-intent -
echo $?
~~~

Expected rejection. Repeat with role, account_id, backend_key, request_id,
user_data inside parameters, a string "30" instead of an integer or a
duplicate JSON key. Reject rather than attempting to repair.

### C. Inspect the inventory tests

~~~bash
python -m unittest discover -s tests/security -p 'test_gate05*.py' -v
~~~

Demonstrate denial of cross-request and cross-region inventory,
incomplete discovery, stale/future timestamps, duplicate/dangling records,
wrong VPC subnet, public route classification, insecure group, unapproved
AMI owner, unsupported architecture and unavailable image.

### D. Inspect the workflow tests

Demonstrate that a syntactically acceptable plan summary containing a
replace action is rejected at the actual transition guard. Modify a
plan's module digest, substitute a requester, skip a transition, try
APPROVED or EXECUTING, and attempt to move beyond AWAITING_APPROVAL.

Explain why preventing such fields in a model is valuable, and why
this still cannot prevent a compromised Python process from bypassing
the validator and directly calling a cloud API. IAM, agentsh, Pipelock,
network enforcement and independent governance remain required.

## 16. JSON Schema contracts

Ten versioned validation schemas are checked in under docs/schemas/.
These are JSON Schema exports of the Pydantic models, suitable for
contract reviews and integration tooling. IntentProposal and EC2Design
are the only proposal shapes intended for future reasoning prompts.

~~~bash
python scripts/validation/gate05_check.py schemas
~~~

Expected 10 verified schemas. If you intentionally change a contract,
review compatibility, update the schema version/migration as appropriate,
regenerate and review the diffs:

~~~bash
python scripts/validation/gate05_check.py schemas --write
git diff -- docs/schemas
~~~

Do not regenerate only to hide unexpected drift. Pydantic custom
validators, cross-object digest binding, history, clock and trusted
context checks are not fully expressible in exported JSON Schema.
A JSON Schema validation pass cannot replace the Python boundary.
Any future Bedrock structured-output integration must verify the
approved model's supported schema subset and still validate locally.

## 17. Gate 05 acceptance

~~~bash
python scripts/validation/gate05_check.py check
~~~

Expected:

~~~json
{"status":"GATE05_OFFLINE_PASS","tests":59,"schemas":10,"demo":"AWAITING_APPROVAL","deployment_authorized":false}
~~~

| Criterion | Required evidence |
|---|---|
| Locked install succeeds | Python 3.12 and pinned dependency versions |
| Strict typed contracts | All positive and negative tests pass |
| JSON Schema stability | All 10 exported files match regeneration |
| Correlation | Identifiers produced by handler, all artifact references checked |
| Discovery fail-closed | Wrong-scope, incomplete and stale inputs rejected |
| Resource selection | Approved IDs and no unsafe observed attributes |
| Plan chain | Counts/digests bound; destructive action rejected |
| Workflow safety | Guard cannot skip to or progress beyond AWAITING_APPROVAL |
| Evidence honesty | Demo explicitly synthetic and LOCAL_UNVERIFIED |
| System boundary | No AWS calls, deployer access, Terraform execution or live plan |

The acceptance checker returns 0 only after the unit/security suite,
schema drift check and synthetic demonstration pass. It returns 1 on
test failure and 2 for rejected input/check validation errors.
Save only sanitized console results in your lab evidence. Never upload
real credentials, state, plans or unreviewed inventory.

Students must pass Gate 04 live acceptance independently before moving to
actual runtime discovery. Passing this offline gate establishes the data
contract, not live AWS authority or network isolation.

## 18. Interview demonstration

Ask the student to explain the difference between these answers:

- "The AI said the infrastructure is safe."
- "The system validated a typed intent, attached independent identity and
  target context, checked observed resource references, preserved the
  requested parameters, rejected unauthorized plan actions, and prevented
  workflow progression beyond the approval boundary."

After Gate 05, a student may truthfully say:

> I implemented and tested a strict schema and transition contract for a
> least-privilege agentic cloud infrastructure platform, including adversarial
> input rejection, correlation, stale-discovery detection and digest binding.
> My offline simulation terminated at AWAITING_APPROVAL; it did not authorize
> or execute deployment.

## 19. Boundaries and next gate

Gate 05's hashes, schema validation, fixture classifications and
in-process transition checks are not a production authorization,
authentication, signature, DLP, runtime isolation or durable workflow
system. Do not grant broader cloud IAM permissions on the basis of
these tests.

**Next — Gate 06: Bounded AWS Inventory / Discovery.** HEPHAESTUS will
use the authorized discovery role, collect normalized resource records
from the actual dev scope with pagination, classify topology/security
attributes, and produce a fresh InventorySnapshot with explicit
errors, coverage and relationship validation. Gate 07 will add the
model-backed intent and architecture reasoning. Gate 08 will introduce
the governed catalog. Gate 09 will produce a real Terraform plan; Gate 10
will implement LangGraph plan-only workflow orchestration.

The forge is ready. Now HEPHAESTUS needs to see its environment.
