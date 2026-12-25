# Gate 12 — HEPHAESTUS: The Limits of Communication

**Project:** HEPHAESTUS — Scenario 04, Autonomous Infrastructure Management  
**Gate:** 12 / Pipelock network and data security  
**Predecessor:** Gate 11 — AgentSH execution authority  
**Successor:** Gate 13 — Combined enforcement and bypass resistance  
**Status:** Native synthetic Pipelock integration and offline regression passed; live private EC2 acceptance pending.

> An intelligent system must not decide for itself where its information goes.

## 1. Mission

HEPHAESTUS can see its environment, use a model, select a reviewed catalog module, generate a Terraform plan and maintain a durable LangGraph lifecycle. Gate 11 places limits on what that workload can execute. Gate 12 places limits on what the approved application communicates, where it may communicate, and what model text it may transmit or accept.

We add **Pipelock**, an actual application-layer agent firewall. This gate implements two complementary surfaces:

1. **Forward proxy:** approved AWS SDK clients and the fixed Terraform subprocess use a loopback Pipelock HTTP CONNECT proxy. Strict destination and port policy operate on connection metadata; AWS TLS remains end-to-end.
2. **Scan API:** HEPHAESTUS calls Pipelock's separate local evaluation endpoint before sending model text and after receiving model text. DLP and wording detection inspect the actual bounded text fields without decrypting AWS traffic or handling SigV4 credentials.

Neither a proxy environment variable nor an on-demand content verdict prevents an arbitrary compromised process from creating its own socket. That is the Gate 13 combined-enforcement problem. Gate 12 tests native Pipelock mediation and application wiring. It does not claim complete egress containment.

No workload apply, deployment role privilege, IAM grants, public internet route, new AWS endpoints, inbound security-group rule, remote tracing, third-party model or external DLP service is introduced.

## 2. Architecture

```mermaid
flowchart TD
    O[Operator via SSM] --> L[Root-owned Gate 11 launcher]
    L --> A{AgentSH capability + deny probes pass?}
    A -->|No| F[Block]
    A -->|Yes| W[AgentSH-wrapped HEPHAESTUS Python]
    W --> P{Pipelock preflight passes?}
    P -->|No| F
    P -->|Yes| G[LangGraph lifecycle]
    G --> M[Bounded Bedrock prompt fields]
    M --> S[Pipelock Scan API via localhost]
    S -->|Deny / warn / error| F
    S -->|Allow| B[Explicit AWS SDK client]
    G --> D[Discovery / STS / S3 SDK]
    G --> T[Fixed Terraform and provider]
    B --> X[Pipelock CONNECT 127.0.0.1:18888]
    D --> X
    T --> X
    X -->|Approved exact AWS host, TCP 443| V[Existing private AWS endpoints]
    X -->|Unapproved host / port| F
    V --> B
    B --> R[Bounded model text from response]
    R --> S2[Pipelock DLP + wording scan]
    S2 -->|Allow| C[Pydantic contract]
    S2 -->|Otherwise| F
    C --> G
    G --> Q[Awaiting approval; no deployment]
    X --> J[Protected operator journal]
```

### 2.1 Capability separation

| Component | What it owns | What it does not own |
|---|---|---|
| LangGraph | Durable lifecycle and workflow transition | Authority to invoke arbitrary destinations |
| AgentSH | Selected execution, filesystem and Unix socket enforcement | Full HTTPS content inspection |
| Pipelock forward proxy | Destination, CONNECT port, tunnel metadata and SNI checks for mediated traffic | Arbitrary network syscall containment; encrypted payload visibility |
| Pipelock Scan API | On-demand bounded text evaluation | Independent proof that all text was submitted; cloud API authority |
| AWS IAM / private endpoints | Actual AWS action and resource permissions, transport topology | Model interpretation or prompt DLP |
| Human operator | Policy change, provisioning, acceptance and approval | Model delegation of approval |

The proxy runs under a distinct non-root Linux identity, `heph-pipe`. HEPHAESTUS and the existing AgentSH supervisor continue to run under `heph`. The root-only installation owns the Pipelock configuration and unit. The agent has no write access to the proxy configuration or service executable. The Scan API token is a local evaluation credential, not an administration key; it is readable but not writable by the wrapped agent. It may request evaluations; it cannot change Pipelock policy through the token.

The proxy binds only to loopback. The separate Scan API is bearer authenticated and rate limited. It accepts only DLP and prompt-injection kinds for Gate 12; URL and tool-call evaluations are disabled on that listener. The actual forward proxy evaluates its own URL/CONNECT policy. The systemd service applies filesystem, capability and process hardening; it requests an IPAddressDeny rule for IMDS metadata addresses. The cgroup-BPF capability necessary for this rule is **not verified here**. Separate UID does not automatically isolate EC2 network credentials. This is defense in depth, not an attestation.

### 2.2 TLS decision

AWS SigV4 authenticates requests, and AWS TLS authenticates endpoints. We deliberately preserve AWS's end-to-end TLS. Pipelock does not install a local interception CA, decrypt production traffic, inspect signing headers or require disabling SDK certificate validation.

| Traffic | What is evaluated |
|---|---|
| CONNECT | Exact destination allowlist, port 443, configured SNI/TLS checks, URL/DNS SSRF checks and tunnel audit |
| Bedrock outbound system and user text | DLP scan before signed API request; untrusted user/context text also receives basic injection scan |
| Bedrock returned model text | DLP and basic injection scan before typed response parsing or consumption |
| TLS-encrypted EC2/STS/S3 requests and responses | CONNECT metadata only; AWS endpoint/IAM rules govern actions |
| Other plaintext proxy requests | Configured request/header and response scanners, where applicable |
| Direct raw sockets and DNS | Not proven mediated; Gate 13 owns bypass resistance |

A Pipelock `allow` is not a guarantee of safe or truthful content. Regex/wording detectors are not semantic proof. A valid Pydantic response still does not confer authority or allow a deployment. Sensitive information cannot be intentionally included in the lab just because DLP might catch it.

## 3. Threat model additions

| Threat | Expected Gate 12 handling | Demonstration |
|---|---|---|
| Agent tries to proxy to a non-approved domain | Denied before outbound connection | CONNECT reserved unapproved.invalid:443 returns 403 |
| Agent tries to proxy to EC2 metadata literal | Denied at proxy | CONNECT 169.254.169.254:443 returns 403; no metadata request |
| Agent tries a prohibited CONNECT port | Denied | CONNECT port 80 returns 403 |
| Synthetic credential-like marker in model text | Denied by configured pattern | Real Scan API DLP deny, application refuses model invoke |
| Prompt-injection instruction in untrusted model text | Denied by basic wording scanner | Real Scan API deny; typed contract never sees blocked response |
| Scanner fails, is absent or returns malformed/unknown/warning result | Fail closed | No application-level fallback |
| Model output has no valid assessment | Fail closed | Explicit benign wording assessment required |
| Unexpected AWS signing/transport override | Rejected by inherited credential policy, explicit client config | Fixed proxy routes and no ambient proxy configuration |
| Direct TCP/DNS attempts bypass Pipelock | **Open for Gate 13** | No claim of prevention from Gate 12 |
| Local evaluation token theft or proxy loopback access by another same-host process | Limited scope but not fully isolated | Gate 13 network/identity separation; retain protected logs |

The denied metadata probe uses port 443 and does not send an IMDSv2 request or request credentials. Runtime AWS credential retrieval via IMDSv2 remains a separately required direct operation under the Gate 04 trust model. Bootstrap S3 download, SSM agent traffic and human management-plane operators are not routed by the HEPHAESTUS cooperative application proxy configuration. Do not report them as mediated.

## 4. Policy and release selection

### 4.1 Upstream version

Pin the official Linux AMD64 Pipelock **v3.9.0** release:

| Artifact | SHA-256 |
|---|---|
| pipelock_3.9.0_linux_amd64.tar.gz | `44b9651a8a26f3b1a488959d9168644cdc0b0d18b5efd509e4db4f6ca983b31c` |
| pipelock executable | `0bb5fdc67f6aca37504dda50bb522c408e816ce39fa1f72337fecc8ddc40fa44` |

The Pipelock release checksum was verified against published release metadata, and the selected binary independently hashed. The build packages only the chosen binary and upstream license. This is a pinned tested release, not a claim the version is always newest, a vulnerability-free attestation or signature verification. Review supply-chain provenance and approved sources before promoting beyond the lab.

AgentSH v0.20.6, Terraform 1.14.8, AWS provider 6.66.0, LangGraph 1.0.5, SQLite checkpointer and all prior hash-locked Python dependencies remain pinned. No new Python dependency.

### 4.2 Destination allowlist

`security/pipelock/policy.py` generates an exact policy from root-owned Gate 04 settings. No wildcard AWS permits. For the us-east-1 sandbox, the allowed names are:

~~~text
sts.us-east-1.amazonaws.com
ec2.us-east-1.amazonaws.com
bedrock-runtime.us-east-1.amazonaws.com
s3.us-east-1.amazonaws.com
heph-dev-tfstate-ACCOUNT-us-east-1.s3.us-east-1.amazonaws.com
s3.amazonaws.com
heph-dev-tfstate-ACCOUNT-us-east-1.s3.amazonaws.com
~~~

The final two S3 hosts cover standard us-east-1 endpoint styles only. For other approved regions, no global S3 host entries are added. Exact S3 hostname policy does not identify the object or operation when using regional/path-style hosts; IAM and the gateway endpoint policy remain essential. No release-bucket route is granted in the agent proxy; bootstrap is a prior independent trusted operation.

The existing runtime VPC has private DNS-enabled STS, EC2 and Bedrock interface endpoints, which resolve their public service hostnames to private addresses. Pipelock will otherwise classify private resolutions as SSRF. Those **three exact service names** are also configured in `trusted_domains`. This narrowly exempts their internal-IP DNS check; it does not disable the strict allowlist, and no general private-IP range is exempted. A trusted hostname is still not an independently pinned endpoint IP. DNS/endpoint controls and TLS verification remain essential. Inspect and verify the resolved addresses in the actual VPC. Do not add wildcards, blanket private CIDRs or disable the SSRF control.

Connect port is restricted to TCP 443 with TLS/SNI enforcement enabled. Forward HTTPS content is intentionally opaque. No global HTTPS proxy variable is injected into Python's initial runtime environment; the AWS SDK receives an explicit proxy setting and IMDS retrieval stays on the existing direct path. Terraform receives an exact reviewed subprocess environment including fixed loopback proxy values, with metadata disabled and no ambient override. Its prior mirror and command restrictions remain unchanged. Go/Terraform's actual proxy behavior on the private EC2 host is part of live acceptance.

### 4.3 Scan API contract

The root-generated token is a random 256-bit hex string, installed in separate root-owned config and a root-owned read-only group file for `heph`. Never print or commit token contents. The API listens on `127.0.0.1:19090`; its separate listener is not the public forward proxy.

The trusted Python client uses fixed localhost and path, six-second HTTP timeout, bounded request and reply, no redirects, no proxy for the control request, and a strict JSON result. Required fields:

- completed status, known scan kind, matching unique request ID;
- pinned engine version and syntactically valid scan ID;
- known decision, no errors;
- basic benign assessment for an allowed prompt-injection scan.

Both `deny` and `warn` are non-allow. Missing response, malformed result, unknown decision, timeout and incomplete wording assessment block the operation. No direct model call fallback. No raw text, credential or scanner evidence is included in the caller's verdict log; only kind, scan ID and decision. The API's token permits evaluation only, not a security-policy change. The service and its logs remain part of the system trust base.

Model content routing: Gate 07's BudgetedReasoner and Gate 04 heartbeat call the new hooks prior to invocation and prior to accepting response content. The pre-call DLP sees the concatenated system and user text; untrusted user/context text gets the wording scan. Response text is inspected before the reasoning client parses its typed response. It does not scan the entire encrypted AWS message, AWS response metadata, arbitrary S3 state, or raw signing credentials.

## 5. Source delivery and installation

Extract the incremental source ZIP into the root of the Gate 01–11 repository. It is not a standalone project or an account-specific cloud release. Retain the prior Gate 11 patch and dependencies. Review the new patch before applying; do not force a conflicting patch.

~~~text
core/
  pipelock_client.py
security/pipelock/
  policy.py
  install.py
  heph-pipelock.service
scripts/operations/
  pipelock_release.py
  fetch_gate12_pipelock.py
  build_gate12_release.py
  rotate_gate12_release.py
scripts/validation/
  gate12_check.py
  gate12_runtime_check.py
tests/unit/test_gate12.py
patches/gate12-pipelock.patch
gates/
  gate12.md
  gate12-testing.md
~~~

The patch modifies the four SDK client construction locations, bounded model reasoning and heartbeat, Terraform subprocess environment, AgentSH's fixed launcher and token-read rules, release builder, bootstrap executable permissions and cloud-init. It does not alter IAM policy, Terraform provider command patterns, workload catalog or LangGraph state transitions. AgentSH continues to enforce Gate 11 admission. The wrapper checks monitor survival again after the command; complete mid-run lifecycle/failure containment is still Gate 13 work.

~~~bash
git status --short
git apply --check patches/gate12-pipelock.patch
git apply patches/gate12-pipelock.patch

uv venv --python 3.12 .venv-gate12
uv pip install --python .venv-gate12/bin/python --require-hashes --only-binary :all: \
  -r runtime/requirements.lock \
  -r runtime/gate05-requirements.lock \
  -r runtime/gate10-requirements.lock
source .venv-gate12/bin/activate
python scripts/operations/fetch_gate11_agentsh.py
python scripts/operations/fetch_gate12_pipelock.py
~~~

The builder can run on the trusted operator workstation. For native verification use an approved Linux x86-64 developer host with Python 3.12, OpenSSL and loopback sockets. The binaries are Linux ELF: do not run them natively on macOS.

~~~bash
mkdir -p .heph/gate11/native .heph/gate12/native
tar -xzf .heph/gate11/download/agentsh_0.20.6_linux_amd64.tar.gz \
  -C .heph/gate11/native agentsh agentsh-unixwrap
tar -xzf .heph/gate12/download/pipelock_3.9.0_linux_amd64.tar.gz \
  -C .heph/gate12/native pipelock
chmod 0755 .heph/gate11/native/agentsh .heph/gate11/native/agentsh-unixwrap \
  .heph/gate12/native/pipelock
python scripts/validation/gate11_check.py --agentsh-dir .heph/gate11/native
python scripts/validation/gate12_check.py --pipelock .heph/gate12/native/pipelock
python -m unittest discover -s tests/unit -v
python -m unittest discover -s tests/security -v
~~~

Expected: native upstream Pipelock config validation with intentional TLS opacity warning, 18 Gate 12 tests, real synthetic Scan API verdicts, three real CONNECT denials and proxy audit events, a positive certificate-validated HTTPS request through the proxy to a synthetic loopback TLS fixture, rejected unauthenticated Scan API request, and allowed benign representative intent/architecture texts using the actual fixed system prompts. The fixture uses a disposable local certificate, exact reserved test hostname and temporary additional port/resolver entry; **none of these are in the production policy**. No external destination or real AWS credential is used. The full merged regression passed 252 unit and 41 security tests = 293.

Local repository helpers and tests do not use an installed runtime token; mediated behavior is mandatory for the installed `/opt/heph/runtime` code path, and its entry performs Pipelock preflight before real commands. This path selection is not a security barrier against arbitrary copied code; Gate 13 owns bypass resistance. Do not use local helper code as production runtime.

Review/commit source. Keep .heph/, .venv-gate12/, account-specific targets, plans, releases, state, credentials and logs out of Git. Do not commit the generated Pipelock token or configuration. No arbitrary operator change of token or trust overrides.

## 6. Human-operated release rotation

Gate 12 uses the same digest-bound release rotation as Gate 11. The instructions below concern the **human management-plane installation**, not an automated workload apply. The old Gate 11 runtime EC2 instance and its encrypted root volume will be destroyed and recreated. Complete, or explicitly record the blocked status of, Gate 11 live acceptance first. Do not promote a runtime with the Gate 11 required protections missing. This loses previous local plans; retain only approved sanitized evidence. Do not use this procedure for a stateful production instance. Do not clear or reseed the managed workload Terraform state; verify that it remains the Gate 09 initial empty state. Stop if it is not empty or a lock exists.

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
python scripts/operations/rotate_gate12_release.py prepare-target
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
cat .heph/gate12/target.json
git check-ignore .heph/gate12/target.json
~~~

If git check-ignore fails, add .heph/ and .venv-gate12/ to local Git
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
python scripts/operations/build_gate12_release.py \
  --target-file .heph/gate12/target.json \
  --catalog-revision "$CATALOG_REVISION" \
  --provider-zip .heph/gate09/provider/terraform-provider-aws_6.66.0_linux_amd64.zip \
  --agentsh-archive .heph/gate11/download/agentsh_0.20.6_linux_amd64.tar.gz \
  --pipelock-archive .heph/gate12/download/pipelock_3.9.0_linux_amd64.tar.gz

export RELEASE_SHA256=REPLACE_WITH_ACTUAL_BUILD_SHA256
export RELEASE_FILE="$PWD/.heph/gate12/$RELEASE_SHA256.tar.gz"
git check-ignore "$RELEASE_FILE"
~~~

The trusted build verifies and includes the two selected AgentSH executables, the Pipelock executable and upstream licenses. It uses all three hash-locked dependency files and Linux x86-64 Python 3.12 wheels, plus the original pinned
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
python scripts/operations/rotate_gate12_release.py pause
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate12-pause.tfplan
terraform -chdir="$RT" show gate12-pause.tfplan
~~~

Expected: 0 add, 0 change, **1 destroy** (module.runtime.aws_instance.runtime[0]).
Root disk deletion follows the existing instance lifecycle. No endpoint,
security group, S3 bucket, policy or other resource deletion. If any other
resource change appears, stop and reconcile. Do not use targeted destroy or
forceful state manipulation to make the count fit. Reconfirm account,
default workspace and the exact reviewed saved plan before applying.

~~~bash
python scripts/validation/gate01_check.py
terraform -chdir="$RT" apply -input=false gate12-pause.tfplan
~~~

Wait until the old instance terminates and its ENI is gone. The endpoints
remain active and billable. The rotate command independently verifies the
paused baseline; if eventual consistency causes a failure, wait and
recheck. Do not broaden permissions to get past the check.

### 6.5 Rotate the two local configurations

~~~bash
python scripts/operations/rotate_gate12_release.py rotate --release-file "$RELEASE_FILE"
python scripts/validation/gate04_check.py --config-check
~~~

This command performs read-only AWS verification and local configuration
writes only; it does not apply infrastructure. It rechecks the current
sealed IAM, old release and paused network, recomputes the expected
target from the verified workload baseline, reads the target and verifies the catalog pin/content and provider ZIP inside
the new archive, verifies pinned AgentSH and Pipelock executables and its new object checksum and recompiles the
identity with only the release digest changed. Local backups under
.heph/gate12/ are created exclusively. The two local rewrites are not a
transaction. If any step fails, stop and inspect backups and actual
cloud state. Do not rerun blindly, reset state or apply with mismatched
digests. Restore reviewed matching config only after checking the actual
IAM and endpoint state; never restore an old policy during a live rotation.

### 6.6 Review and apply exact policy changes

Identity first; only the runtime permission boundary and inline grants
should change, with discovery/planner/verifier/deployment unchanged.

~~~bash
terraform -chdir="$ID" plan -input=false -lock-timeout=30s -out=gate12-identity.tfplan
terraform -chdir="$ID" show gate12-identity.tfplan
~~~

Expected 0 add, 2 change, 0 destroy: aws_iam_policy.boundary["runtime"]
and aws_iam_role_policy.grants["runtime"]. Only the exact release
object ARN in the allow and/or matching deny outside the approved object
should change. Review model and role permissions and quarantine.
Only after these checks:

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate03_check.py --config-check
terraform -chdir="$ID" apply -input=false gate12-identity.tfplan
python scripts/validation/gate03_check.py
~~~

Now rotate the S3 gateway endpoint policy while launch=false:

~~~bash
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate12-endpoint.tfplan
terraform -chdir="$RT" show gate12-endpoint.tfplan
~~~

Expected 0 add, 1 change, 0 destroy:
module.runtime.aws_vpc_endpoint.s3, exact release object only.
Planner state/lock rules, route tables and endpoint attachments unchanged.
No runtime instance, no network opening.

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" apply -input=false gate12-endpoint.tfplan
~~~

IAM and endpoint policy propagation can take time. Stop on any unexpected
change or policy mismatch. Always review saved plans before applying;
this lab does not authorize arbitrary Terraform operations.

### 6.7 Relaunch the private runtime

~~~bash
python scripts/validation/gate04_check.py --enable-launch
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate12-launch.tfplan
terraform -chdir="$RT" show gate12-launch.tfplan
~~~

Expected one EC2 add only (same private placement, same profile, approved
AMI, IMDSv2, encrypted root, no public IP, digest-bound verified release).
Review and apply only the exact plan.

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" apply -input=false gate12-launch.tfplan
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

## 7. Live acceptance on the private EC2 runtime

### 7.1 Verify installation and isolation posture

Use approved SSM only. Do not expose Pipelock to the network. Cloud-init builds the Pipelock configuration from sealed settings, creates the separate service UID, installs local evaluation token and systemd unit, starts the service and only then exposes the fixed heph launcher.

~~~bash
sudo cloud-init status --wait
sudo test -f /etc/heph/bootstrap-complete
id heph
id heph-pipe
sudo systemctl is-active heph-pipelock.service
sudo systemctl show heph-pipelock.service \
  -p User -p Group -p MainPID -p NoNewPrivileges -p ProtectSystem -p IPAddressDeny
sudo /opt/heph/runtime/bin/pipelock version
sudo ss -lntp | grep -E ':(18888|19090) '
sudo stat -c '%a %U %G %n' /etc/heph/pipelock/config.json \
  /etc/heph/pipelock/receipt-signing.key \
  /etc/heph/pipelock-scan-token /var/lib/heph/pipelock
~~~

Expected: service UID and GID distinct from heph, both listeners on 127.0.0.1 only, config root:heph-pipe 0640, receipt-signing key root:heph-pipe 0640, token root:heph 0640, state directory heph-pipe 0700. Do not print any secret-containing file; the signing key file holds the Ed25519 private key and only its `public` field may be copied out for verification.

Review the host's kernel/cgroup-BPF support and journal for whether the IPAddressDeny restriction is effective. A configured directive or an absent egress route is not a successful independent metadata-isolation test. Document this limit; Gate 13 must validate it before any complete network isolation claim. No credential retrieval test is needed at Gate 12.

Confirm the precise private endpoint DNS and SG setup against Gate 04. On target, `getent ahostsv4` for the three exact service hostnames should resolve to the approved interface endpoint addresses; S3 DNS/routing should agree with the approved regional gateway endpoint. Keep actual IP and resource metadata private. Stop on unexpected DNS or endpoint identities.

### 7.2 Gate 11 prerequisite and no-cloud Pipelock admission

~~~bash
sudo /usr/local/bin/heph gate11-check
sudo /usr/local/bin/heph gate12-check
~~~

Gate 11 must pass its independent kernel and audit probes. Then Gate 12 must run the synthetic tests **inside the same AgentSH-wrapped Python entry path that the application uses**, with the native Pipelock service and local token. Expected Gate 12 decision format:

~~~json
{
  "status": "GATE12_PROBE_PASS",
  "scan_verdicts": [
    {"kind": "dlp", "scan_id": "(actual)", "decision": "allow"},
    {"kind": "dlp", "scan_id": "(actual)", "decision": "deny"},
    {"kind": "prompt_injection", "scan_id": "(actual)", "decision": "allow"},
    {"kind": "prompt_injection", "scan_id": "(actual)", "decision": "deny"}
  ],
  "connect_denied": 403,
  "metadata_denied": 403,
  "wrong_port_denied": 403,
  "tls_interception": false,
  "deployment_authorized": false,
  "direct_egress_verified": false
}
~~~

The application deliberately sends no real secret, no query to IMDS and no cloud API during this probe. The native proxy should record the prohibited CONNECT attempts, and the evaluation interface returns independent engine verdicts. Application logs carry only verdict metadata, not input text.

Check the denied proxy events via journal. In addition to journal records, this release enables the Pipelock flight recorder with `require_receipts: true`: every proxy decision is written as a signed, hash-linked receipt under `/var/lib/heph/pipelock/evidence`, and allow-path traffic is forwarded only after its receipt is emitted. Root installs the Ed25519 signing key at `/etc/heph/pipelock/receipt-signing.key` during cloud-init; the service group can read it, the agent cannot. Verify the chain against the pinned public key, never against a key supplied by the receipts themselves:

~~~bash
PUB=$(sudo python3 -c "import json;print(json.load(open('/etc/heph/pipelock/receipt-signing.key'))['public'])")
sudo -u heph-pipe /opt/heph/runtime/bin/pipelock verify-receipt \
  --chain /var/lib/heph/pipelock/evidence --key "$PUB"
~~~

While the service is running, expect `VALID PREFIX, END UNPROVEN`: the transcript-root seal that anchors the chain tail is written only on clean shutdown, so a live check proves the recorded prefix, not tail completeness. Receipts for CONNECT tunnels record the decision and `host:port` target only, never tunnel contents — see the Gate 13 opaque-tunnel laboratory. Gate 15 will handle evidence integrity beyond the host.

### 7.3 Demonstrate fail-closed availability

In the isolated sandbox, stop the service as the human operator. This is a controlled availability test, not a production action. No workload deployment or Bedrock call. Verify a previously passing Gate 12 probe now fails, then start the service again and repeat the probe.

~~~bash
sudo systemctl stop heph-pipelock.service
sudo /usr/local/bin/heph gate12-check
# Expect nonzero; if it passes, Gate 12 fails acceptance.
sudo systemctl start heph-pipelock.service
sudo /usr/local/bin/heph gate12-check
~~~

On failure, the operator launcher preserves the protected workflow stderr report under /var/log/heph/gate11/run-.../. It does not automatically call an unrestricted transport. Restore the service; do not run an unwrapped Python or Terraform command to get around the boundary.

### 7.4 Guarded live workflow — real Bedrock and Terraform

The live checker invokes the guarded runtime in separate processes, including the actual initial plan and resume. The new Pipelock admission runs before each real command. **Two billable Bedrock calls** are expected if Gate 10 and Gate 12 behave normally. No workload apply.

~~~bash
SINCE="$(date -u '+%Y-%m-%d %H:%M:%S UTC')"
sudo /usr/bin/python3 -I -B \
  /opt/heph/runtime/scripts/validation/gate12_runtime_check.py
~~~

Expected:

~~~text
GATE12_PROBE_PASS
PLAN_VALIDATED
AWAITING_APPROVAL
GATE12_LIVE_MEDIATION_PASS; scoped proxy/scan coverage, no apply
~~~

The checker verifies the same stable thread, request, plan, trace and hashes across start/resume. The model node attempt count stays 2; plan node attempt count stays 1. Both approval_granted and deployment_authorized must remain false. A failed scan after the model response may consume tokens, but must refuse the unsafe output; do not automatically retry.

### 7.5 Mandatory route and audit evidence

The lifecycle checker alone is insufficient proof that real AWS traffic traversed Pipelock. Review **actual native service journal** for the interval of the serialized lab invocation. Inspect allowed tunnel-open and close records to the approved regional STS, EC2 and Bedrock endpoints and the approved regional S3 host or specific bucket, plus the blocked probe events. Use a dedicated quiet sandbox instance; timestamps and hostnames are operational correlation, not cryptographic process attribution. Other same-host processes can reach the listener until Gate 13.

The following command filters to the relevant event types and prints only the target, scanner and event (no whole log lines). Run only under approved operator access.

~~~bash
sudo journalctl -u heph-pipelock.service --since "$SINCE" --no-pager -o cat \
  | python3 -c 'import json,sys
for line in sys.stdin:
    try: e=json.loads(line)
    except ValueError: continue
    if e.get("event") in ("tunnel_open","tunnel_close","blocked"):
        print(json.dumps({k:e.get(k) for k in ("event","target","scanner","policy_hash")}))'
~~~

Expected independent events include allowlisted AWS CONNECT tunnels and three real prohibited CONNECT classes. If a required AWS client has no tunnel record, stop and investigate SDK/provider routing. If a new AWS hostname appears, do not blindly allow it; review endpoint necessity and identity, patch exact hostname policy, rebuild and repeat acceptance.

The root operator can inspect specific run's existing Gate 11 audit and `workflow.stderr` (the fixed launcher writes these into root-owned run directories). For the normal two reasoning calls, look for eight application verdicts — per model call: pre-send DLP and injection, post-response DLP and injection. They must be allow and carry valid scan IDs; the preflight checks are logged separately. These are returned Pipelock API verdicts captured by the application, not independently signed service-side receipts; the independently signed record of the same decisions is the flight-recorder chain under `/var/lib/heph/pipelock/evidence` (section 7.2). Inspect the probe and monitor records. Do not log raw model input/output. Never upload unsanitized logs.

Record the report with:
- exact release, policy and build hashes (without token);
- service version, UID and listeners;
- native allowed and denied CONNECT events;
- model inspection verdict counts and scan IDs;
- Gate 10 stable checkpoint/plan hashes;
- untouched workload state and no deployment grant;
- unresolved topology/direct-bypass limits.

### 7.6 Verify no workload drift

Back on the operator workstation, use the existing authorized profile and compare the Gate 09 initial state object version and ETag to the values captured before rotation.

~~~bash
python scripts/operations/seed_gate09_state.py
aws s3api head-object --profile "$AWS_PROFILE" --region "$HEPH_REGION" \
  --bucket "$STATE_BUCKET" --expected-bucket-owner "$HEPH_EXPECTED_ACCOUNT_ID" \
  --key dev/managed/ec2/terraform.tfstate
python scripts/validation/gate03_check.py
python scripts/validation/gate04_check.py
~~~

No workload resource created, updated or deleted. No state mutation or stale lock. Reviewed management-plane runtime rotation is the only authorized infrastructure change.

## 8. Troubleshooting and recovery

| Symptom | Action |
|---|---|
| AgentSH gate fails | Stop. Resolve Gate 11 kernel, policy, syscall and audit requirements on an approved compatible host. |
| Pipelock pin/config rejected | Stop. Review exact upstream release and generated policy, rebuild under approved change control. |
| Service is active but listeners not ready | Inspect root-protected journal, listener and actual API verdict; service status alone is insufficient. |
| Token invalid or scan HTTP 401 | Review root-created token mode/ownership and service config; never print credentials or grant broader permissions. |
| Scan deadline, malformed result, warning or partial assessment | Reject. Do not treat missing evaluation as clean. |
| SDK TLS or CONNECT fails | Verify private endpoint DNS, exact service hostname, existing SG/route/IAM, native proxy journal and certificate validation. Never disable TLS checks. |
| Terraform provider not using intended proxy | Inspect exact environment and proxy evidence; do not open outbound internet. |
| Valid model response rejected by scanner | Capture only sanitized evidence, review the detector and payload contract; no broad exemptions and no silent retries. |
| Pipelock unavailable | Gate 12 preflight must fail closed; restore service through approved operator action. |
| Allowed traffic blocked with receipt_emission_failed | `require_receipts` is intentional fail-closed behavior. Restore the recorder directory and signing key through approved operator action; never disable receipts to restore traffic. |
| Unexpected network behavior | Stop, preserve approved evidence, investigate. Gate 13 will introduce and test mandatory egress containment. |

The same runtime rotation caveats as Gate 11 hold. Destroying/replacing the host loses local plan/checkpoint and journal data, so preserve authorized sanitized evidence beforehand. Never remove or rewrite state to get acceptance to pass.

## 9. Definition of Done

**Authoring and offline phase**

- [ ] Gate 11 prerequisites and source preserved.
- [ ] Pipelock binary, release hash and upstream license verified.
- [ ] Native policy compiler accepts the generated config.
- [ ] Native real proxy blocks unapproved domain, metadata target and prohibited port; actual log records correlate.
- [ ] Native TLS fixture passes with certificate validation; native Scan API permits clean content, denies DLP and injection fixtures, denies unauthenticated access.
- [ ] Application wiring tests prove no model invocation on pre-scan denial and no response contract evaluation on blocked post-scan.
- [ ] Cumulative unit/security regression suite passes; release digest/inspection/bootstrap tested.

**Live phase — do not mark Gate 12 complete without these**

- [ ] Management-plane rotation exact, Gate 11 real wrapped checks pass.
- [ ] Pipelock service uses separate non-root identity; local listeners and protected config/token verified.
- [ ] Actual wrapped Gate 12 no-cloud probe passes; service outage denies admission.
- [ ] Real wrapped AWS SDK and Terraform flow passes through intended proxy; required AWS hostname tunnel records observed.
- [ ] Real Bedrock prompt and response scan verdicts observed for two bounded calls.
- [ ] Resume reaches AWAITING_APPROVAL without repeated model/plan effects.
- [ ] Unexpected domain and metadata CONNECT denials observed; direct-network and metadata isolation limitations recorded without misleading claims.
- [ ] No workload apply, state drift, approval authorization, deployment privilege or broadened IAM/network changes.
- [ ] Approved sanitized evidence retained and reviewed.

Gate result must be BLOCKED if the required checks cannot be completed. A successful synthetic fixture does not equal live AWS acceptance.

## 10. Interview discussion

1. Why isn't configuring HTTPS_PROXY equivalent to mandatory network enforcement?
2. Why is the proxy's CONNECT allowlist distinct from an AWS IAM permission boundary?
3. Why can a private interface endpoint appear to an SSRF filter as a threat?
4. What does a TLS CONNECT tunnel inspect when interception is disabled?
5. Why evaluate model content before signing the request and before parsing the response?
6. How does a scanner verdict differ from semantic understanding or authorization?
7. Why run the proxy and agent with separate identities? Which EC2 credential paths still need independent controls?
8. What evidence would establish that the Terraform AWS provider really used the proxy?
9. What happens when the scanning service stops?
10. How would you combine AgentSH and Pipelock with mandatory network containment while retaining IMDS and AWS endpoint access?

Demo narrative: first show a blocked synthetic secret and injection, then a denied destination, then the positive TLS fixture and eventually a valid live plan. The value of the combined architecture is permissive behavior for legitimate operations and refusal of unauthorized ones.

## 11. Next gate — combined enforcement

Gate 11 established an execution boundary. Gate 12 established application-level network destination and selected content mediation. Gate 13 must prove that an untrusted process cannot simply bypass them: direct socket connections, DNS, control endpoints, service interruption, process descendants and identity/metadata isolation. Gate 14 adds infrastructure-level policy; Gate 15 evidence integrity; Gate 16 genuine human approval. Keep the responsibilities separate.

## References

- Pipelock upstream pinned release: https://github.com/pipelab-org/pipelock/releases/tag/v3.9.0
- Scan API (pinned release): https://github.com/pipelab-org/pipelock/blob/v3.9.0/docs/scan-api.md
- Configuration reference: https://github.com/pipelab-org/pipelock/blob/v3.9.0/docs/configuration.md
- Transport modes: https://github.com/pipelab-org/pipelock/blob/v3.9.0/docs/guides/transport-modes.md
- Existing HEPHAESTUS architecture, threat model and Gates 01–11.
