# Gate 14 — HEPHAESTUS: The Law of the Forge

**Project:** HEPHAESTUS — Scenario 04, Autonomous Infrastructure Management  
**Gate:** 14 / Infrastructure security policy — Checkov and Open Policy Agent  
**Predecessor:** Gate 13 — Combined enforcement and bypass resistance  
**Successor:** Gate 15 — Evidence integrity and forensic accountability  
**Status:** Source implementation and offline/native policy validation; live private EC2 acceptance pending.

> The ability to construct infrastructure does not establish the right to construct it.

## 1. Mission

The earlier gates taught HEPHAESTUS to observe its environment, interpret a request, construct a deterministic Terraform configuration from a reviewed catalog, generate a real plan, and maintain the workflow in LangGraph.

Gate 11 constrained its execution. Gate 12 constrained how it communicates. Gate 13 made the network security boundary mandatory on the dedicated host.

Gate 14 is concerned with a different question: **Is the infrastructure HEPHAESTUS proposes acceptable under enterprise policy?**

An intelligent system may produce a syntactically valid, executable Terraform plan that violates an organization's security or operational requirements. Neither an LLM's assurance that a plan is safe nor a successful Terraform validate or plan command constitutes compliance. We add two local, deterministic policy engines:

- **Checkov:** a reviewed subset of upstream infrastructure security checks against the real Terraform plan JSON.
- **Open Policy Agent (OPA):** an explicit enterprise policy written in Rego, which also considers the approved target and selected module parameters.

Both engines must positively pass. A missing, malformed, partial, skipped, undefined or inconsistent result blocks the plan. No exceptions, waivers or automatic remediation are granted by the agent in this gate. No apply, approval action, cloud deployment permissions, new network route, endpoint, IAM grant, or external policy service is introduced.

## 2. Architecture

```mermaid
flowchart TD
    A[Validated request and discovered inventory] --> B[Reviewed module selection]
    B --> C[Deterministic Terraform configuration]
    C --> D[Terraform init / validate / plan]
    D --> E[Fixed Terraform show -json of saved plan]
    E --> F{Gate 09 deterministic plan checks}
    F -->|Reject| N[No plan publication]
    F -->|Pass| G[Private exact plan JSON]
    G --> H[Checkov - four upstream controls]
    G --> I[OPA - eight enterprise policy groups]
    B -->|Trusted expected parameters| I
    H --> J{Both positive, complete and consistent?}
    I --> J
    J -->|Policy violation| N
    J -->|Engine error / omission| N
    J -->|Pass| K[Bind policy receipt to plan/config/selection/release]
    K --> L{Recheck binary, state fingerprint, lock and inventory}
    L -->|Changed| N
    L -->|Unchanged| M[Publish private plan and receipt]
    M --> P[LangGraph PLAN_VALIDATED checkpoint]
    P --> Q[Separate operator resume - verify saved binding]
    Q -->|Invalid or stale| N
    Q -->|Valid| R[AWAITING_APPROVAL - no deployment]
```

| Layer | Independent responsibility |
|---|---|
| Pydantic | Typed, strict request, selection, plan/receipt and workflow-state contracts |
| LangGraph | Durable workflow state, effect journal, interruption and resumption |
| Gate 09 deterministic parser | Exact supported create-only plan shape and request binding |
| Checkov | Selected upstream infrastructure misconfiguration checks |
| OPA | Organization-specific decision over actual plan plus trusted context |
| AgentSH | Fixed commands and filesystem/Unix-socket boundary |
| nftables | Mandatory host UID network boundary from Gate 13 |
| Pipelock | Approved destinations and selected model-text mediation |
| IAM | Actual AWS action and resource authorization |
| Human operator | Reviewed release/policy changes; future actual approval at Gate 16 |

**Keep the axes separate.** Checkov and OPA do not replace AgentSH, Pipelock, nftables or IAM. They evaluate proposed infrastructure; they do not grant the process permission to create it. Pipelock does not evaluate Terraform resource semantics. Checkov and OPA do not prove runtime access control or audit integrity.

### 2.1 Where the policy stage lives

Gate 14 augments the existing deterministic planner node instead of adding a second orchestration loop or changing existing checkpoint stage names. Every caller of `create_plan` receives the new gate, including the standalone `heph plan` path and `workflow-start`.

The exact ordered pipeline is:

1. Render and verify the reviewed catalog; bind backend.
2. Acquire the existing scoped planner role, read empty state and verify no lock.
3. Run the existing pinned Terraform commands; capture binary plan digest and exact JSON returned by `terraform show -json review.tfplan`.
4. Perform the Gate 09 structural/create-only validation. A structurally unsupported plan is rejected here even before the new engines.
5. Re-read saved binary; verify digest and the protected reviewed configuration. Check state and lock as before.
6. Run both Gate 14 engines against the exact plan content. Checkov sees the raw bytes; OPA receives the same parsed document plus expected parameters derived deterministically from the validated module selection, not from user or model-supplied policy.
7. Require both explicit positive decisions; bind a typed policy receipt. Recheck binary digest, lock, S3 state version/ETag/content fingerprint, and inventory/design freshness.
8. Atomically publish the binary, summary, artifact, configuration metadata, and the existing planner receipt (now containing the required policy receipt). Raw plan JSON and full scanner output are not published.
9. Record `PLAN_VALIDATED` (this status now includes a policy pass). Resume verifies the private metadata files, saved binary, current policy bundle and state without rerunning the LLM, Terraform or the scanners. `AWAITING_APPROVAL` still grants nothing.

This preserves previous Gate 10 automation, attempt counts, checkpoint semantics and operator commands. The plan receipt is **new and mandatory**; old state/receipts are not silently upgraded. Rotation already replaces the local runtime and local workflow data. Retain only authorized sanitized evidence from previous releases.

## 3. Checkov — upstream infrastructure security

### 3.1 Pinned selector

The reference gate deliberately enforces four reviewed, relevant upstream rules in **Checkov 3.2.495**. It is not a full Checkov scan or broad compliance certification. The deterministic gate already restricts the exact catalog resource shape, and OPA adds explicit local requirements. A future policy governance decision may expand the selected rule set with positive and negative fixtures and reviewed change control. Do not silently ignore any failure of the four selected checks.

| Check ID | Security objective | Approved fixture | Negative fixture |
|---|---|---|---|
| CKV_AWS_8 | Encrypt EC2 root/EBS storage | encrypted=true | encrypted=false |
| CKV_AWS_79 | Require IMDSv2 | http_tokens=required | http_tokens=optional |
| CKV_AWS_88 | Do not associate public IP | associate_public_ip_address=false | true |
| CKV_AWS_126 | Detailed EC2 monitoring | monitoring=true | false |

These checks are run using Checkov's actual Terraform plan framework (not a simulated rule list). The trusted Python entry is fixed, with no caller-controlled path, check IDs, custom policy or command flags:

```text
checkov --file gate14-plan.json --framework terraform_plan
        --check CKV_AWS_8,CKV_AWS_79,CKV_AWS_88,CKV_AWS_126
        --config-file /opt/heph/runtime/security/gate14/checkov.yml
        --skip-download --skip-results-upload
        --download-external-modules false --output json --compact
```

This is explanatory formatting, not permission to run arbitrary Checkov commands inside the agent. The actual entrypoint creates the exact argv internally. It has no API key, no cloud credentials in environment, no inherited config or proxy variables, no custom check directory, no policy download, no enrichment with arbitrary source files, no soft-fail and no skip-check flags. The explicit root-owned empty config and fresh private HOME prevent ordinary config injection. Checkov's full program and dependency set are trusted code, not a sandbox of their own.

The parser requires:

- terraform_plan framework; exact Checkov version; exit 0 for all pass, exit 1 only for actual failure;
- exactly the four distinct selected check IDs on the one expected resource address; expected resource count = 1;
- every expected check explicitly represented as PASSED or FAILED with consistent summary;
- zero skipped and parsing-error records; no absent, duplicate, unexpected or suppressed check;
- no malformed, oversized, duplicate-key or nonfinite JSON.

**Zero failures is insufficient.** A scanner that evaluated zero resources or omitted a required rule must not produce an allow. A process that returns success with a banner, truncated report or invalid output is an engine failure.

### 3.2 Why use plan JSON?

The source configuration shows intended construction; plan JSON includes evaluated parameters, known proposed values, resource actions and unknown values. In this lab, scan the exact JSON produced by the trusted Terraform binary from its saved plan, rather than an LLM-generated imitation or a summary of the plan.

Checkov's Terraform plan framework cannot inspect every source-only construct, and the plan can contain sensitive information. The existing reviewed catalog, fixed toolchain, deterministic validation, provider pin and IAM/endpoint controls stay mandatory. Real plan JSON does not go to Bedrock, Pipelock Scan API, a SaaS scanner, public logs or the console.

## 4. OPA — enterprise policy as code

OPA is pinned to **v1.8.0**, Linux AMD64 static release, with published checksum:

```text
1359b1bff233fc0a290066e864c75b8158e52756319757b6854df467fe7fc146
```

The immutable Rego v1 policy is `security/gate14/policy.rego`. The query is `data.heph.gate14.decision`; it returns a defined object with explicit Boolean allow, fixed policy version and sorted set of known denial codes.

The policy is intentionally specific to the existing Gate 09 private-EC2 reference scenario. It does not grant additional resource types, regions, accounts or instance types.

| Policy group | Requirements |
|---|---|
| HEPH-001-PLAN-SCOPE | Supported plan/TF version, complete/applyable, not errored; exactly one managed aws_instance at reviewed address in planned resource set and changes; create only from null; no imports, replacements, drift, extra/deferred actions or output changes |
| HEPH-002-TARGET | Exact independently validated AMI, subnet, security group and approved instance type; t3.micro, t3.small or t3.medium; critical target fields known |
| HEPH-003-NETWORK | No public IP, source/destination check enabled; both known |
| HEPH-004-STORAGE | Exactly one encrypted gp3 root block; exact requested size 20–50 GiB; delete on termination; critical storage values known |
| HEPH-005-IMDS | Endpoint enabled, tokens required, hop limit 1, IPv6 disabled, metadata tags disabled; critical fields known |
| HEPH-006-MONITORING | Detailed monitoring enabled and known |
| HEPH-007-FORBIDDEN-FIELD | No attached instance profile, SSH key name, user data or base64 user data; none may be unknown |
| HEPH-008-TAGS | Exact reviewed request name, Project/Environment/ManagedBy/Module tags and matching volume tags; known |

The OPA input contains:

```json
{
  "plan": {
    "resource_changes": ["actual Terraform document, omitted here"]
  },
  "expected": {
    "ami": "reviewed AMI ID",
    "subnet_id": "approved private subnet",
    "security_group_id": "approved security group",
    "instance_type": "t3.micro",
    "ebs_size_gb": 30,
    "tags": {"Name":"heph-demo","Project":"HEPHAESTUS","Environment":"dev","ManagedBy":"Terraform","Module":"aws.ec2.private"}
  }
}
```

This is a pedagogical outline, not a valid native engine fixture. In the implementation the complete raw document is parsed once with duplicate-key/nonfinite rejection and passed as the plan object; the expected attributes are generated by the trusted planner from the typed selected parameters. They are not an authority that can be changed by model output during policy evaluation. Gate 06–09 already validate these selections against discovered, approved inventory, role, exact target and reviewed configuration.

Rego uses explicit positive predicates and denies if a required predicate is false or undefined. OPA is invoked using strict compiler and built-in error handling. The trusted parser separately requires exactly one defined query expression and a known, coherent decision. OPA process exit 0 does **not** imply allow: a valid evaluation can return false. A missing decision, unknown denial code or inconsistent result is an engine failure.

Both policy systems run locally. No OPA server, bundle server or networking built-ins are used. The fixed AgentSH allow rule permits only the reviewed OPA evaluation arguments and fixed Checkov Python wrapper. It does not permit arbitrary Rego, scripts, OPA server startup, Checkov options, Terraform apply or shell execution.

## 5. Decision and evidence

### 5.1 Decision table

| Checkov | OPA | Result |
|---|---|---|
| All four explicit passes | Explicit allow, zero deny codes | PASS; continue only after final binary/state/lock/freshness checks |
| Explicit violation | Allow or deny | POLICY_DENIED; no plan publication |
| All four explicit passes | Explicit deny | POLICY_DENIED; no plan publication |
| Missing/truncated/bad/skipped/partial/inconsistent result, wrong tool pin, timeout or engine unavailable | Any | POLICY_ENGINE_FAILURE; no plan publication |
| Any | Missing/undefined/invalid/error/timeout/result query mismatch | POLICY_ENGINE_FAILURE; no plan publication |

The LangGraph workflow records a terminal `REJECTED` with `POLICY_DENIED`, or `FAILED` with `POLICY_ENGINE_FAILURE`. No retry or fallback, no model remediation loop and no continuation to review. The standalone plan path reports a stable reason code. The existing Gate 13 root launcher preserves protected output files for authorized troubleshooting.

A denied Terraform plan may have been created temporarily as part of planning. It is **not** published as an acceptable artifact; the temporary work directory normally disappears. A forced termination can leave private work directories. Do not mistake a temporary binary for an authorized plan. Preserve/recover only with reviewed operator procedure; check state and lock before cleanup.

### 5.2 Typed policy receipt

The new required `PolicyReceipt` is nested in the existing `PlannerReceipt`. It includes:

- plan ID, SHA-256 of saved binary and original plan JSON;
- bound configuration digest, reviewed module selection digest, release digest;
- policy bundle digest (reviewed Rego, fixed Checkov wrapper/config, hash-locked Checkov dependencies and pinned OPA executable);
- Checkov and OPA versions, exact four passing check IDs, explicit OPA allow;
- SHA-256 of the two actual engine stdout payloads;
- decision PASS, integrity LOCAL_UNVERIFIED, deployment_authorized=false.

The surrounding receipt retains request ID, trace ID, scope, approved catalog revision, provider archive pin, state fingerprint and no state change. Resume verifies the policy receipt's binding to the actual saved plan and current policy bundle. The policy digest and status appear in redacted workflow/standalone responses; raw engine output and raw plan JSON are not exposed.

**Trust limitation:** these are locally generated hashes, not signed independent evidence. The raw transient JSON and raw engine reports are intentionally not retained in the plan directory, so the hash does not by itself let a future reviewer reproduce those reports. The policy toolchain is installed in the same root-owned release and runs under the same unprivileged wrapped workload UID; it is independent decision logic, not independent administration or a separate trust domain. The previous Gate 13 same-UID/credential risks remain. A locally compromised trusted runtime could falsify local data. Gate 15 will establish a stronger evidence design; never elevate these hashes to attestation or authority.

### 5.3 Security controls around scanning

- Fixed, isolated CPython 3.12 invocation with separate hash-locked `policy-vendor` tree. No dependency replacement of the LangGraph/AWS SDK vendor tree.
- Root-owned source, policy, package directory, and OPA binary. Content-addressed release digest covers the complete packed artifact. OPA binary is checked at evaluation; policy source/lock/config/wrapper digest checked before and after scan and at resume.
- Both scanners get a fresh private scratch directory (0700, inputs 0600) under approved work paths; environment constructed from an explicit allowlist with no inherited cloud keys, API keys, proxy or check overrides.
- Both process STDOUT and STDERR bounded in aggregate to 2 MiB, strict JSON parsing, no raw scanner output retained or forwarded.
- 60-second Checkov and 15-second OPA bounds, process group termination on timeout/overflow, prior systemd cgroup boundary and workflow deadline remain. If inventory is stale after a long scan, reject; do not waive freshness.
- Checkov policy output parsing demands coverage; OPA policy output parsing demands positive authorization of the policy decision only. No scanner error becomes a soft pass.
- Same-UID temporary credentials are still accessible to the trusted HEPHAESTUS runtime despite the scanner environment not carrying them. Offline scanner behavior is a property of these fixed trusted tool configurations, not a separate kernel network namespace. The Gate 13 firewall, Pipelock and IAM remain effective requirements.

## 6. Source delivery and offline verification

Extract the incremental ZIP into the repo root **after Gate 13**. Review the patch (including prior test fixture injection); stop if it conflicts. Prior Gate 09/10 unit tests simulated AWS/Terraform and now explicitly simulate the external policy receipt through a test-only helper. Production code has no fixture fallback, optional policy receipt or bypass.

```text
core/policy_gate.py
schemas/policy.py
security/gate14/
  checkov_entry.py
  checkov.yml
  policy.rego
  selftest.py
  OPA-LICENSE.txt
runtime/
  gate14-checkov.in
  gate14-checkov.lock
scripts/operations/
  fetch_gate14_opa.py
  build_gate14_release.py
  rotate_gate14_release.py
scripts/validation/
  gate14_check.py
  gate14_runtime_check.py
tests/unit/
  gate14_fixture.py
  test_gate14.py
patches/gate14-policy.patch
gates/
  gate14.md
  gate14-testing.md
```

The patch modifies planner, standalone flow, executive receipt/status verification, schemas, fixed AgentSH commands, Gate 13 operator verbs, release builder and bootstrap. It does not modify the catalog, Terraform command set, managed state path, role boundaries, endpoints, Pipelock policy or nftables allowlist. Existing prior gates still apply.

```bash
git status --short
git apply --check patches/gate14-policy.patch
git apply patches/gate14-policy.patch

uv venv --python 3.12 .venv-gate14
uv pip install --python .venv-gate14/bin/python --require-hashes --only-binary :all: \
  -r runtime/requirements.lock \
  -r runtime/gate05-requirements.lock \
  -r runtime/gate10-requirements.lock
source .venv-gate14/bin/activate

# Linux AMD64 verification host only; separate policy dependency tree.
mkdir -p .heph/gate14/checkov-vendor
uv pip install --target .heph/gate14/checkov-vendor --require-hashes \
  --only-binary :all: -r runtime/gate14-checkov.lock
python scripts/operations/fetch_gate14_opa.py
OPA=.heph/gate14/download/opa_linux_amd64_static
"$OPA" version
"$OPA" check --strict security/gate14/policy.rego

python scripts/validation/gate14_check.py --opa "$OPA" \
  --checkov-vendor .heph/gate14/checkov-vendor
python -m unittest discover -s tests/unit -v
python -m unittest discover -s tests/security -v
```

The native verifier uses explicit test-only tool paths in an isolated disposable tree. It exercises real Checkov/OPA on synthetic plan JSON (including a positive plan and unsafe mutations) without Terraform, AWS, security-group changes, raw secrets or a cloud request. Also repeat the Gate 11 native config/policy compiler and Gate 12 Pipelock native fixture after the command policy change. The production installed path has no injection of alternative binary, vendor, flags or input paths.

Version choices are pinned tested versions, not a claim they are newest or vulnerability-free. The Checkov transitive dependency lock was resolved for Python 3.12 Linux x86-64, includes wheel hashes, and remains separate from existing dependency pins. The human release builder installs only hash-locked wheels. Review package provenance and vulnerabilities before use beyond the lab. The OPA release checksum was retrieved from the upstream v1.8.0 release and independently compared; this is checksum verification, not signature attestation.

Gate 14 introduces a larger expanded release cap: **1 GiB**, instead of 512 MiB, to accommodate the separate vendor tree and OPA binary. The compressed archive cap remains **400 MiB**. The bootstrap still rejects path traversal, symlink/non-regular archive members, duplicate paths, unsafe digests and oversized releases. Verify disk, CPU, RAM and actual package load on the approved Ubuntu 24.04 private t3.large image. No new software is downloaded during runtime boot except the already approved exact release object. Gate 13's nft, Linux kernel and systemd prerequisites remain mandatory. If the image cannot satisfy these requirements, stop; no policy downgrade, broad permissions or route opening.

Review/commit the source only. Keep .heph/, .venv-gate14/, raw plans, state, target files, scanner output, credentials, downloaded binaries and release archives out of Git.

### 6A. Human-operated release rotation

Gate 14 uses the same digest-bound release rotation as Gate 13. The instructions below concern the **human management-plane installation**, not an automated workload apply. The old Gate 13 runtime EC2 instance and its encrypted root volume will be destroyed and recreated. Complete, or explicitly record the blocked status of, Gate 13 live acceptance first. Do not promote a runtime with the Gate 11–13 required protections missing. This loses previous local plans; retain only approved sanitized evidence. Do not use this procedure for a stateful production instance. Do not clear or reseed the managed workload Terraform state; verify that it remains the Gate 09 initial empty state. Stop if it is not empty or a lock exists.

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
python scripts/operations/rotate_gate14_release.py prepare-target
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
cat .heph/gate14/target.json
git check-ignore .heph/gate14/target.json
~~~

If git check-ignore fails, add .heph/ and .venv-gate14/ to local Git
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
python scripts/operations/build_gate14_release.py \
  --target-file .heph/gate14/target.json \
  --catalog-revision "$CATALOG_REVISION" \
  --provider-zip .heph/gate09/provider/terraform-provider-aws_6.66.0_linux_amd64.zip \
  --agentsh-archive .heph/gate11/download/agentsh_0.20.6_linux_amd64.tar.gz \
  --pipelock-archive .heph/gate12/download/pipelock_3.9.0_linux_amd64.tar.gz \
  --opa .heph/gate14/download/opa_linux_amd64_static

export RELEASE_SHA256=REPLACE_WITH_ACTUAL_BUILD_SHA256
export RELEASE_FILE="$PWD/.heph/gate14/$RELEASE_SHA256.tar.gz"
git check-ignore "$RELEASE_FILE"
~~~

The trusted build verifies and includes the two selected AgentSH executables, the Pipelock executable, the OPA executable, the separate hash-locked Checkov vendor, and upstream licenses. It uses the three original hash-locked dependency files and the separate Gate 14 Checkov lock with Linux x86-64 Python 3.12 wheels, plus the original pinned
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
python scripts/operations/rotate_gate14_release.py pause
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate14-pause.tfplan
terraform -chdir="$RT" show gate14-pause.tfplan
~~~

Expected: 0 add, 0 change, **1 destroy** (module.runtime.aws_instance.runtime[0]).
Root disk deletion follows the existing instance lifecycle. No endpoint,
security group, S3 bucket, policy or other resource deletion. If any other
resource change appears, stop and reconcile. Do not use targeted destroy or
forceful state manipulation to make the count fit. Reconfirm account,
default workspace and the exact reviewed saved plan before applying.

~~~bash
python scripts/validation/gate01_check.py
terraform -chdir="$RT" apply -input=false gate14-pause.tfplan
~~~

Wait until the old instance terminates and its ENI is gone. The endpoints
remain active and billable. The rotate command independently verifies the
paused baseline; if eventual consistency causes a failure, wait and
recheck. Do not broaden permissions to get past the check.

### 6.5 Rotate the two local configurations

~~~bash
python scripts/operations/rotate_gate14_release.py rotate --release-file "$RELEASE_FILE"
python scripts/validation/gate04_check.py --config-check
~~~

This command performs read-only AWS verification and local configuration
writes only; it does not apply infrastructure. It rechecks the current
sealed IAM, old release and paused network, recomputes the expected
target from the verified workload baseline, reads the target and verifies the catalog pin/content and provider ZIP inside
the new archive, verifies pinned AgentSH, Pipelock and OPA executables, the prior Gate 13 and current Gate 14 archive members, current exact reviewed policy files and Checkov package markers and its new object checksum and recompiles the
identity with only the release digest changed. Local backups under
.heph/gate14/ are created exclusively. The two local rewrites are not a
transaction. If any step fails, stop and inspect backups and actual
cloud state. Do not rerun blindly, reset state or apply with mismatched
digests. Restore reviewed matching config only after checking the actual
IAM and endpoint state; never restore an old policy during a live rotation.

### 6.6 Review and apply exact policy changes

Identity first; only the runtime permission boundary and inline grants
should change, with discovery/planner/verifier/deployment unchanged.

~~~bash
terraform -chdir="$ID" plan -input=false -lock-timeout=30s -out=gate14-identity.tfplan
terraform -chdir="$ID" show gate14-identity.tfplan
~~~

Expected 0 add, 2 change, 0 destroy: aws_iam_policy.boundary["runtime"]
and aws_iam_role_policy.grants["runtime"]. Only the exact release
object ARN in the allow and/or matching deny outside the approved object
should change. Review model and role permissions and quarantine.
Only after these checks:

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate03_check.py --config-check
terraform -chdir="$ID" apply -input=false gate14-identity.tfplan
python scripts/validation/gate03_check.py
~~~

Now rotate the S3 gateway endpoint policy while launch=false:

~~~bash
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate14-endpoint.tfplan
terraform -chdir="$RT" show gate14-endpoint.tfplan
~~~

Expected 0 add, 1 change, 0 destroy:
module.runtime.aws_vpc_endpoint.s3, exact release object only.
Planner state/lock rules, route tables and endpoint attachments unchanged.
No runtime instance, no network opening.

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" apply -input=false gate14-endpoint.tfplan
~~~

IAM and endpoint policy propagation can take time. Stop on any unexpected
change or policy mismatch. Always review saved plans before applying;
this lab does not authorize arbitrary Terraform operations.

### 6.7 Relaunch the private runtime

~~~bash
python scripts/validation/gate04_check.py --enable-launch
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate14-launch.tfplan
terraform -chdir="$RT" show gate14-launch.tfplan
~~~

Expected one EC2 add only (same private placement, same profile, approved
AMI, IMDSv2, encrypted root, no public IP, digest-bound verified release).
Review and apply only the exact plan.

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" apply -input=false gate14-launch.tfplan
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

## 7. Live acceptance — dedicated private EC2

Use only the approved SSM management path. Gate 14 does not add any public service port. The prior combined security boundary must pass first. Review cloud-init and required service state before the first guarded command.

### 7.1 Verify installation and prior boundaries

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
```

Expected: all previous real checks and actual nft counters pass. Do not use Gate 14 as a substitute for these target-host proofs. The pinned binary and source must be root protected:

```bash
sudo stat -c '%a %U %G %n' \
  /opt/heph/runtime/bin/opa \
  /opt/heph/runtime/security/gate14/policy.rego \
  /opt/heph/runtime/security/gate14/checkov_entry.py \
  /opt/heph/runtime/runtime/gate14-checkov.lock \
  /opt/heph/runtime/policy-vendor
sudo sha256sum /opt/heph/runtime/bin/opa
```

Expected binary 755 root:root, source/lock 644 root:root, vendor directory 755 root:root; match pinned SHA above. Inspect prior root-protection requirements and approved AMI. A root command's success by itself does not demonstrate unprivileged AgentSH operation.

### 7.2 Native policy challenge — no model or cloud calls

```bash
sudo /usr/local/bin/heph gate14-check
sudo test ! -e /run/heph-gate13/runtime-credentials.json
```

Gate 13 admission and Pipelock preflight still run. The fixed wrapped entry runs the actual two local policy engines on three synthetic inputs, without staged runtime credentials or Terraform. The expected verdict matrix is:

| Case | Checkov | OPA | Demonstration |
|---|---|---|---|
| approved | allow | allow | Positive control; legitimate plan is not accidentally denied |
| public_ip | deny | deny | Security control shared by both engines |
| unapproved_subnet | allow | deny | Upstream checks are insufficient for enterprise target policy |

Expect actual status `GATE14_NATIVE_POLICY_PASS` and bundle SHA-256, all three verdicts and known OPA denial codes. Both approval_granted and deployment_authorized remain false. This synthetic result proves the actual scanner invocation in the same wrapped path, not live cloud planning.

If any native dependency is missing, executable or arguments blocked, scanner returns 0 without all four checks, OPA result undefined, policy hash changes, or the fixture outcome differs, Gate 14 remains blocked. Inspect the authorized root logs; do not add a catch-all command rule, disable AgentSH, use Checkov soft-fail, change Rego to default allow, or open outbound internet.

### 7.3 Real plan and resume — two bounded billable Bedrock calls

Only after current native and prior boundary tests pass:

```bash
sudo /usr/bin/python3 -I -B /opt/heph/runtime/scripts/validation/gate14_runtime_check.py
sudo test ! -e /run/heph-gate13/runtime-credentials.json
```

The checker performs prior no-cloud combined probe, the Gate 14 synthetic challenge, real fixed request workflow-start and separate workflow-resume. Expected:

1. GATE13_PROBE_PASS — actual counters and Pipelock/AgentSH evidence.
2. GATE14_NATIVE_POLICY_PASS — real three-case engine result.
3. PLAN_VALIDATED — two model node attempts, one plan node attempt, policy_decision PASS, checkov_passed exact four IDs, opa_allow true, current policy bundle digest identical to the native challenge.
4. AWAITING_APPROVAL — same thread, request, trace and plan IDs; plan/config/receipt/policy digests and counts unchanged. No repeated model or plan effects.
5. GATE14_LIVE_POLICY_PASS — still no approval or deployment.

Check the stored planner receipt privately (no raw plan binary or secrets printed to the classroom). Verify approved SHA-256 and policy result metadata using authorized read-only inspection; raw plan JSON/full scanner output will not be in the plan directory. Confirm the expected allowed model traffic in protected Pipelock logs, actual AgentSH fixed scanner execution events, mandatory nft evidence and credential absence. Do not claim that a proxy log proves plan compliance.

From trusted management plane, verify the same initial managed state object version and ETag, state still empty and no corresponding lock. Reperform Gate 03/04 read-only checks. No workload resource creation, updates or deletes. A Gate 14 checker exit 0 is necessary but not sufficient to claim the independent manual review and earlier live acceptance are complete.

### 7.4 Safe negative exercise

Do not inject real cloud credentials or risky infrastructure into a live plan merely to exercise scanner failure. The no-cloud synthetic fixtures demonstrate explicit denial and disagreement between engines. The developer suite also tests malformed engine output, zero-check pass, missing executable, timeout, output limit, input tamper, policy drift, denied publication and LangGraph terminal transitions.

If students wish to demonstrate additional rule cases, use the offline native fixture script or a separate reviewed test release. **Do not modify the installed policy, alter the reviewed catalog, delete the firewall, or introduce a bad cloud plan as a test.**

## 8. Troubleshooting and recovery

| Symptom | Required response |
|---|---|
| Checkov version or dependency import error | Stop; inspect root-owned separate vendor, hash-locked wheel installation and actual target CPython 3.12 compatibility. Do not pip install on private runtime |
| Checkov exits 0 but 0/partial checks | Block. Review the fixed framework, plan structure, exact resource address and selected rule IDs |
| One Checkov rule fails | Deny. Remediate the legitimate requested design under reviewed catalog/policy change control, or refuse request. No skip/soft-fail |
| OPA process succeeds but allow=false | Deny; evaluate the known HEPH rule code and trusted scope. This is normal policy behavior |
| OPA undefined, built-in error, wrong query or missing decision | Engine failure. Correct reviewed policy/toolchain and rebuild; no assumption of safety |
| Scanner command denied by AgentSH | Stop. Verify exact approved arg pattern, file ownership and dependency behavior; no arbitrary shell or broad executable allow |
| Policy bundle changed or receipt mismatch | Block; verify actual release and metadata; do not rewrite the receipt or re-mark old plan as valid |
| State changes while scanners run | Reject. Reconcile state and lock in the human management plane; no stale-plan use |
| Scan times out / output exceeds limit | Engine failure; inspect protected logs and resource availability, not raw model/plan contents. Do not increase limits without review |
| Inventory stale after planning/scanning | Reject and begin a new authorized workflow; no freshness waiver or replay of uncertain effects |
| Host killed before scratch cleanup | Keep runtime stopped, inspect private work directories and state lock; use authorized recovery and sanitize evidence before deletion |
| All policies pass | Not an AWS approval; plan remains local, reviewable and awaiting human authority |

## 9. Definition of Done

**Offline phase**

- [ ] Incremental patch applied cleanly to Gate 13.
- [ ] Checkov dependency hashes, OPA release hash and approved source verified.
- [ ] Native Rego strict compilation and positive/negative engine fixtures pass; actual four Checkov checks evaluated.
- [ ] Native disagreement case proves OPA's organization-specific value.
- [ ] Missing/partial/unknown/failed engine output, timeout and policy/plan drift fail closed.
- [ ] Required typed receipt, denial/failure workflow lifecycle, no publication, and no credential/environment override demonstrated.
- [ ] Previous unit/security and native policy/mediation regression passes; content-addressed release fixture and inspector pass.
- [ ] No new IAM authority or workload deploy/apply path.

**Live phase — mandatory before promotion**

- [ ] Approved image, Gate 13 native enforcement, Pipelock and AgentSH actual admission proven.
- [ ] Digest-bound human rotation; protected toolchain and policy bundle installed.
- [ ] Real guarded no-cloud policy challenge passes all three verdicts with no staged credential.
- [ ] Real plan runs both engines and binds the policy receipt; exact matching resume reaches AWAITING_APPROVAL without replay.
- [ ] Protected logs reviewed, actual state unchanged and no lingering lock, no unauthorized cloud/network/IAM effect.
- [ ] Approved sanitized evidence preserved and qualified (LOCAL_UNVERIFIED, no approval).

Gate 14 is blocked if any mandatory test cannot be completed. Offline success does not establish actual private-host enforcement, IAM connectivity or a production-grade independent policy integrity attestation.

## 10. Interview questions

1. Why are terraform validate and terraform plan insufficient to demonstrate security compliance?
2. What is the difference between checking Terraform source and evaluating plan JSON after variable evaluation?
3. Why use Checkov and OPA together rather than make Checkov the company's complete policy engine?
4. A scanner exits zero with zero checks. Why must the decision fail?
5. OPA returns exit zero and allow=false. Is that an engine error? What is its meaning?
6. Why pass the authorized target context separately from the model proposal?
7. How do you handle security-critical fields unknown until apply?
8. What happens if the plan binary or the state changes while the scanners execute?
9. Why is a policy receipt bound to plan digest, selection, release and policy bundle?
10. Explain the difference between policy compliance, evidence integrity, and actual deployment authorization.

**Demo narrative:** show the positive plan, the public-IP fixture denied by both engines and the wrong-subnet fixture allowed by Checkov but denied by OPA. Then show the real compliant plan, stable receipt digest and AWAITING_APPROVAL. Your students should be able to explain why passing scanners still cannot create a single cloud resource autonomously.

## 11. Next gate — Evidence integrity

Gate 14 gives the project a typed, deterministic policy decision and local digest-bound receipt. Gate 15 must make the evidence more independently verifiable and durable, establish integrity/chain of custody, and distinguish claims generated locally from externally verified evidence. Gate 16 introduces genuine human-bound approval and keeps deployment authority separate. Neither later gate may interpret a local policy pass as a signed human authorization.

## References

- Checkov Terraform plan scanning: https://www.checkov.io/7.Scan%20Examples/Terraform%20Plan%20Scanning.html
- Checkov project and command line: https://github.com/bridgecrewio/checkov
- Checkov pinned PyPI release: https://pypi.org/project/checkov/3.2.495/
- OPA v1.8.0 pinned release and checksums: https://github.com/open-policy-agent/opa/releases/tag/v1.8.0
- OPA language and error behavior: https://www.openpolicyagent.org/docs/policy-language
- OPA CLI: https://www.openpolicyagent.org/docs/cli
- HEPHAESTUS Gates 01–13, architecture and threat model.
