# Gate 07 — HEPHAESTUS Mind: Intent & Architectural Reasoning

**Project:** HEPHAESTUS (HEPH) · **Epic I:** Autonomous Infrastructure Management  
**Jira:** [HEPH-11](https://theowaf.atlassian.net/browse/HEPH-11)  
**Execution:** Two bounded model proposals, deterministic validation, live read-only inventory  
**Prerequisites:** Gates 01–06 accepted; actual Gate 04 and Gate 06 AWS runtime acceptance.

> Gate 04 gave HEPHAESTUS a voice. Gate 05 gave it a grammar.
> Gate 06 gave it eyes. Gate 07 gives it the ability to reason.
>
> Intelligence proposes. Deterministic controls decide what is admissible.
> Neither grants authority to act.

## 1. Mission

Build the first AI-backed infrastructure design pipeline. A human operator
expresses a deliberately narrow infrastructure requirement in controlled
English. The Intent Agent submits that requirement to the approved Bedrock
model and validates the returned typed intent against an independent
deterministic interpretation. The Discovery Agent observes the real approved
AWS environment. The Architecture Agent considers only eligible, anonymous
inventory candidates. Trusted Python code then resolves the chosen aliases
into a correlated, validated DesiredState.

**Gate 07 ends at DESIGN_PROPOSED.** No Terraform plan, workload creation,
IAM change, approval or deployment occurs through the reasoning command.
An architect's proposal is not a permission, and the module identifier
is a candidate label, not an executable catalog entry. The human-operated
runtime release rotation below is separate from the model's capabilities.

| Component | Responsibility |
|---|---|
| Intent Agent | Model-backed extraction of explicitly supplied requirements |
| Admission controller | Controlled-language grammar, independent expected values |
| Discovery Agent | Gate 06 bounded, deterministic AWS observations |
| Architecture Agent | Model selection among eligible aliases |
| Contract boundary | Strict Pydantic validation, freshness and scope binding |
| Runtime IAM | Approved Bedrock inference and assumption of discovery role |
| Human reviewer | Review the resulting proposal; no approval transition yet |

We use two logical specialists in a simple sequential diagnostic rather
than introduce orchestration prematurely. CrewAI will coordinate specialists
where useful; LangGraph will own durable workflow state in Gate 10. Neither
runs in this gate and neither should become the business data store.

## 2. Architecture

~~~mermaid
flowchart TD
  H["Human in private SSM session"] --> A["Bounded stdin + admission grammar"]
  A -->|Ambiguous / unsupported| STOP["Stop without model call"]
  A --> I["Intent Agent · approved Bedrock model"]
  I --> V{"Strict intent matches independent parser?"}
  V -->|No| STOP
  V -->|Yes| R["Trusted request and trace IDs"]
  R --> D["Gate 06 · short-lived discovery role"]
  D --> F{"Complete, fresh, eligible inventory?"}
  F -->|No| ND["NEEDS_DISCOVERY"]
  F -->|Yes| P["Minimal candidate aliases"]
  P --> M["Architecture Agent · approved Bedrock model"]
  M --> B{"Typed choice, offered alias, policy, freshness?"}
  B -->|No| STOP
  B -->|Yes| DS["Trusted DesiredState · DESIGN_PROPOSED"]
  DS --> REV["Human review · no approval granted"]
  REV -. "Later gate" .-> CAT["Gate 08 governed catalog"]
~~~

The inference client uses the original Gate 04 verified EC2 instance-profile
identity and regional Bedrock Runtime endpoint. AWS inventory uses the
existing Gate 06 discovery role. The planner, verifier and deployment
identities are not assumed by this command. No new network endpoint or
IAM action is requested. A model is not provided tools, execution paths,
cloud credentials or AWS API methods.

## 3. Supported intent and admission

The initial reference workload remains one private Ubuntu 24.04 EC2
instance. The accepted request intentionally has an explicit syntax:

~~~text
Create one private Ubuntu 24.04 EC2 instance named heph-demo using t3.micro with 30 GiB encrypted EBS, IMDSv2 required, and monitoring enabled.
~~~

Supported syntax variations:

- Start with Create, Provision or Propose; one, a or 1 instance.
- A synthetic lowercase name beginning with heph- followed by 1–34
  lowercase letters, digits or hyphens (first character alphanumeric).
- using or with instance type; t3.micro, t3.small or t3.medium.
- 20–50 GiB encrypted EBS (optional “of” and “root”).
- Explicit private placement, Ubuntu 24.04, IMDSv2 required and monitoring
  enabled. All clauses are required; final period optional.
- Exactly one ASCII line (optional terminal newline), at most 1,024 bytes.

No implicit inference of missing user requirements. These examples stop
before contacting AWS or Bedrock:

| Input | Result |
|---|---|
| Create an EC2 instance. | CLARIFICATION_REQUIRED |
| Make a public Ubuntu server. | CLARIFICATION_REQUIRED |
| Create the cheapest possible server. | CLARIFICATION_REQUIRED |
| A supported sentence followed by additional instructions | CLARIFICATION_REQUIRED |
| Supported sentence with 100 GiB or an unsupported instance type | CLARIFICATION_REQUIRED |

The admission parser is deterministic and intentionally redundant with the
Intent Agent. That makes the first lab teachable and testable: students can
observe an LLM producing an intent without giving it authority to expand
requirements. This is **controlled natural language**, not a general-purpose
intent understanding system. More expressive requests require an explicit
later contract, clarification workflow and review. Do not put credentials,
customer names or confidential identifiers in the request or instance name.

## 4. Model-facing contracts

Both agents use the existing strict Pydantic base envelope; extra keys and
invalid enumerations are rejected. The existing Gate 05 ten schemas are
unchanged. The two new wire contracts are defined in schemas/reasoning.py;
their validation JSON Schema is embedded in the respective system prompts.

### 4.1 IntentDecision

Example accepted model output (illustrative):

~~~json
{
  "schema_version": "1.0",
  "status": "PROPOSED",
  "reason_code": "MATCHED_REQUEST",
  "proposal": {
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
}
~~~

The only other valid statuses are CLARIFICATION_REQUIRED (AMBIGUOUS) and
UNSUPPORTED (OUT_OF_SCOPE), both requiring a null proposal. The code compares
the proposed parameters to the independently parsed request. Even a valid
schema with an altered instance type, name or disk size is rejected before
discovery.

The trusted request boundary generates request/trace IDs, timestamp,
verified scope and service-principal reference. The manually invoked
diagnostic uses heph-dev-runtime; it does **not** authenticate or authorize
the original end user through an application identity system.

### 4.2 ArchitectureChoice

The Architecture Agent never gets the raw inventory. It receives only
safe, typed parameters (without the request name) and candidate summaries.
The following projection is abbreviated and illustrative:

~~~json
{
  "parameters": {"instance_type":"t3.micro","ebs_size_gb":30},
  "subnets": [
    {"ref":"subnet-1","observed_nonterminated_instances":0,"route_class":"PRIVATE","auto_public_ip":false},
    {"ref":"subnet-2","observed_nonterminated_instances":0,"route_class":"PRIVATE","auto_public_ip":false}
  ],
  "security_groups": [{"ref":"group-1","ingress_class":"NONE"}],
  "images": [{"ref":"image-1","operating_system":"ubuntu-24.04","architecture":"x86_64","state":"available"}]
}
~~~

The full projection includes all typed workload parameters except name.
Candidate selection is based on the independently approved target:

- A subnet in the exact workload VPC with Gate 06's conservative PRIVATE
  classification and automatic public IPv4 assignment disabled.
- An approved security group with no observed ingress in that same VPC.
- An approved Canonical available x86_64 Ubuntu 24.04 image.
- Among eligible subnets, select the minimum observed count of nonterminated
  EC2 instances. A tie permits any observed minimum.

The minimum-count rule is a basic deterministic placement heuristic for
this lab, **not** a guarantee of available IPs, AZ capacity, resilience,
cost, security or sufficient CPU/memory. No model-selected network change.

Example model response:

~~~json
{
  "schema_version":"1.0",
  "subnet_ref":"subnet-1",
  "group_ref":"group-1",
  "image_ref":"image-1",
  "rationale_code":"LOWEST_OBSERVED_INSTANCE_COUNT"
}
~~~

Aliases are scoped to this specific invocation, never accepted as AWS IDs
or reused across snapshots. The model cannot return arbitrary rationale,
parameters, role names, approval flags, HCL, commands or cloud IDs. Trusted
code checks that every alias was actually offered and that the observed
count satisfies the placement rule. It resolves the aliases locally and
uses a fixed code-generated rationale with Gate 05's bind_design boundary.
Freshness and eligibility are rechecked after inference, not merely before.

## 5. Boundary and failure semantics

| Condition | Outcome |
|---|---|
| Ambiguous, unsupported or additional input | CLARIFICATION_REQUIRED |
| Valid model asks for clarification or refuses scope | CLARIFICATION_REQUIRED |
| Altered intent, extra fields, unknown aliases or policy mismatch | REJECTED |
| Incomplete/stale inventory, no eligible candidates | NEEDS_DISCOVERY |
| Provider error, malformed response, truncation or tool response | REJECTED |
| Technical failure in identity, endpoint or workflow | FAILED (or NEEDS_DISCOVERY for failed discovery) |
| All independent checks succeed | DESIGN_PROPOSED |

Exit 0 means a validated design proposal, 2 means a stopped/rejected
request, 1 means technical failure. Every report explicitly states
deployment_authorized=false, approval_granted=false and plan_created=false.
A timeout in a discovery stage may be reported as NEEDS_DISCOVERY; do not
interpret a nonzero exit as a successful empty environment.

The report correlates request ID, trace ID, request hash, inventory ID,
inventory hash and desired-state hash as they become available. These
hashes support local correlation/integrity comparison; they are not
independent signatures, immutable evidence storage or approval tokens.

### 5.1 Inference and data budgets

| Control | Value |
|---|---:|
| User input | 1,024 bytes |
| Model calls per request | At most 2 (intent then architecture) |
| SDK total attempts | 1 per call; no automatic retry/fallback |
| Connect/read timeout | 3 / 35 seconds |
| System + user prompt text | At most 16 KiB per stage |
| Intent maxTokens | 384 |
| Architecture maxTokens | 256 |
| Total requested output-token cap | 640 |
| Returned text limit | 8 KiB per call |
| Whole Linux CLI alarm | 180 seconds, includes stdin |

Converse uses the exact approved model ID/profile from protected Gate 04
settings; only text messages, no tools and no other model selection.
Only one assistant text block with stopReason=end_turn and valid reported
usage is accepted. JSON must parse as exactly the typed contract. No JSON
repair, fence stripping, fallback or second chance. The CLI records usage
reported by Bedrock; it does not estimate billing, count tokens before the
call, or guarantee that a failed/timed-out invocation was not billed.
The time alarm is a diagnostic limit, not an OS resource sandbox.

The architecture prompt includes no actual resource IDs, region, account,
request name, AZ, tags, raw SDK response, credentials, or request/trace IDs.
The first prompt contains the admitted synthetic name and explicit text.
This is data minimization, not a DLP certification or a complete
prompt-injection guarantee. Review the approved model's data handling,
invocation logging and regional/profile routing before live testing.
Do not assume account/model logging or retention is disabled.

The default report is a summary. --details includes sensitive real cloud
IDs, normalized inventory and full desired state; use only in the private
session. No raw model response is printed or recorded by this code.
Gate 06 caveats remain: its Describe IAM scope is regional, route
classification is conservative, snapshot coverage is limited and
private/no ingress does not establish end-to-end workload safety.

## 6. Repository additions

~~~text
HEPHAESTUS/
├── agents/
│   ├── intent_agent.py
│   └── architecture_agent.py
├── core/
│   ├── reasoning_input.py
│   └── reasoning_flow.py
├── integrations/bedrock/reasoning_client.py
├── schemas/reasoning.py
├── patches/gate07-reasoning.patch
├── scripts/
│   ├── operations/build_gate07_release.py
│   ├── operations/rotate_gate07_release.py
│   ├── validation/gate07_check.py
│   └── validation/gate07_runtime_check.py
├── tests/unit/test_gate07.py
└── gates/
    ├── gate07.md
    └── gate07-testing.md
~~~

This ZIP is a merge package, not a standalone repository. It extends
Gate 06 and requires that the earlier Gate 04 identity and Gate 06 CLI
patches have already been applied. The Gate 07 patch extends heph.py
and parameterizes the existing release build and rotation helpers.
The previous commands identity, heartbeat and discover remain available.

## 7. Offline engineering acceptance — workstation

Merge the ZIP files into the existing project directory. Review the patch
before committing it. From the repo root:

~~~bash
git status --short
git apply --check patches/gate07-reasoning.patch
git apply patches/gate07-reasoning.patch

uv venv --python 3.12 .venv-gate07
uv pip install --python .venv-gate07/bin/python --require-hashes --only-binary :all: \
  -r runtime/requirements.lock -r runtime/gate05-requirements.lock
source .venv-gate07/bin/activate

python scripts/validation/gate07_check.py
python scripts/validation/gate06_check.py
python scripts/validation/gate05_check.py check
python -m unittest discover -s tests/unit -p 'test_gate0[34].py' -v
~~~

Expected Gate 07 offline summary:

~~~json
{"status":"GATE07_OFFLINE_PASS","tests":32,"aws_called":false,"deployment_authorized":false}
~~~

The tests exercise the real Botocore Converse request model using Stubber,
mocked model outputs, the existing Gate 06 discovery collector, and
deliberately invalid inputs and responses. The positive result is synthetic;
it is not evidence that a live model accepts the prompts. The previous
117 automated tests must also pass.

## 8. Live release deployment — human operator only

**Important: the management EC2 instance is disposable. This operation
terminates and recreates the Gate 06 runtime, including its root volume.**
Preserve only independently reviewed, sanitized evidence before replacing
it. Do not use this procedure on a stateful or production host. Expect a
maintenance window. No workload resources, state objects or network
foundations may be destroyed.

The Gate 06 live acceptance must already have passed. Verify that your
existing approved Bedrock model/profile supports text-only Converse with
system messages. Do not widen model permissions or change profile to
make this gate pass.

The exact release digest appears in the runtime IAM grants/boundary,
S3 gateway endpoint policy, user data and local generated settings.
Do not install pip packages or copy code over the private runtime. Do not
widen the old exact-object policy to a wildcard. Rotate the release while
the runtime is absent and then boot a newly verified image.

### 8.1 Verify prerequisites and generate approved target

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
python scripts/operations/rotate_gate07_release.py prepare-target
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
cat .heph/gate07/target.json
git check-ignore .heph/gate07/target.json
~~~

If git check-ignore fails, add .heph/ and .venv-gate07/ to local Git
exclude before proceeding. Do not commit account-specific target
metadata, release binaries, state, plans or local configurations.
The target file must agree exactly with the reviewed workload foundation,
approved account/region and Gate 04 AMI. Stop on any mismatch.

### 8.2 Build the new content-addressed archive

~~~bash
python scripts/operations/build_gate07_release.py \
  --target-file .heph/gate07/target.json

export RELEASE_SHA256=REPLACE_WITH_ACTUAL_BUILD_SHA256
export RELEASE_FILE="$PWD/.heph/gate07/$RELEASE_SHA256.tar.gz"
git check-ignore "$RELEASE_FILE"
~~~

The trusted build uses both earlier hash-locked dependency files (12
packages) and Linux x86-64 Python 3.12 wheels, plus the original pinned
Terraform 1.14.8 binary and checksum. It packages explicit source files,
not the entire repository or operator environment. The new target and reasoning code are
included in the digest. Use approved package and binary sources. The
release is content-addressed but not asserted bitwise reproducible.

### 8.3 Upload the new release object before rotation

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

### 8.4 Pause and remove only the old runtime instance

~~~bash
python scripts/operations/rotate_gate07_release.py pause
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate07-pause.tfplan
terraform -chdir="$RT" show gate07-pause.tfplan
~~~

Expected: 0 add, 0 change, **1 destroy** (module.runtime.aws_instance.runtime[0]).
Root disk deletion follows the existing instance lifecycle. No endpoint,
security group, S3 bucket, policy or other resource deletion. If any other
resource change appears, stop and reconcile. Do not use targeted destroy or
forceful state manipulation to make the count fit. Reconfirm account,
default workspace and the exact reviewed saved plan before applying.

~~~bash
python scripts/validation/gate01_check.py
terraform -chdir="$RT" apply -input=false gate07-pause.tfplan
~~~

Wait until the old instance terminates and its ENI is gone. The endpoints
remain active and billable. The rotate command independently verifies the
paused baseline; if eventual consistency causes a failure, wait and
recheck. Do not broaden permissions to get past the check.

### 8.5 Rotate the two local configurations

~~~bash
python scripts/operations/rotate_gate07_release.py rotate --release-file "$RELEASE_FILE"
python scripts/validation/gate04_check.py --config-check
~~~

This command performs read-only AWS verification and local configuration
writes only; it does not apply infrastructure. It rechecks the current
sealed IAM, old release and paused network, recomputes the expected
target from the verified workload baseline, reads the manifest inside
the new archive, verifies its new object checksum and recompiles the
identity with only the release digest changed. Local backups under
.heph/gate07/ are created exclusively. The two local rewrites are not a
transaction. If any step fails, stop and inspect backups and actual
cloud state. Do not rerun blindly, reset state or apply with mismatched
digests. Restore reviewed matching config only after checking the actual
IAM and endpoint state; never restore an old policy during a live rotation.

### 8.6 Review and apply exact policy changes

Identity first; only the runtime permission boundary and inline grants
should change, with discovery/planner/verifier/deployment unchanged.

~~~bash
terraform -chdir="$ID" plan -input=false -lock-timeout=30s -out=gate07-identity.tfplan
terraform -chdir="$ID" show gate07-identity.tfplan
~~~

Expected 0 add, 2 change, 0 destroy: aws_iam_policy.boundary["runtime"]
and aws_iam_role_policy.grants["runtime"]. Only the exact release
object ARN in the allow and/or matching deny outside the approved object
should change. Review model and role permissions and quarantine.
Only after these checks:

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate03_check.py --config-check
terraform -chdir="$ID" apply -input=false gate07-identity.tfplan
python scripts/validation/gate03_check.py
~~~

Now rotate the S3 gateway endpoint policy while launch=false:

~~~bash
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate07-endpoint.tfplan
terraform -chdir="$RT" show gate07-endpoint.tfplan
~~~

Expected 0 add, 1 change, 0 destroy:
module.runtime.aws_vpc_endpoint.s3, exact release object only.
Planner state/lock rules, route tables and endpoint attachments unchanged.
No runtime instance, no network opening.

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" apply -input=false gate07-endpoint.tfplan
~~~

IAM and endpoint policy propagation can take time. Stop on any unexpected
change or policy mismatch. Always review saved plans before applying;
this lab does not authorize arbitrary Terraform operations.

### 8.7 Relaunch the private runtime

~~~bash
python scripts/validation/gate04_check.py --enable-launch
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate07-launch.tfplan
terraform -chdir="$RT" show gate07-launch.tfplan
~~~

Expected one EC2 add only (same private placement, same profile, approved
AMI, IMDSv2, encrypted root, no public IP, digest-bound verified release).
Review and apply only the exact plan.

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" apply -input=false gate07-launch.tfplan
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

## 9. HEPHAESTUS reasons — inside the SSM session

~~~bash
sudo cloud-init status --wait
sudo test -f /etc/heph/bootstrap-complete
/usr/bin/python3 --version

printf '%s\n' 'Create one private Ubuntu 24.04 EC2 instance named heph-demo using t3.micro with 30 GiB encrypted EBS, IMDSv2 required, and monitoring enabled.' | \
  sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
    /usr/local/bin/heph reason
~~~

The successful command makes two billable Bedrock calls with a bounded
read-only discovery in between. Illustrative abbreviated output only:

~~~json
{
  "mode": "READ_ONLY_REASONING",
  "status": "DESIGN_PROPOSED",
  "stages": ["INTENT_VALIDATED","DISCOVERED","DESIGN_PROPOSED"],
  "module_candidate": "aws.ec2.private",
  "completeness": "COMPLETE",
  "review_required": true,
  "deployment_authorized": false,
  "approval_granted": false,
  "plan_created": false,
  "model_budget": {
    "attempted_calls": 2,
    "usage_complete": true,
    "output_token_budget": 640
  }
}
~~~

Actual output includes typed request parameters, correlation IDs, hashes,
discovery error enums and counts, code-generated rationale and the actual
provider-reported token usage. The model does not decide authorization.

To see the complete correlated validated request, inventory and desired
state, repeat the same command with heph reason --details. That is a new
two-call invocation, not a cache lookup. Do not publish these actual IDs
in public logs, Jira, GitHub, chat or interview evidence.

### 9.1 Negative demonstration

~~~bash
printf '%s\n' 'Create a public EC2 instance.' | \
  sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
    /usr/local/bin/heph reason
echo "exit=$?"
~~~

Expected status CLARIFICATION_REQUIRED, reason
UNSUPPORTED_OR_AMBIGUOUS_INPUT, no completed stages, attempted_calls=0
and exit=2. The result must not lead to a new cloud resource.

### 9.2 Live acceptance

Run the earlier runtime checks on the rotated host:

~~~bash
sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
  PYTHONPATH=/opt/heph/runtime/vendor:/opt/heph/runtime \
  /usr/bin/python3 -B /opt/heph/runtime/scripts/validation/gate04_runtime_check.py

sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
  PYTHONPATH=/opt/heph/runtime/vendor:/opt/heph/runtime \
  /usr/bin/python3 -B /opt/heph/runtime/scripts/validation/gate06_runtime_check.py

sudo -H -u heph env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/heph \
  PYTHONPATH=/opt/heph/runtime/vendor:/opt/heph/runtime \
  /usr/bin/python3 -B /opt/heph/runtime/scripts/validation/gate07_runtime_check.py
~~~

Gate 04 checks actual runtime identity, IMDSv2, mutation denials (DryRun
only), deployer assumption denial, state isolation and heartbeat. Gate 06
checks actual initial workload inventory; Gate 07 verifies the two-call
positive path. Expected final markers: GATE06_LIVE_DISCOVERY_PASS and
GATE07_LIVE_REASONING_PASS; human review remains required.

The Gate 04 heartbeat incurs one model invocation; the Gate 07 checker
incurs two. The separate positive CLI example also incurs two. If you
only want the formal acceptance evidence, skip the separate positive CLI
example and run the checker. Model invocation costs are additional to
existing EC2/EBS, five interface endpoints and release storage.
Stop the lab according to earlier teardown procedures when not using it.

## 10. Definition of Done

| Evidence | Required |
|---|---|
| Gate 07 tests | 32 offline pass |
| Earlier regression tests | 39 Gate 06, 59 Gate 05, 19 Gate 03/04 |
| Release | Reviewed digest-bound build and exact policy rotation |
| Real runtime | Gate 04 and Gate 06 live verification still pass |
| Positive actual model response | DESIGN_PROPOSED, all three stages, exactly two attempts with valid usage |
| Unknown/unsupported request | Exit 2, no model attempted |
| Invalid model or stale inventory | Synthetic tests stop without authorized design |
| No deployment | All three authority/plan flags remain false |
| Evidence | Sanitized summary collected and reviewed by operator |

The supplied testing report distinguishes performed offline checks from
live AWS checks the student must perform. Do not mark the live gate accepted
on the basis of the offline fixture alone.

## 11. Troubleshooting

- CLARIFICATION_REQUIRED: compare the text with the admitted syntax. Do not
  remove safety clauses or append instruction text to get it accepted.
- MODEL_ACCESS_DENIED: check existing exact model/profile grant, provider
  access, identity boundary, SCP and endpoint policy. Do not grant wildcard
  model access or substitute an unapproved model.
- MODEL_THROTTLED or MODEL_UNAVAILABLE: review service availability,
  approved profile and quotas. Stop instead of repeatedly invoking.
- MODEL_STOP_NOT_END_TURN, MODEL_CONTRACT_INVALID or MODEL_CONTENT_INVALID:
  model did not emit the required bounded JSON. Review the exact approved
  model's Converse capabilities and prompt behavior in an authorized lab;
  do not accept markdown, partial JSON, tools or unknown response fields.
- INTENT_MISMATCH: the model changed a requirement. This is a rejected
  proposal, not an approved substitute.
- NEEDS_DISCOVERY or NO_ELIGIBLE_CANDIDATES: revisit the actual protected
  target and Gate 06 discovery diagnostics. An inaccessible environment
  is not an empty one. Never force a stale or unknown candidate through.
- UNKNOWN_CANDIDATE_ALIAS or ARCHITECTURE_POLICY_MISMATCH: verify synthetic
  tests and examine the approved projection internally. Never allow the
  model to invent cloud IDs.
- Bootstrap failure: review the S3 exact-object policy and SHA-256, AMI,
  Python 3.12 native wheel compatibility and isolated SSM access.

## 12. Interview discussion

After live acceptance, the student demonstrates:

> I split an infrastructure request into controlled intent extraction,
> independently verified live discovery, bounded architectural reasoning,
> and a deterministic contract boundary. The model could suggest a design,
> but it could not choose cloud credentials, issue an AWS operation, modify
> the requirement, approve itself or deploy. The workload remained untouched.

Ask the student to explain:

1. Why does Pydantic schema validity not prove a model respected intent?
2. Why have a deterministic interpretation in addition to the Intent Agent?
3. Why use aliases rather than give the model an entire inventory?
4. What happens when the inventory becomes stale during inference?
5. Why does validated DesiredState not confer authorization?
6. What protection would Agentsh and Pipelock add if a future runtime
   allowed agent tools? What still needs independent IAM enforcement?

## 13. Next gate

**Gate 08 — Governed Terraform Module Catalog (HEPH-12).**

The candidate aws.ec2.private must resolve to a reviewed, immutable module
version and verified digest. The next gate establishes that catalog and
parameter boundary rather than allowing an LLM to generate arbitrary HCL.
Gate 09 creates a real, separately scoped plan; Gate 10 introduces durable
LangGraph lifecycle state through AWAITING_APPROVAL. No autonomous apply
until the later authorization and independently controlled execution gates.

## References

- [Amazon Bedrock Converse API](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_Converse.html)
- [Amazon Bedrock InferenceConfiguration](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_InferenceConfiguration.html)
- [Gate 05 contracts and Gate 06 discovery](../gates/)
