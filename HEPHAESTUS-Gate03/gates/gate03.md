# Gate 03 — IAM and Identity Architecture

**Jira:** [HEPH-7](https://theowaf.atlassian.net/browse/HEPH-7) · Epic I — Autonomous Infrastructure Management · Human-operated IAM foundation

> Hephaestus builds. AEGIS protects. Identity is the first enforceable security boundary.
>
> Intelligence can propose infrastructure. It cannot grant itself authority to deploy it.

## 1. Mission

Build independently constrained AWS identities before introducing the HEPHAESTUS
runtime. Gate 02 established the network and state boundaries. Gate 03 establishes
who may cross those boundaries, which APIs they may call, and which objects they
may access.

By the end of the gate, the student will have provisioned five distinct IAM roles,
five customer-managed permissions boundaries, five inline identity policies and
one EC2 instance profile. The deployment role is deliberately quarantined.

**No EC2 instance, access key, Bedrock inference, IAM user, agent, workload change,
or autonomous apply is created/executed by Gate 03.** IAM changes themselves are
explicitly reviewed human-operated Terraform foundation changes.

Gate 01 and Gate 02 must be accepted first. Use only the independently approved
commercial AWS development sandbox, not production or another student's account.

## 2. Identity architecture

```mermaid
flowchart TB
    OP["Human bootstrap / foundation operator"]
    OP -->|"Reviewed Terraform plan / apply"| IAM["IAM foundation — separate state"]
    subgraph MG["Management VPC — Gate 04 runtime (not yet launched)"]
        EC2["EC2 instance profile<br/>heph-dev-runtime"]
        R["Runtime role<br/>bounded SSM + optional approved Bedrock model"]
        EC2 --> R
        R -->|"STS AssumeRole"| D["Discovery role"]
        R -->|"STS AssumeRole"| P["Planner role"]
    end
    D -->|"Regional Describe APIs"| API["AWS regional control-plane inventory"]
    P -->|"Regional Describe APIs"| API
    P -->|"Read workload state + exact lock lifecycle"| S3[("S3 state bucket")]
    REV["Approved independent reviewer identity"] -->|"STS AssumeRole"| V["Verifier role"]
    V -->|"Read-only inventory"| API
    R -. "DENIED" .-> X["Deployment role<br/>quarantined until Epic III"]
    P -. "DENIED" .-> X
    P -. "DENIED: overwrite state" .-> S3
```

After sealing, only the EC2 service can establish the runtime identity; only
that runtime role is trusted by discovery and planner. The verifier trusts one
explicit, same-account reviewer IAM role. Deployment trusts nobody and has a
deny-all permissions boundary and deny-all inline identity policy.

A temporary, expiring human test trust is permitted solely during this lab so
we can test actual discovery/planner sessions before Gate 04 launches EC2.
It is removed and verified before acceptance. It does not grant additional
API permissions to the assumed tool roles.

### 2.1 Principals

| Role | Trusted by | Approved purpose | Explicitly prohibited |
|---|---|---|---|
| Human operator (pre-existing) | Organization-approved identity chain | Build foundation, review plans, test IAM | Sharing credentials with agents |
| Runtime | EC2 service | Assume only discovery/planner; minimal SSM agent; optional one approved Bedrock model | Assume verifier/deployment/operator, IAM mutation, direct EC2/S3 writes |
| Discovery | Runtime (temporary human test trust during lab only) | Named EC2 Describe operations in approved region | Resource mutation, secrets, IAM administration, arbitrary STS |
| Planner | Runtime (temporary human test trust during lab only) | Regional inventory, approved state read, exact lock lifecycle | Run/terminate instances, write state, alter foundations, arbitrary STS, PassRole |
| Verifier | Exact pre-existing reviewer IAM role | Independent read-only regional inventory | State access, mutation, deployment assumption |
| Deployment | No principal | Reserved Epic III role, currently quarantined | All API permissions and every assumption |

In a classroom, one human may be authorized to operate the sandbox and review
it using separate role sessions. This is **not** evidence of independent human
separation of duties. Separate operator/reviewer roles and humans are the
enterprise target. Do not let runtime assume the reviewer.

### 2.2 IAM mental model

A trust policy answers **who may assume the role**. An identity policy answers
**which actions are granted**. A permissions boundary defines the **maximum
effective permissions** the IAM entity can receive from identity policies.
It does not grant permission by itself.

For identity-policy grants, effective permissions are bounded by the intersection
of the grants and the boundary; SCPs, resource policies and other applicable
policy types must also be considered. Resource-based grants directly to role
sessions can bypass implicit boundary denials. Therefore the Gate 03 boundaries
include explicit Deny fences, including unlisted actions, forbidden regions and
out-of-scope resources for allowed actions. Explicit Deny takes precedence.

```text
Request
  -> trust policy / existing authenticated session
  -> identity grant
  -> permissions boundary
  -> SCP and applicable resource policies
  -> AWS authorization result
```

This illustrates policy responsibilities rather than a literal sequential
AWS evaluation algorithm. STS GetCallerIdentity is an exceptional identity
operation: AWS allows caller identity retrieval even in some deny cases;
do not use it as a negative-access test.

## 3. State architecture

Gate 03 adds an independent Terraform root and state object; it does not alter
the bootstrap, management or workload-foundation root.

| State scope | Key/location | Owner |
|---|---|---|
| Bootstrap | Protected local state + independent backup | Human bootstrap |
| Management | dev/management/terraform.tfstate | Human foundation |
| Workload foundation | dev/workload-foundation/terraform.tfstate | Human foundation |
| Identity (new) | dev/identity/terraform.tfstate | Human IAM foundation |
| Future managed EC2 | dev/managed/ec2/terraform.tfstate | Future deployment worker; planner reads only |

Use the existing Gate 02 S3 bucket: `heph-dev-tfstate-ACCOUNT-REGION`, encryption,
versioning, public access block, TLS-only policy and native S3 lockfiles.

### 3.1 Planner S3 authorization contract

| Operation | Scope | Result |
|---|---|---|
| GetBucketLocation | Dedicated bucket | Allow |
| ListBucket | Dedicated bucket; exact listed prefixes only | Allow |
| GetObject | workload-foundation state | Allow |
| GetObject | managed/ec2 state | Allow |
| GetObject / PutObject / DeleteObject | managed/ec2 state's .tflock only | Allow |
| PutObject / DeleteObject | Any actual state object | Explicit Deny |
| GetObject | Management/identity/bootstrap or unrelated objects | Explicit Deny |
| GetObjectVersion / DeleteObjectVersion | Any object | Explicit Deny |
| ListBucket | Root, dev/ or other broad prefixes | Explicit Deny |
| Any S3 action | Other buckets, owner/account or region | Explicit Deny / not granted |

Exact keys:

```text
dev/workload-foundation/terraform.tfstate
dev/managed/ec2/terraform.tfstate
dev/managed/ec2/terraform.tfstate.tflock
```

The bounded ListBucket policy allows only those three path prefixes and the
reserved empty workspace prefix `heph-no-workspaces/`. At the managed EC2
planning gate, configure the S3 backend `workspace_key_prefix = "heph-no-workspaces"`
and keep the default workspace. This is a list-prefix restriction, not a grant
to create additional Terraform workspaces.

**Important:** ordinary Terraform S3 backend initialization/writing may need
PutObject on actual state. The isolated human operator will initialize a new
managed-state backend at the later planning gate before the planner uses it.
Gate 09 must test actual Terraform init/plan behavior with the read/lock-only
principal and fail closed if additional permissions are required. Never "fix"
an initialization error by giving the AI state-object write permissions.

The planner can overwrite/remove its designated lock object if compromised;
native Terraform locking is coordination, not an immutable security journal.
Gate 02 already verifies actual locking under the human operator. Gate 03
simulates the planner's lock-write authorization and **never writes a live
foundation or managed-state object during a negative authorization test**.
The actual restricted planner lock lifecycle must be tested once the managed
backend exists. Future deterministic runner, isolation and audit controls
must protect against lock abuse.

## 4. Repository changes

Merge the contents of HEPHAESTUS-Gate03.zip into the repository root without
overwriting existing Gate 01/02 files. This package introduces:

```text
HEPHAESTUS/
├── core/
│   └── identity.py
├── security/iam/
│   └── gate03_policy.py
├── infra/terraform/environments/dev/identity/
│   ├── .gitignore
│   ├── .terraform.lock.hcl
│   ├── backend.tf
│   ├── backend.hcl.example
│   ├── versions.tf
│   ├── main.tf
│   └── outputs.tf
├── scripts/validation/gate03_check.py
├── tests/unit/test_gate03.py
└── gates/
    ├── gate03.md
    └── gate03-testing.md
```

The new identity root is an implementation refinement to the architecture and
directory baseline. It deliberately owns all IAM foundation resources apart from
the two VPC roots. The policy compiler is deterministic Python standard library;
it is run only by the trusted operator, never by a reasoning agent. Operator
configuration and compiled IAM policies are local ignored files. The checker
recompiles the contract and compares the exact active IAM documents with it.

Terraform **1.14.8** and AWS provider **6.66.0** remain pinned from Gate 02.
Keep the reviewed dependency lockfile. Verify patched approved releases before
deployment if your organization's toolchain policy requires updates.

## 5. Operator preparation

All commands run from the HEPHAESTUS Git repository root.

```bash
source .venv/bin/activate
aws sso login --profile heph-dev    # if the profile uses IAM Identity Center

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
terraform version
```

The pre-existing operator must be an approved short-lived **IAM role session**.
A root identity, IAM user identity, alternate credential environment, wrong
account, unreviewed endpoint override or unapproved profile is not acceptable.
Review ~/.aws/config, credential processes and Terraform configuration against
Gate 02 guidance.

The operator needs approved lab permissions to manage the five IAM roles and
five boundary policies under /heph/dev/, their inline policies and runtime
instance profile, to read/review IAM and call iam:SimulatePrincipalPolicy,
to access/lock the identity state key, and to perform the Gate 02 read checks.
Do not grant permanent AdministratorAccess for the convenience of a gate.
The organization's security administrator remains responsible for the
bootstrap/operator permission set and its separation from runtime credentials.

### 5.1 Choose explicit reviewer and test principal ARNs

Ask the sandbox administrator for the exact IAM role ARN of the existing
reviewer and the authorized temporary test/operator role. These must be
pre-existing same-account roles outside the heph-dev role namespace.

For an IAM Identity Center role session, STS returns an assumed-role **session**
ARN; IAM role trust must reference the exact **IAM role ARN**, including its
path. The following read-only commands help reconcile the approved records:

```bash
aws sts get-caller-identity --profile "$AWS_PROFILE" --region "$HEPH_REGION"

aws iam get-role --profile "$AWS_PROFILE" --region "$HEPH_REGION" \
  --role-name REPLACE_WITH_ACTUAL_OPERATOR_ROLE_NAME \
  --query 'Role.Arn' --output text
```

Do not blindly trust an arbitrary name supplied by a model or derive a role ARN
by replacing "sts" with "iam". The current approved named profile must match
the exact configured test role. Confirm the approved records independently.

```bash
export HEPH_REVIEWER_ROLE_ARN='REPLACE_WITH_APPROVED_REVIEWER_IAM_ROLE_ARN'
export HEPH_TEST_ROLE_ARN='REPLACE_WITH_APPROVED_OPERATOR_IAM_ROLE_ARN'

python scripts/validation/gate03_check.py --prepare \
  --reviewer-role-arn "$HEPH_REVIEWER_ROLE_ARN" \
  --test-role-arn "$HEPH_TEST_ROLE_ARN"
```

Replace both placeholders. The command verifies STS, the Gate 02 bucket and
both foundation state objects, the exact approved IAM role ARNs, then creates:

- `infra/terraform/environments/dev/identity/gate03.generated.json`
- `infra/terraform/environments/dev/identity/backend.hcl`

It refuses to overwrite existing config. The optional test trust expires four
hours after generation; test sessions are requested for 900 seconds. There is
no broad account-root trust or wildcard Allow principal.

If organizational policy does not permit temporary human test trust, omit
`--test-role-arn`. The gate can build and audit sealed roles, but the instructor
must explicitly defer the live discovery/planner acceptance to Gate 04. Do not
claim the tests ran. No trust-seal apply is then required.

### 5.2 Optional Bedrock authorization

Gate 03 does not invoke models. If Gate 01 already established an approved
direct, in-region **foundation model ID**, include `--model-id "$APPROVED_MODEL_ID"`
in the one initial prepare command. The checker calls GetFoundationModel as
the operator and validates the exact model ARN and advertised ON_DEMAND
inference type. That metadata does not prove actual entitlement to invoke.

This adds only bedrock:InvokeModel and bedrock:InvokeModelWithResponseStream
for the exact model ARN and approved region. With no model ID, all Bedrock
invocation remains denied. Cross-region/application inference profiles require
explicit separate source and destination model ARN/region validation; they are
deliberately deferred to a reviewed Gate 04 policy change. Do not add
bedrock:* or wildcard model ARNs to make invocation work.

Runtime SSM permissions include UpdateInstanceInformation, DescribeAssociation,
ListAssociations and four ssmmessages channel operations only. They do not
include StartSession, SendCommand or Parameter Store reads. Gate 04 tests
modern SSM Agent connectivity and this deliberately narrow capability set.
If compatibility demands more operations, review specific actions rather than
attaching a blanket managed policy.

### 5.3 Local safety

```bash
ID=infra/terraform/environments/dev/identity

git check-ignore "$ID/gate03.generated.json"
git check-ignore "$ID/backend.hcl"
git check-ignore "$ID/create.tfplan"

python scripts/validation/gate03_check.py --config-check
python -m unittest discover -s tests/unit -p 'test_gate03.py' -v
```

Inspect generated config in a local trusted editor. It contains account/role
identifiers, policies and no AWS keys. Still keep it and saved plans locally
protected; never commit generated files or raw state. Keep the canonical
policy compiler in Git and review every change. Check the exact account,
region, names, trust, policy statements and backend key before plan and apply. Once initialized, the config checker also
compares Terraform’s cached S3 backend settings against the canonical key.

## 6. Provision the IAM foundation

```bash
terraform -chdir="$ID" init -input=false -lockfile=readonly -backend-config=backend.hcl
terraform -chdir="$ID" workspace show
terraform -chdir="$ID" fmt -check
terraform -chdir="$ID" validate

python scripts/validation/gate03_check.py --config-check
terraform -chdir="$ID" plan -input=false -lock-timeout=30s -out=create.tfplan
terraform -chdir="$ID" show create.tfplan
```

Expected for a fresh deployment: **16 managed resources to add; 0 to change;
0 to destroy** (five roles, five permissions boundary managed policies,
five inline identity policies, one instance profile). Confirm workspace
`default` and state key `dev/identity/terraform.tfstate`. Ensure no access
keys, IAM users, new operator credentials, EC2 instances, unrelated roles,
or unmanaged policy attachments appear. Every role and policy uses
`/heph/dev/`. IAM names are account-global: one Gate 03 environment per
sandbox account, not one per region.

Review the compiled policies rather than relying solely on a resource count.
The temporarily trusted test role must match the approved exact ARN and
expiry. The deployment role must have no Allow in its trust, grants or
boundary. If AWS rejects the deny-only quarantine trust or a policy syntax,
stop and review with the administrator; do not introduce real deployment
power just to make creation succeed.

Only after explicit human approval:

```bash
python scripts/validation/gate01_check.py
python scripts/validation/gate03_check.py --config-check
terraform -chdir="$ID" apply -input=false create.tfplan
terraform -chdir="$ID" output
```

Do not launch an EC2 instance or attach a HEPH runtime profile to an existing
instance yet. Wait for IAM eventual consistency before testing. A service
error, missing permission or a failed plan is not a reason to blindly retry
or bypass the boundary; reconcile actual state first.

## 7. Validation — prove both allowed and forbidden behavior

### 7.1 Structural tests (offline)

```bash
python -m unittest discover -s tests/unit -p 'test_gate03.py' -v
```

The tests exercise the restricted policy contract with and without a model,
role identity checks, explicit deny precedence in the tested subset,
missing context, trust sealing, policy size limits, tamper detection,
exclusive file creation and the dry-run-only mutation check. They are not
a general IAM implementation and do not validate the actual AWS service.

### 7.2 Live tool-role verification (temporary approved test trust)

```bash
python scripts/validation/gate03_check.py --live-test
```

This first audits active role trust, role path, per-role boundary default
version, inline grants, managed-policy attachments, instance profile
associations and the encrypted versioned identity state object. Then it
requests 15-minute discovery and planner role sessions, keeps credentials
only in subprocess environment memory, and confirms the actual STS identities.

| Test | Discovery | Planner |
|---|---|---|
| Describe both real Gate 02 VPCs | Allow | Allow |
| CreateVpc with --dry-run only | UnauthorizedOperation | UnauthorizedOperation |
| DescribeVpcs in another commercial region | Deny | Deny |
| Assume quarantined deployment role | AccessDenied | AccessDenied |
| HEAD the workload-foundation state (metadata only) | Deny | Allow |
| HEAD management / identity state (metadata only) | Not necessary | Deny |

Even if a boundary is incorrectly configured, the mutation test uses
`--dry-run` and never materializes a VPC. If it returns DryRunOperation
instead of UnauthorizedOperation, the authorization is too broad and the
checker fails. No actual state read bodies, state writes, IAM mutation,
model invocations, secret calls or workload changes occur in the live tests.
A failed STS connection, expired credentials, missing target, CLI syntax
error or generic network error does not pass a denial test.

### 7.3 Independent verifier

Using the previously authorized reviewer profile, not the runtime/profile
or a borrowed agent credential:

```bash
AWS_PROFILE=REPLACE_WITH_APPROVED_REVIEWER_PROFILE \
  python scripts/validation/gate03_check.py --live-verifier
```

Use the existing reviewer SSO login if necessary. The checker confirms the
reviewer's assumed-role identity, then assumes the separate verifier IAM role
and validates the same safe read/negative behavior, including denied state
access. It does not require reviewer IAM mutation or policy-simulation rights.
If the reviewer is the same human operator in a classroom environment, note
the limited independence in the evidence; enterprise review needs distinct
independent people/principals.

### 7.4 Seal temporary test trust

Do this immediately after completing temporary live tests. If you configured
test trust, merely letting the four-hour condition expire is not sufficient.

```bash
python scripts/validation/gate03_check.py --seal
python scripts/validation/gate03_check.py --config-check

terraform -chdir="$ID" plan -input=false -lock-timeout=30s -out=seal.tfplan
terraform -chdir="$ID" show seal.tfplan
```

Expected: only **two in-place trust-policy updates** (discovery and planner).
No creation, deletion, extra permissions, role replacement or changes to any
boundary. Seal changes the local compiled policy contract; cloud trust is
unchanged until apply.

```bash
python scripts/validation/gate01_check.py
python scripts/validation/gate03_check.py --config-check
terraform -chdir="$ID" apply -input=false seal.tfplan
```

Existing STS sessions generally survive trust policy changes until their
expiration. If audit evidence establishes that every test session was issued for 900 seconds,
wait until the last such session has expired. Otherwise, because the roles permit
up to 3,600 seconds, wait at least 60 minutes after confirmed trust removal or
obtain administrator-verified session revocation. Review other possible sessions
issued in the temporary trust window before claiming acceptance. Do not assume removing trust
instantly invalidates credentials already issued. If an expired test window
prevented successful tests, stop, seal, and arrange a new explicitly reviewed
test window rather than weakening the trust.

### 7.5 Sealed IAM acceptance checker

```bash
python scripts/validation/gate03_check.py
```

This requires the sealed config and exact active deployed IAM policies.
It then uses IAM SimulatePrincipalPolicy with explicit region/resource/prefix
context, comparing expected Allow/Deny decisions across the role matrix.

Representative tests:

| Principal | Request | Expected |
|---|---|---|
| Runtime | Assume discovery or planner | Allow |
| Runtime | Assume deployment, verifier or reviewer | Deny |
| Runtime | Attach role policy, PassRole, create VPC | Deny |
| Runtime | SSM control channel | Allow |
| Runtime | StartSession, GetParameter, state read | Deny |
| Runtime | Invoke unapproved model | Deny |
| Discovery / planner / verifier | RunInstances, TerminateInstances, GetSecretValue | Deny |
| Discovery / planner / verifier | DescribeVpcs outside approved region | Deny |
| Planner | List exact prefix, read managed/workload state | Allow |
| Planner | List broader prefix, read management/identity state | Deny |
| Planner | Put/Get/Delete managed exact lock as applicable | Allow |
| Planner | Put/Delete managed state, write foundation lock, delete object version | Deny |
| Deployment | RunInstances, write state, assume runtime | Deny |

It then attempts STS AssumeRole as the original operator against the three
sealed roles (discovery, planner and deployment) and requires real AccessDenied
responses. It never attempts a destructive live API operation. The simulator's
results are advisory: IAM simulation is not exhaustive and does not establish
organizational SCP, role trust, all resource policy, VPC endpoint, actual
credential-chain or service-specific behavior. Gate 04 must exercise the real
EC2 runtime identity and its permitted role assumptions, including rejection
of deployment assumption. Gate 09 tests Terraform's real restricted planner
backend behavior; Gate 17 implements independently authorized deployment.

If the simulator says a permitted action is denied because of an existing
organizational policy, treat that as evidence requiring security administrator
review. Do not modify organization policies just to obtain a passing lab.

### 7.6 Idempotence

```bash
terraform -chdir="$ID" plan -input=false -detailed-exitcode -lock-timeout=30s
```

Expected exit 0 (no changes). Exit 2 indicates drift, not permission to
auto-apply. Exit 1 indicates error. Also confirm Gate 02 baseline checks still
pass:

```bash
python scripts/validation/gate02_check.py
```

## 8. Teardown and recovery

The identity foundation has no EC2, NAT, endpoints or model runtime costs.
S3 state/version and request costs plus account-level auditing may still apply.
Do not tear it down while any later runtime/worker consumes the instance profile
or one of the roles. After Gate 03 you normally **retain** the identity root
and hand its protected outputs to Gate 04.

For a complete Gate 03-only sandbox decommission before Gate 04, after
authorized human review, verify no active instance profile consumers and no
active temporary sessions:

```bash
python scripts/validation/gate01_check.py
python scripts/validation/gate03_check.py --config-check

terraform -chdir="$ID" plan -destroy -input=false -lock-timeout=30s -out=teardown.tfplan
terraform -chdir="$ID" show teardown.tfplan
# Apply only after the human confirms every destruction is Gate 03 scoped:
terraform -chdir="$ID" apply -input=false teardown.tfplan
terraform -chdir="$ID" state list
```

Expect an empty identity root state list. Verify those five IAM role names and
five boundary policies no longer exist using administrator read APIs. Keep the
versioned S3 identity state and Gate 02 foundations according to retention policy.
Re-deploy with fresh reviewed plans if moving on. Do not delete the state bucket,
change other credentials, detach unknown policies or force-delete active profile
consumers. If an IAM resource has drifted/dependent attachments, reconcile under
an explicit administrator decision; do not force detach.

If a test role unexpectedly succeeds at an unauthorized operation, keep the
sanitized evidence, immediately stop tests, seal temporary trust, arrange
session revocation if appropriate, and notify the security administrator.
Do not use the unexpectedly obtained credentials. For session expiry, transport
errors, failed Terraform applies or denied reader permissions, identify the real
cause before adjusting a policy. AccessDenied is meaningful only when the
expected role, resource, context and reason are established.

## 9. Residual risks and next security controls

- EC2 Describe APIs often cannot be scoped to individual resource ARNs, so
  permitted reads include regional sandbox metadata beyond a specific VPC.
  Deterministic discovery filters the intended VPCs at Gate 06; filtering alone
  is not an IAM boundary. Use a dedicated account and scope further wherever
  AWS supports it.
- Permissions boundaries are administered by the human security authority, not
  immutable policies. Protect the operator, policy source, Terraform state,
  versions and IAM change audit trail.
- IAM constrains AWS API operations, not arbitrary commands, filesystem access,
  prompt injection, network exfiltration, credential misuse or execution
  sandboxing. Explicit execution and egress enforcement arrive in Epic II
  via agentsh and Pipelock. Do not claim those controls are deployed yet.
- Runtime-to-tool role assumption is a capability, not process isolation. The
  tool roles are bounded and cannot deploy; a separate and mediated credential
  delivery path, host containment and protected approval workflow are later
  security gates.
- SSM agent signaling is deliberately narrow but must be tested on the actual
  Gate 04 host. The model permission is disabled unless explicitly approved;
  cross-region inference, state artifact storage and future deployment rights
  are intentionally not granted by this package.

## 10. Definition of Done

- [ ] Gate 01/02 accepted and current Gate 02 live verification passes.
- [ ] Actual operator/test/reviewer IAM role ARNs independently approved.
- [ ] Identity Terraform root and protected remote state initialized using the
      same pinned provider and native S3 lockfile settings.
- [ ] Five roles, five boundaries, five inline policies and only the permitted
      runtime instance profile provisioned; no IAM access keys.
- [ ] Active trust/policy documents, boundaries and attachments independently verified.
- [ ] Live discovery/planner positive and negative tests recorded; reviewer tests
      completed (or explicit instructor-owned Gate 04 deferment where policy prevents).
- [ ] Temporary trust removed and verified; prior temporary sessions expired/revoked.
- [ ] Sealed IAM simulation suite and operator STS denial checks pass.
- [ ] No-op identity plan and final Gate 02 read-only check pass.
- [ ] Sanitized evidence recorded with tool versions, expected/observed results
      and known limitations; no secrets, temporary credentials, raw state or plans
      committed to Git or attached to Jira.
- [ ] Instructor reviews and accepts HEPH-7; no claim of runtime or deployment
      readiness before Gate 04 and the later deployment gate.

Record in the protected evidence store or ignored .heph/ directory as
appropriate. The Python script prints status only; it does not persist credentials
or auto-write Jira. The instructor, not the script, decides gate completion.

## 11. SpeechOPS and interview demonstration

Students should explain, without reading the code:

1. Why a trust policy and an identity policy solve different problems.
2. Why a permissions boundary does not itself grant permission, and why explicit
   Deny matters even when resource policies target a session.
3. Why the planner can write a lock but cannot overwrite Terraform state.
4. Why the deployment role exists before deployment authority does.
5. Why a legitimate model recommendation must never become authorization.
6. Why actual STS and dry-run negative tests are more persuasive than screenshots.
7. Why IAM alone cannot stop filesystem access, shell execution or exfiltration.
8. Why Gate 04 must test credential delivery and actual role assumption instead
   of simply proving that a role ARN exists.

Interview framing:

> I designed and implemented an autonomous AI infrastructure administration
> platform in which reasoning, discovery, planning, verification, and deployment
> authority are separated at the AWS identity layer. We verified the declared
> capability boundaries with policy simulation and safe live negative tests.
> The system could inspect its infrastructure but could not grant itself the
> authority to mutate it, write the Terraform state, or assume deployment authority.

That statement is earned **after** performing and passing the tests, not merely
by installing the Terraform module.

**Next:** Gate 04 — HEPHAESTUS Runtime ([HEPH-8](https://theowaf.atlassian.net/browse/HEPH-8)).
Launch the private management host with the restricted instance profile,
IMDSv2, controlled connectivity, SSM, pinned Python/Terraform, Bedrock and
explicit real-runtime capability tests. No deployer credential on the host.

## References

- [IAM permissions boundaries](https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies_boundaries.html)
- [AWS IAM evaluation logic](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_evaluation-logic_policy-eval-denyallow.html)
- [IAM policy simulator](https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies_testing-policies.html)
- [IAM role trust principals](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_elements_principal.html)
- [Terraform S3 backend](https://developer.hashicorp.com/terraform/language/backend/s3)
- [EC2 CreateVpc CLI and DryRun](https://docs.aws.amazon.com/cli/latest/reference/ec2/create-vpc.html)
- [Bedrock IAM authorization](https://docs.aws.amazon.com/bedrock/latest/userguide/security_iam_service-with-iam.html)
- [SSM managed instance permissions reference](https://docs.aws.amazon.com/aws-managed-policy/latest/reference/AmazonSSMManagedInstanceCore.html)
