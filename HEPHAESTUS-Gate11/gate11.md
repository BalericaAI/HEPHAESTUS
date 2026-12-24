# Gate 11 — HEPHAESTUS: The Limits of Authority

**Project:** HEPHAESTUS — Scenario 04, Autonomous Infrastructure Management  
**Gate:** 11 / AgentSH execution security  
**Predecessor:** Gate 10 — LangGraph executive function  
**Successor:** Gate 12 — Pipelock network and data boundary  
**Release status:** Offline validated; live EC2 kernel-enforcement acceptance required.

> Intelligence provides the ability to decide. Authority determines what the system may actually do.

## 1. Mission

HEPHAESTUS has a model, environmental discovery, structured infrastructure requests, a reviewed Terraform catalog, an isolated planner, and durable LangGraph checkpoints. It can now produce a plan and carry it to an approval boundary. But an agent that can invoke Python or Terraform is also a process with operating-system privileges.

A successful Gate 10 plan is not a permission to execute an arbitrary command. A prompt saying "never run terraform apply" is not an operating-system control. Gate 11 introduces **AgentSH** as an execution-layer control around the actual workload process and its descendants, not as an agent that merely classifies the agent's intentions.

The purpose is to demonstrate the difference between:

- **Capability:** what a binary, interpreter, cloud SDK or model is capable of doing.
- **Authority:** which specific operations are permitted in a specific context.
- **Enforcement:** the independent mechanism that refuses an operation.
- **Evidence:** the observed denial and correlated audit event that demonstrate the control was engaged.

Keep the existing Gate 04 identity roles, private AWS endpoint architecture, approved model, Gate 08 catalog pin, Gate 09 provider and state protections, and Gate 10 workflow unchanged. No deployment role is activated. No IAM grants are broadened. No new internet route, SSH access, workload apply, approval grant or arbitrary command API is introduced.

## 2. Architecture — authority below intelligence

```mermaid
flowchart TD
    H[Human operator via approved SSM] --> L[Root-owned fixed heph launcher]
    L --> C{Release pins and kernel capabilities valid?}
    C -->|No| X[Stop before cloud or model calls]
    C -->|Yes| A[Unprivileged AgentSH supervisor]
    A --> P[Same-UID baseline then wrapped positive and negative probe]
    P --> D{Actual denials plus matching audit records?}
    D -->|No| X
    D -->|Yes| W[AgentSH wrap: fixed unprivileged Python entry]
    W --> G[LangGraph Gate 10 lifecycle]
    G --> I[Pydantic request / reviewed catalog / planner]
    I --> T[Approved Terraform commands and pinned provider]
    T --> K[AWS IAM and existing private endpoint policies]
    G --> R[Awaiting approval — never auto-apply]
    A --> E[Local audit records]
    E --> O[Root-owned captured evidence]
```

| Layer | Owns | Does not own |
|---|---|---|
| LLM | Reasoning and structured proposal | OS privilege, cloud IAM |
| LangGraph | State, checkpoints, lifecycle | Process confinement, identity grants |
| Python / Pydantic | Typed contracts, deterministic validation | Kernel enforcement |
| AgentSH | Selected process, file and Unix socket restrictions | Business approval, full network DLP |
| Linux kernel | Landlock and seccomp-notify mechanisms | Infrastructure business rules |
| AWS IAM + VPC endpoints | Cloud API authorization and private network boundary | Arbitrary local interpreter behavior |
| Human operator | Reviewed release installation and acceptance | Automatic approval delegation |

Future gates: Pipelock for network/data control (12), combined enforcement and bypass testing (13), Checkov/OPA business policy (14), evidence integrity (15), and human approval (16). Do not conflate these distinct layers.

### 2.1 The authority matrix

| Operation | Gate 11 disposition | Mechanism/evidence |
|---|---|---|
| Execute fixed Gate 10 CLI | Allow after admission | Root-selected argv, actual wrap |
| Read exact approved runtime | Allow read only | Root ownership, scoped file policy, Landlock |
| Read/write Gate 09/10 work state | Allow scoped | File and Landlock rules, existing validation |
| Terraform version/init/validate/plan/show | Allow fixed argument patterns | AgentSH execve policy plus Gate 09 toolchain |
| Execute selected AWS provider | Allow approved path and empty argv | Gate 09 checksum and mirror; execve rule |
| Launch an arbitrary shell or utility | Deny by default | execve policy |
| Terraform apply — even help invocation | Deny | execve policy; safe denial test |
| Directly open synthetic forbidden file | Deny | file monitor / Landlock |
| Read guard key or connect to control socket | Deny in probe scope | file policy and Unix socket interception |
| Start arbitrary Python child | Deny | only explicit probe child permitted |
| Approve or deploy | Deny | Gate 10 state and quarantined cloud role |
| Invent or change enforcement policy | Not available to model | fixed root-owned config, no approval API |
| TCP and DNS egress by arbitrary process | Not claimed at this gate | existing private VPC and IAM; Gate 12/13 |

The command policy matches upstream joined argument strings; it is not an independent parser for Terraform flags. The prior deterministic Python toolchain remains mandatory. The provider command path is not an inode or executable digest enforcement mechanism by itself: the prior reviewed mirror/checksum and per-plan directory handling remain necessary.

## 3. Threats and trust boundary

### 3.1 Threat scenarios

1. Prompt injection proposes an apply instead of a plan.
2. A compromised dependency attempts an unrelated executable.
3. Python directly reads a forbidden file instead of calling a shell.
4. A nested process tries to access a forbidden file or execute another binary.
5. A process directly connects to the local control socket rather than using a high-level tool call.
6. An environment lacks the necessary Linux capabilities. A degraded firewall must not be presented as an effective firewall.
7. A missing or mismatched audit event is mistaken for a verified denial.

Use only artificial canaries and harmless commands; never point denial tests at real credentials, real secrets or destructive infrastructure operations.

### 3.2 Trust separation and limitations

The management launcher is root-owned and requires operator sudo. It checks the binary SHA-256 pins, configuration and policy ownership, arguments, capability diagnostic and admission probes. It runs the monitor and the wrapped Python entry as the non-root `heph` user with no supplemental groups; it does not grant sudo to the model. The model never chooses its own policy or launch arguments.

This gate deliberately uses an unprivileged AgentSH supervisor. **The supervisor, raw audit and workload use the same underlying UID.** The wrapped entry is restricted and the launcher stores root-owned evidence, but neither that arrangement nor the probe establishes full adversarial separation from every same-UID process, signal, inherited descriptor, race, or kernel path. Raw logs can be altered before root capture. Treat the captured files as local diagnostic evidence, not signed or immutable attestations. A compromised host or root is outside this gate's trust boundary. Do not publish sensitive logs.

The server is configured for a local Unix socket and loopback HTTP, with a fresh per-run agent-only key. The launcher requires the Unix socket and a real denied direct socket operation; the loopback HTTP listener is not independently blocked by the selected network configuration. Do not expose the listener. Gate 13 must cover supervisor interruption, alternative control routes, direct TCP/DNS, inherited descriptors, filesystem aliases, provider substitution and bypass attempts in a reviewed isolated test environment. Gate 15 addresses independent event integrity. No claim of full containment is made.

## 4. Configuration and implementation

### 4.1 Selected upstream release

Pin AgentSH **v0.20.6**, official Linux AMD64 release. This is the tested artifact, not a requirement to adopt every new release automatically.

| Artifact | SHA-256 |
|---|---|
| agentsh_0.20.6_linux_amd64.tar.gz | `e46cb47fe51a6a4fd24f5610730ef8776a1420b931f2a4b9aa106704caeba29e` |
| agentsh | `5a0670659c0ce2c73efcc5727e92c1961b21306f97603e880a949820aeec3db8` |
| agentsh-unixwrap | `2bf6422ea11a73abb67ac9144fb0aadc6d6b71990e82b4bf4475e6d1b4fe003f` |

The build verifies both the archive and executable hashes, includes the upstream license and stages only selected artifacts. Existing Python dependencies remain hash-locked, Terraform 1.14.8 and AWS provider 6.66.0 remain pinned. Independently review upstream releases, source and vulnerabilities prior to enterprise promotion. A checksum is not itself a signature or provenance attestation.

### 4.2 Baseline and mechanism

The tested configuration is in `security/agentsh/server.yaml` (JSON syntax, a valid YAML subset). It sets strict `landlock-only` security mode, minimum mode, no degraded sandbox, explicit Landlock and seccomp user-notify execve/file/Unix socket enforcement. FUSE, eBPF, cgroups, ptrace, network interception, proxy and DLP are not enabled for this gate. This is intentional: a claim of eBPF or full-mode enforcement would be false. The launcher requires Linux, Landlock, seccomp user-notify and capability drop in the actual unprivileged diagnostic, then independent effective-denial probes.

The policy at `security/agentsh/policies/heph-gate11.yaml` explicitly scopes files, commands, argv, Unix socket operations and environment. Network rules are forward-looking intent; the configured network interception is disabled, so do not treat those rules as enforced direct network policy. Direct TCP connect is permitted by Landlock for existing AWS SDK and provider calls; binding is restricted. Do not assume the absence of an AWS API grant prevents all local network activity.

Do not change security mode, set allow_degraded, broaden path patterns, or remove a failing probe to get a green check. Document the missing capability and use an approved compatible Linux host.

### 4.3 Every invocation has an admission check

`launch.py` is the operator management-plane entry, not model-owned code. Its whitelist accepts only existing fixed Gate 07–10 commands and `gate11-check`; thread commands require a fixed-format ID. It verifies pinned binaries and protected paths, serializes entry using an operator lock, prepares a fresh guard run directory, obtains the native capability report, validates configuration with the actual AgentSH CLI and starts the monitor as `heph`.

A synthetic canary is readable and writable by the same user outside the sandbox. The positive baseline ensures a denial inside cannot be attributed simply to Linux DAC or a missing file. A genuine `agentsh wrap` starts the trusted Python probe, which tests:

- Positive temporary file read, create and unlink in approved work space.
- Positive pinned Terraform version command.
- Direct forbidden canary read and write refused with EACCES/EPERM.
- Direct Unix control socket connection and key-file read refused.
- Session key absent from the wrapped environment.
- An unapproved utility execution refused.
- Harmless `terraform apply -help` refused at execve, **not** an actual apply.
- A permitted fixed Python child remains unprivileged and its direct file read and attempted grandchild command are refused.

The launcher compares the exact probe checks, session identifier and effective-deny records from AgentSH. File, Terraform command and Unix socket event categories must be present for the same session. Only then does it wrap the actual `entry.py heph ...` Python invocation, which executes the existing Gate 10 code in-process. Terraform and provider processes are descendants. This is materially different from placing only one Terraform call behind a facade while the surrounding Python process remains unrestricted.

The guard is stopped upon command completion. Local logs, diagnostic report, and probe decision are under `/var/log/heph/gate11/run-.../`, and run data under `/var/lib/heph/gate11/guard/run-.../`. Failed admission does not call the LLM. Monitor loss after admission and all possible mid-run failures are not established as fully fail-closed by the offline tests; Gate 13 must test this.

## 5. Install source and verify offline

Extract the Gate 11 ZIP into the existing repository root **after Gates 01–10**, keeping earlier code. It is an incremental source archive, not a complete project and not a bundled runtime binary.

```text
security/agentsh/
  entry.py
  launch.py
  server.yaml
  policies/heph-gate11.yaml
scripts/operations/
  agentsh_release.py
  fetch_gate11_agentsh.py
  build_gate11_release.py
  rotate_gate11_release.py
scripts/validation/
  gate11_check.py
  gate11_runtime_check.py
tests/unit/test_gate11.py
patches/gate11-agentsh.patch
gates/
  gate11.md
  gate11-testing.md
```

Patch touches only inherited release builder, bootstrap executable permissions, and cloud-init launcher/directory setup. Review first; reconcile if local files differ.

~~~bash
git status --short
git apply --check patches/gate11-agentsh.patch
git apply patches/gate11-agentsh.patch

uv venv --python 3.12 .venv-gate11
uv pip install --python .venv-gate11/bin/python --require-hashes --only-binary :all: \
  -r runtime/requirements.lock \
  -r runtime/gate05-requirements.lock \
  -r runtime/gate10-requirements.lock
source .venv-gate11/bin/activate
python scripts/operations/fetch_gate11_agentsh.py
~~~

Run the actual compiler on an approved Linux x86-64 development host, not a Mac's native shell expecting Linux ELF to execute. The fetcher checks the full archive before the extraction below. Use the same reviewed repo in a disposable Linux environment if building from macOS.

~~~bash
mkdir -p .heph/gate11/native
tar -xzf .heph/gate11/download/agentsh_0.20.6_linux_amd64.tar.gz \
  -C .heph/gate11/native agentsh agentsh-unixwrap
chmod 0755 .heph/gate11/native/agentsh .heph/gate11/native/agentsh-unixwrap
.heph/gate11/native/agentsh --version
python scripts/validation/gate11_check.py --agentsh-dir .heph/gate11/native
python -m unittest discover -s tests/unit -v
python -m unittest discover -s tests/security -v
~~~

Expected `GATE11_OFFLINE_PASS` with 14 tests; total merged unit/security suite 234 + 41 = 275. This is not a live acceptance pass. See `gate11-testing.md`. Add .heph/ and .venv-gate11/ to local Git exclude if not ignored; don't commit credentials, state, plans, release binaries, IDs, logs or local config. Commit reviewed source through normal change control.

## 6. Human-operated release rotation

Gate 11 uses the same digest-bound release rotation as Gate 10. The instructions below concern the **human management-plane installation**, not an automated workload apply. The old Gate 10 runtime EC2 instance and its encrypted root volume will be destroyed and recreated. This loses previous local plans; retain only approved sanitized evidence. Do not use this procedure for a stateful production instance. Do not clear or reseed the managed workload Terraform state; verify that it remains the Gate 09 initial empty state. Stop if it is not empty or a lock exists.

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
python scripts/operations/rotate_gate11_release.py prepare-target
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
cat .heph/gate11/target.json
git check-ignore .heph/gate11/target.json
~~~

If git check-ignore fails, add .heph/ and .venv-gate11/ to local Git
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
python scripts/operations/build_gate11_release.py \
  --target-file .heph/gate11/target.json \
  --catalog-revision "$CATALOG_REVISION" \
  --provider-zip .heph/gate09/provider/terraform-provider-aws_6.66.0_linux_amd64.zip \
  --agentsh-archive .heph/gate11/download/agentsh_0.20.6_linux_amd64.tar.gz

export RELEASE_SHA256=REPLACE_WITH_ACTUAL_BUILD_SHA256
export RELEASE_FILE="$PWD/.heph/gate11/$RELEASE_SHA256.tar.gz"
git check-ignore "$RELEASE_FILE"
~~~

The trusted build verifies and includes the two selected AgentSH executables and upstream license. It uses all three hash-locked dependency files and Linux x86-64 Python 3.12 wheels, plus the original pinned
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
python scripts/operations/rotate_gate11_release.py pause
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate11-pause.tfplan
terraform -chdir="$RT" show gate11-pause.tfplan
~~~

Expected: 0 add, 0 change, **1 destroy** (module.runtime.aws_instance.runtime[0]).
Root disk deletion follows the existing instance lifecycle. No endpoint,
security group, S3 bucket, policy or other resource deletion. If any other
resource change appears, stop and reconcile. Do not use targeted destroy or
forceful state manipulation to make the count fit. Reconfirm account,
default workspace and the exact reviewed saved plan before applying.

~~~bash
python scripts/validation/gate01_check.py
terraform -chdir="$RT" apply -input=false gate11-pause.tfplan
~~~

Wait until the old instance terminates and its ENI is gone. The endpoints
remain active and billable. The rotate command independently verifies the
paused baseline; if eventual consistency causes a failure, wait and
recheck. Do not broaden permissions to get past the check.

### 6.5 Rotate the two local configurations

~~~bash
python scripts/operations/rotate_gate11_release.py rotate --release-file "$RELEASE_FILE"
python scripts/validation/gate04_check.py --config-check
~~~

This command performs read-only AWS verification and local configuration
writes only; it does not apply infrastructure. It rechecks the current
sealed IAM, old release and paused network, recomputes the expected
target from the verified workload baseline, reads the target and verifies the catalog pin/content and provider ZIP inside
the new archive, verifies the pinned AgentSH binaries and its new object checksum and recompiles the
identity with only the release digest changed. Local backups under
.heph/gate11/ are created exclusively. The two local rewrites are not a
transaction. If any step fails, stop and inspect backups and actual
cloud state. Do not rerun blindly, reset state or apply with mismatched
digests. Restore reviewed matching config only after checking the actual
IAM and endpoint state; never restore an old policy during a live rotation.

### 6.6 Review and apply exact policy changes

Identity first; only the runtime permission boundary and inline grants
should change, with discovery/planner/verifier/deployment unchanged.

~~~bash
terraform -chdir="$ID" plan -input=false -lock-timeout=30s -out=gate11-identity.tfplan
terraform -chdir="$ID" show gate11-identity.tfplan
~~~

Expected 0 add, 2 change, 0 destroy: aws_iam_policy.boundary["runtime"]
and aws_iam_role_policy.grants["runtime"]. Only the exact release
object ARN in the allow and/or matching deny outside the approved object
should change. Review model and role permissions and quarantine.
Only after these checks:

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate03_check.py --config-check
terraform -chdir="$ID" apply -input=false gate11-identity.tfplan
python scripts/validation/gate03_check.py
~~~

Now rotate the S3 gateway endpoint policy while launch=false:

~~~bash
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate11-endpoint.tfplan
terraform -chdir="$RT" show gate11-endpoint.tfplan
~~~

Expected 0 add, 1 change, 0 destroy:
module.runtime.aws_vpc_endpoint.s3, exact release object only.
Planner state/lock rules, route tables and endpoint attachments unchanged.
No runtime instance, no network opening.

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" apply -input=false gate11-endpoint.tfplan
~~~

IAM and endpoint policy propagation can take time. Stop on any unexpected
change or policy mismatch. Always review saved plans before applying;
this lab does not authorize arbitrary Terraform operations.

### 6.7 Relaunch the private runtime

~~~bash
python scripts/validation/gate04_check.py --enable-launch
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate11-launch.tfplan
terraform -chdir="$RT" show gate11-launch.tfplan
~~~

Expected one EC2 add only (same private placement, same profile, approved
AMI, IMDSv2, encrypted root, no public IP, digest-bound verified release).
Review and apply only the exact plan.

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" apply -input=false gate11-launch.tfplan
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

Do not run these commands on production; use the approved Gate 04 sandbox account and existing SSM access. No workload deployment. First check cloud-init and the non-root user.

~~~bash
sudo cloud-init status --wait
sudo test -f /etc/heph/bootstrap-complete
id heph
sudo stat -c '%a %U %G %n' /usr/local/bin/heph \
  /var/lib/heph/gate11 /var/lib/heph/gate11/workspace \
  /var/lib/heph/gate11/forbidden /var/log/heph/gate11
sudo /opt/heph/runtime/bin/agentsh --version
sudo -u heph env -i PATH=/opt/heph/runtime/bin:/usr/bin:/bin \
  /opt/heph/runtime/bin/agentsh detect -o json
~~~

Review detected Linux features and policy configuration. Do not run `heph.py` directly, use an unguarded previous wrapper, or manually supply an AgentSH key. The only supported Gate 11 runtime route is the fixed sudo launcher.

### 7.1 No-cloud positive and negative probe

~~~bash
sudo /usr/local/bin/heph gate11-check
~~~

Expected only **if the native checks truly pass**:

~~~json
{
  "status": "GATE11_PROBE_PASS",
  "probe_session_id": "(actual session ID)",
  "policy_sha256": "(actual policy SHA-256)",
  "config_sha256": "(actual rendered config SHA-256)",
  "config_template_sha256": "(actual config template SHA-256)",
  "denials_observed": ["file", "socket", "terraform_args"],
  "approval_granted": false,
  "deployment_authorized": false,
  "audit_integrity": "LOCAL_UNVERIFIED"
}
~~~

No model or cloud calls. A real syscall returning EPERM or EACCES alone is insufficient: the launcher requires the effective denial categories and session correlation in upstream events. If capability, server startup, probe or audit fails, **stop**. Read the root-protected reports and investigate, without weakening the policy. No automatic unguarded fallback.

An additional safe operator-admission negative check (no model calls):

~~~bash
sudo /usr/local/bin/heph apply
~~~

Expected `GATE11_BLOCKED: UNAPPROVED_COMMAND`, exit 2. This checks operator admission, not the kernel; `gate11-check` tests kernel behavior. A non-root invocation of the launcher must also be rejected.

### 7.2 Actual guarded Gate 10 workflow

Once admission passes, run the independent live acceptance checker as an operator. It invokes the root launcher three times and does **two billable model calls** during workflow start; do not run unless that is acceptable. A new enforcement probe precedes each command. No Terraform apply.

~~~bash
sudo /usr/bin/python3 -I -B \
  /opt/heph/runtime/scripts/validation/gate11_runtime_check.py
~~~

The checker first exercises admission. Then it requests one private Ubuntu 24.04 instance with t3.micro, 30 GiB encrypted EBS, IMDSv2 and monitoring. It expects a real Gate 09 Terraform plan through the wrapped Gate 10 process, 2 model-node attempts and 1 plan-node attempt. It resumes the saved thread in a distinct wrapped process and verifies matching IDs and hashes and unchanged attempt counts.

Expected transitions:

```text
GATE11_PROBE_PASS
PLAN_VALIDATED
AWAITING_APPROVAL
GATE11_LIVE_EXECUTION_PASS; scoped probe coverage, no apply
```

Final result must preserve both flags:

```json
{
  "approval_granted": false,
  "deployment_authorized": false
}
```

If any step fails the checker emits `GATE11_LIVE_ACCEPTANCE_BLOCKED`. Investigate safely; a previously completed model call may still incur cost. Do not retry automatically; inspect checkpoint and planner evidence. Do not enable deployment.

### 7.3 Inspect independent evidence

Use approved operator access. The run directories and audit files may contain sensitive command, path or infrastructure metadata. List only names first.

~~~bash
sudo ls -ld /var/log/heph/gate11/run-*
sudo ls -l /var/log/heph/gate11
~~~

Select a specific run from the command's actual timestamps/session and inspect its `capabilities.json`, `probe.json`, `decision.json`, `audit.jsonl` and `server.log` locally. Failed runs may not have all files. Correlate session and policy/config hashes, then verify actual AgentSH event type, effective denial and path/argv. Expect direct Python read/write, denied exec, and denied Unix socket categories. Avoid uploading raw logs; redact and retain approved summaries. Raw audit is not independently signed. Do not confuse a protected copy with tamper-proof origin.

Back on the operator workstation, verify prior Gate 09 empty workload state and matching initial S3 version/ETag:

~~~bash
python scripts/operations/seed_gate09_state.py
aws s3api head-object --profile "$AWS_PROFILE" --region "$HEPH_REGION" \
  --bucket "$STATE_BUCKET" --expected-bucket-owner "$HEPH_EXPECTED_ACCOUNT_ID" \
  --key dev/managed/ec2/terraform.tfstate
python scripts/validation/gate03_check.py
python scripts/validation/gate04_check.py
~~~

The model/planner may write its isolated plan workspace and temporary approved S3 lock, but no workload resource is to be created, modified or destroyed. No persistent state mutation, no active deployment role, no unexpected IAM or network drift.

## 8. Troubleshooting and recovery

| Symptom | Required response |
|---|---|
| KERNEL_ENFORCEMENT_UNAVAILABLE | Review Linux kernel, LSM configuration and seccomp-notify capabilities as heph. Stop; use approved compatible EC2 image/kernel. |
| AGENTSH_PIN_MISMATCH | Reject the runtime and verify the release artifact and approved digest on the management plane. Never skip hash verification. |
| AGENTSH_POLICY_INVALID | Compare against pinned upstream config schema and version. Review changes through source control. |
| GUARD_START_FAILED or GUARD_NOT_READY | Inspect root-protected server log and Unix-socket creation. A loopback HTTP listener does not satisfy readiness. |
| CANARY_BASELINE_FAILED | Check synthetic file and socket access as the same unprivileged UID. Never count a default DAC denial as a verified guard denial. |
| ENFORCEMENT_PROBE_FAILED | Inspect actual child stderr and native capabilities via operator evidence; failure is not permission to bypass. |
| DENIAL_AUDIT_MISSING | Verify version-specific event schema, session and effective decisions; stop if evidence cannot be collected. |
| Plan cannot initialize under confinement | Check exact catalog/provider path, Terraform argv, temporary socket and file policy. Review minimal targeted policy correction, rebuild and rerun every probe; no broad allow-all. |
| Unexpected cloud effect or state drift | Stop operation, preserve evidence, quarantine via approved human operations. Do not automatically repair or force unlock. |

A failed preflight can leave a protected diagnostic directory. A process termination or audit capture failure may leave guard run data or an ephemeral key in a private directory; keep the instance isolated and inspect with the operator. Do not delete live session state or reuse stale guard keys. Clean up only confirmed stopped runs after retention review. Preserve approved sanitized evidence before runtime replacement. Gate 10 checkpoint is local to the old runtime; rotating the EC2 instance destroys its root disk.

## 9. Definition of Done

Offline phase:

- [ ] Previous Gate 01–10 source intact; reviewed Gate 11 patch applied.
- [ ] Upstream archive and executable pins match; native config and policy validators pass.
- [ ] Gate 11 unit tests and cumulative unit/security suite pass.
- [ ] Digest-bound release built and reviewed, without changing cloud grants.

Live phase, mandatory before labeling Gate 11 passed:

- [ ] Operator-reviewed rotation; only expected management-plane changes.
- [ ] Unprivileged native capability diagnostic meets strict baseline.
- [ ] No-cloud positive checks succeed; every safe negative probe returns effective denial.
- [ ] Session-correlated AgentSH audit shows file/execve/Unix-socket denials.
- [ ] Unsupported operator command rejected before execution.
- [ ] Actual wrapped Python workflow makes expected real Bedrock calls and Terraform plan through provider; separate wrapped resume is successful.
- [ ] No duplicate model/plan effects on resume, no workload apply, no cloud state drift, no deployment permission.
- [ ] Root-protected redacted evidence retained; limitations explicitly recorded.
- [ ] No degraded mode accepted, no bypass used.

If the live gate cannot pass, record **BLOCKED** and the failure category rather than marking it complete.

## 10. Student interview discussion

1. What is the difference between a Pydantic schema, a LangGraph transition rule, an OS execution policy and an IAM permission boundary?
2. Why must an agent's interpreter and descendants be monitored, not just a Terraform wrapper?
3. Why is a same-UID positive baseline important to the validity of the denial probe?
4. Why is a command called `terraform` not an adequate allow rule without scoped arguments?
5. Why does a native capability diagnostic matter even when a policy compiles?
6. What does the test actually establish about audit integrity and supervisor isolation? What is not yet established?
7. How can an agent be autonomous in reasoning yet have zero authority to deploy?
8. Where does an independently reviewed infrastructure policy (Checkov/OPA) fit relative to AgentSH and Pipelock?

Interview demonstration: show the actual denial evidence, then show a valid plan and a resumed thread at the approval boundary. The security control should deny dangerous capability without preventing authorized work. Explain the residual limitations honestly.

## 11. Next step

**Gate 12 — Pipelock: the network/data boundary.** In Gate 11, HEPHAESTUS learns what it may execute and access locally. Gate 12 constrains the channels through which it communicates. Gate 13 joins them and tests bypass resistance. Together they lead toward an execution boundary suitable for a real enterprise agentic infrastructure design, rather than trusting prompts to enforce permissions.

## References

- AgentSH upstream project and pinned release: https://github.com/canyonroad/agentsh/releases/tag/v0.20.6
- AgentSH documentation: https://docs.agentsh.org/
- Pinned source for configuration, security mode and event structures: https://github.com/canyonroad/agentsh/tree/v0.20.6
- Linux Landlock: https://docs.kernel.org/userspace-api/landlock.html
- HEPHAESTUS architecture, threat model and Gates 04, 08, 09, 10 remain governing project references.
