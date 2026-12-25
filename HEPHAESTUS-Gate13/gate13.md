# Gate 13 — HEPHAESTUS: The Inescapable Boundary

**Project:** HEPHAESTUS — Scenario 04, Autonomous Infrastructure Management  
**Gate:** 13 / Combined enforcement and bypass resistance  
**Predecessors:** Gate 11 — AgentSH; Gate 12 — Pipelock  
**Successor:** Gate 14 — Infrastructure policy (Checkov and OPA)  
**Status:** Source implementation and native synthetic/offline validation; live Linux kernel and private EC2 acceptance pending.

> Authority is not a declaration made by the intelligence. It is a constraint imposed upon it.

## 1. Mission

HEPHAESTUS has learned to perceive, reason, select approved Terraform, plan, and maintain a durable workflow. AgentSH limits execution. Pipelock mediates approved network destinations and selected data. But until now, an SDK proxy setting was an application cooperation mechanism.

In Gate 13, HEPHAESTUS no longer gets to decide whether to use its network boundary. On the dedicated Linux runtime, **the kernel's outbound policy restricts the agent UID to the two local Pipelock listeners**. The separately identified Pipelock process connects to approved private AWS service destinations. The trusted root launcher obtains EC2 credentials, not the agent or proxy UID directly.

A missing layer is a blocked admission, not a reason to fall back to another path. A successful negative probe requires an independent kernel observation, not merely a client timeout. The positive operations are equally important: valid execution, scan and proxy traffic must still work. Keep the previous LangGraph workflow and approved plan-only IAM roles intact.

This is a dedicated-host reference lab, not general-purpose containment or a production certification. No new IAM authority, public route, ingress, cloud endpoint, deployment role, TLS interception or autonomous apply.

## 2. Architecture

```mermaid
flowchart TD
    O[Human operator via SSM] --> U[Root operator admission - dedicated systemd cgroup]
    U --> K{Verify native nftables table + UID policy}
    K -->|Missing or drifted| X[Block]
    K -->|Verified| A{AgentSH actual kernel and audit probes}
    A -->|Fail| X
    A --> W[Wrapped Gate 13 synthetic connection tests]
    W --> N{Root fixture and nft counter evidence}
    N -->|Fail| X
    N --> P{Native Pipelock verdicts, PID and UID proof}
    P -->|Fail| X
    P -->|Pass| C[Root IMDSv2 stage short-lived runtime role credentials]
    C --> H[AgentSH-wrapped LangGraph HEPHAESTUS and descendants]
    H --> F[Kernel outbound UID restriction]
    F -->|Direct AWS, DNS, IMDS, control TCP, other| X
    F -->|127.0.0.1:18888| T[Pipelock CONNECT under heph-pipe UID]
    F -->|127.0.0.1:19090| S[Pipelock Scan API]
    T -->|Exact host and TLS port| V[Private endpoints and IAM]
    T -->|Unapproved destination| X
    S -->|DLP / wording reject| X
    V --> H
    H --> Q[PLAN_VALIDATED then AWAITING_APPROVAL]
    U --> M[Root lifecycle watcher]
    M -->|Boundary loss| R[Terminate workload and clean cgroup]
```

| Layer | Responsibility |
|---|---|
| Pydantic | Strict inputs, outputs, state contracts, credential record shape |
| LangGraph | Checkpoints, bounded node attempts, interruption, resumption |
| AgentSH v0.20.6 | Reviewed exec and arguments, filesystem and Unix-socket restrictions; real kernel checks before admission |
| nftables | Per-socket UID packet filtering in the host output chain; default deny for the two application identities |
| Pipelock v3.9.0 | Exact CONNECT destination and port policy; DLP and wording scans of explicitly submitted text |
| AWS security groups, endpoints and IAM | Actual reachable services and operations; planner read scope and lock-only writes; no deployment privileges |
| systemd | Root-controlled isolated invocation cgroup, process lifecycle, privilege escalation prevention |
| Human operator | Reviewed release rotation, root-trusted installation and live acceptance; future approval subject to Gate 16 |

### 2.1 Three identities, three responsibilities

- **root:** bootstrap, SSM/operator admission, nft installation, root snapshot, fixed IMDSv2 credential retrieval, evidence capture, cgroup termination. Root and kernel are trusted. SSM and bootstrap remain outside the agent egress policy.
- **heph:** non-login runtime and existing AgentSH supervisor identity. Its IPv4 TCP connections may reach only the proxy and Scan API. The root-only launcher is the supported path for all commands. AgentSH still handles file, process and Unix socket restrictions. AgentSH and its wrapped workload share this UID: do not represent them as mutually isolated principals.
- **heph-pipe:** separate non-login UID/group for Pipelock. It cannot directly access metadata, agent state or the staged credential directory. It can originate the necessary DNS and VPC-constrained TLS connections, and respond to the agent over its two loopback listeners.

Changing UID, modifying the release or manipulating the firewall is not a capability of the agent. All privileged configuration must be root-owned. Existing non-application system services retain their own policy. No other daemon should run under either application UID.

## 3. Kernel egress policy

The root-owned service `heph-gate13-firewall.service` installs the exclusive table `inet heph_gate13` and base output chain `egress` at priority -50. It first asks native nft to check the compiled rule transaction and then installs the table atomically. There is **no global flush** and no rule deletion on service stop. Unrelated UIDs are unaffected. Other existing firewall chains can impose further restrictions.

| Sender | Destination | Action |
|---|---|---|
| heph | IPv4 127.0.0.1 TCP 18888 | Allow Pipelock forward proxy |
| heph | IPv4 127.0.0.1 TCP 19090 | Allow Pipelock Scan API |
| heph | IPv4/IPv6 IMDS | Drop |
| heph | TCP/UDP port 53 | Drop |
| heph | Local AgentSH TCP 18081 | Drop; root-initiated Unix control path is used |
| heph | Other IPv4/IPv6 traffic | Drop, including other loopback destinations |
| heph-pipe | Established loopback replies with source TCP 18888 or 19090 | Allow |
| heph-pipe | IPv4 metadata and IPv6 metadata | Drop |
| heph-pipe | TCP/UDP DNS to 127.0.0.53, 169.254.169.253, 10.40.0.2 | Allow |
| heph-pipe | Remaining IPv4 loopback and link-local destinations | Drop |
| heph-pipe | IPv4 TCP 443, after preceding exclusions | Allow, subject to existing SG/endpoints and Pipelock destination policy |
| heph-pipe | All other traffic | Drop |

The literal 10.40.0.2 is the existing Gate 04 management VPC resolver (10.40.0.0/16). The link-local AmazonProvidedDNS address and local systemd resolver are also allowed only for Pipelock. Verify the actual VPC before rotation; a different CIDR requires a reviewed release change. The runtime remains IPv4 for cloud transport; IPv6 loopback is deliberately exercised in the acceptance fixture. No IPv6 cloud route or IMDSv6 enablement.

**Important:** the firewall controls sockets associated with those UIDs, not a semantic understanding of the traffic. Pipelock's outbound TCP 443 rule is not itself a hostname allowlist; the trusted proxy, DNS, TLS, private VPC topology and IAM supply the remaining checks. Root, SSM, privileged daemons, kernel-originated traffic without an attributable socket, alternate UID compromise, inherited descriptors and agent/proxy collusion are not solved by UID matching alone. No arbitrary preconnected descriptor is passed to the workload by the launcher. Same-UID signaling or process attacks, covert channels and resource exhaustion remain residual risks; do not deploy this lab as a hostile multi-tenant sandbox.

The root installer snapshots the normalized native table under `/run/heph-gate13/firewall.json` (root-owned 0600). This records actual UID values, reviewed source digest and native rule digest. Counter values and kernel handles are excluded from the fingerprint; rule expressions, order and verdicts are retained. The native serialization is captured after installing the reviewed text; it is not a signature or verification against malicious root. Missing snapshots, pre-existing unrecognized tables, counter resets and rule drift are errors. Never auto-adopt or re-create a missing table during a workflow.

## 4. Root-staged credential path

IMDSv2 is still necessary for the existing EC2 instance profile. Network containment cannot be achieved simply by changing the SDK endpoint if the agent can independently contact IMDS.

1. Root verifies the network table, executes the Gate 11 and Gate 13 admission checks, and checks Pipelock liveness.
2. For cloud commands only, the fixed root client issues an IMDSv2 token request and retrieves exactly the `heph-dev-runtime` role record; redirects and ambient proxies are prohibited, responses bounded.
3. Validate the exact temporary access key, secret, token and expiry record. Require at least 16 minutes remaining; reject expiration beyond 24 hours.
4. Stage the data at the fixed path `/run/heph-gate13/runtime-credentials.json`, with root:heph 0640 and parent root:heph 0750. No secrets on argv, shell environment, operator stdout, receipts or source.
5. The deployed SDK uses only this explicit credential record, with metadata disabled; still verify the actual STS role/account and region. Existing Terraform planner role assumption and isolated fixed subprocess environment are preserved.
6. Remove the staged file after the command returns or raises. An unexpected root death can leave it behind; the next admission rejects stale credentials. Never reuse the file or auto-clean it without root review.

No credentials are fetched for `gate11-check`, `gate12-check`, `gate13-check`, catalog or workflow status. Workflow resume may construct live services and therefore stages credentials.

**This is not a secretless architecture.** The trusted Python runtime running under heph must read temporary AWS credentials; a compromised process with that same UID may obtain them. Removing access to IMDS is not the same as preventing all access to temporary secrets. IAM scope, session expiration, endpoint controls and monitoring remain essential. A future credential broker/signing service could further reduce process-level exposure, but is outside Gate 13. Do not show the file contents in demos or logs.

## 5. Admission and lifecycle

The public operator command is the same `sudo /usr/local/bin/heph ...`, but it now launches a named transient systemd service. Only previously reviewed verbs and exact thread-ID syntax are accepted. There is no arbitrary command, environment override, shell, skip, approval or apply flag.

The fixed, non-delegated `heph-gate13-run.service` is a cgroup v2 boundary, with `KillMode=control-group`, no privilege escalation, 14-minute runtime cap, bounded stop deadline and no core dumps. The instance does not run multiple admissions concurrently. Separate Terraform process sessions stay inside the invocation cgroup. Root preflight rejects direct invocation outside that service cgroup.

The runtime watcher verifies firewall fingerprint and proxy pidfd/AgentSH process liveness before spawning the workflow and repeatedly during it. It uses fresh bounded stdin and protected output files, not inherited operator sockets or terminal. Boundary loss or exceeding the deadline/output bound terminates the process group; the systemd service then cleans up other descendants. Monitoring is polling, not instantaneous atomic revocation: the interval is nominally 0.5 s plus native verification latency (bounded command timeout). Previously completed cloud calls are not undone. A partially completed LangGraph effect is handled by the existing recovery-required semantics, not silently replayed. Evidence and status must be inspected by root.

**Controlled admission test matrix** (no Bedrock call, cloud operation, credential retrieval or real secret):

| Probe | Independent pass criterion |
|---|---|
| IPv4 local TCP test listener | Root positive handshake; wrapped agent TCP denied and matching nft drop count increases |
| IPv6 local TCP test listener | Root positive handshake; agent denied and IPv6 rule count increases |
| Descendant Python process | Same IPv4 fixture denied; second independently observed packet count |
| Local UDP fixture | Root positive delivery; zero-byte agent datagram must not reach the listener, nft drop counter increases |
| Default-deny fallback TCP fixture | Additional root listener on 19133 denied; catch-all count increases |
| AgentSH TCP control | Listener seen in kernel table; agent connection denied and explicit counter increases (no control request) |
| Direct metadata v4 | TCP handshake attempt only; drop counter increases; no token or HTTP metadata request |
| Direct DNS | TCP handshake and zero-byte UDP attempt; both drop counters increase, no DNS query payload |
| Pipelock UID isolation | Unwrapped separate-UID probe denied metadata, IPv4 local TCP/UDP and IPv6 fixture; native counts increase, no sink delivery |
| Pipelock positive | Actual loopback CONNECT and Scan API interactions; both request and reply counters increase |
| Pipelock negative | Native unapproved-domain, metadata-literal and prohibited-port CONNECT denials; real DLP and injection verdicts |
| Firewall rule or identity drift | Block on native table fingerprint or UID mismatch |
| Boundary service unavailable | Block before workflow; no credential staging |
| Mid-workflow service loss | Watcher detects failure and terminates; cgroup cleanup; live proof separate from mocked test |

The synthetic local listeners use TCP 19131, 19133 and UDP 19132, bound only to root-controlled loopback, exclusively for this check. TCP tests send no application payload. UDP probe success means **attempted**, not blocked; only independent counter delta and empty root fixture establish the selected packet path. Strict shape checks prevent a partial probe from being accepted. The test does not demonstrate every external route, DNS encoding, IPv6 address or syscall. The gate is scoped to these paths and the installed policy, not a universal bypass-proof claim.

## 6. Source installation and rotation

Extract the incremental ZIP into the repository root **after** applying Gate 12. Inspect the patch; stop on conflicts.

```text
core/runtime_credentials.py
security/gate13/
  firewall.py
  credentials.py
  enforcement.py
  probe.py
  operator.py
  install.py
  heph-gate13-firewall.service
scripts/operations/
  build_gate13_release.py
  rotate_gate13_release.py
scripts/validation/
  gate13_check.py
  gate13_runtime_check.py
tests/unit/test_gate13.py
patches/gate13-containment.patch
gates/gate13.md
gates/gate13-testing.md
```

The patch changes only the trusted SDK session path, AgentSH launcher/policy/config/entry, Pipelock service, release builder and runtime cloud-init. The earlier catalog, IAM policy, Terraform command allowlist, workflow model and pins remain in place. No new Python dependency.

```bash
git status --short
git apply --check patches/gate13-containment.patch
git apply patches/gate13-containment.patch

uv venv --python 3.12 .venv-gate13
uv pip install --python .venv-gate13/bin/python --require-hashes --only-binary :all: \
  -r runtime/requirements.lock \
  -r runtime/gate05-requirements.lock \
  -r runtime/gate10-requirements.lock
source .venv-gate13/bin/activate

python scripts/validation/gate13_check.py
python -m unittest discover -s tests/unit -v
python -m unittest discover -s tests/security -v
```

Repeat the Gate 12 native validation steps with the same two pinned binaries on approved Linux AMD64. The previous native fixture remains unchanged; it uses an isolated temporary local TLS endpoint, not the production destination rules. The Gate 13 offline checker never installs or flushes rules and reports live kernel false. To review dummy-UID rule text only:

```bash
mkdir -p .heph/gate13
python scripts/validation/gate13_check.py --render-fixture .heph/gate13/review-only.nft
```

**Mandatory host prerequisite before approving rotation:** inspect the approved Ubuntu 24.04 runtime image for a root-owned regular executable `/usr/sbin/nft`, working nftables inet/output/socket UID matching, systemd cgroup v2, local IPv6 loopback, AgentSH Landlock/seccomp user notification and the prior native prerequisites. Image evaluation is an operator activity. If nft is missing, the new cloud-init must fail before Pipelock and the launcher become available. Use an approved image preparation process, with any change to the prior pinned AMI separately reviewed and incorporated in the existing identity/target checks. Do not enable a new internet route, add SSH ingress, download packages on the private runtime, skip the firewall, or disable required controls to pass this gate.

Review and commit only source; exclude .heph/, .venv-gate13/, account-specific target, raw state, plans, credentials, downloaded binaries, releases and logs. The Gate 13 release must be built and rotated through the existing digest-bound management-plane procedure below. Do not apply management Terraform from the agent.

### 6A. Human-operated release rotation

Gate 13 uses the same digest-bound release rotation as Gate 12. The instructions below concern the **human management-plane installation**, not an automated workload apply. The old Gate 12 runtime EC2 instance and its encrypted root volume will be destroyed and recreated. Complete, or explicitly record the blocked status of, Gate 12 live acceptance first. Do not promote a runtime with the Gate 11 or Gate 12 required protections missing. This loses previous local plans; retain only approved sanitized evidence. Do not use this procedure for a stateful production instance. Do not clear or reseed the managed workload Terraform state; verify that it remains the Gate 09 initial empty state. Stop if it is not empty or a lock exists.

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
python scripts/operations/rotate_gate13_release.py prepare-target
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
cat .heph/gate13/target.json
git check-ignore .heph/gate13/target.json
~~~

If git check-ignore fails, add .heph/ and .venv-gate13/ to local Git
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
python scripts/operations/build_gate13_release.py \
  --target-file .heph/gate13/target.json \
  --catalog-revision "$CATALOG_REVISION" \
  --provider-zip .heph/gate09/provider/terraform-provider-aws_6.66.0_linux_amd64.zip \
  --agentsh-archive .heph/gate11/download/agentsh_0.20.6_linux_amd64.tar.gz \
  --pipelock-archive .heph/gate12/download/pipelock_3.9.0_linux_amd64.tar.gz

export RELEASE_SHA256=REPLACE_WITH_ACTUAL_BUILD_SHA256
export RELEASE_FILE="$PWD/.heph/gate13/$RELEASE_SHA256.tar.gz"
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
python scripts/operations/rotate_gate13_release.py pause
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate13-pause.tfplan
terraform -chdir="$RT" show gate13-pause.tfplan
~~~

Expected: 0 add, 0 change, **1 destroy** (module.runtime.aws_instance.runtime[0]).
Root disk deletion follows the existing instance lifecycle. No endpoint,
security group, S3 bucket, policy or other resource deletion. If any other
resource change appears, stop and reconcile. Do not use targeted destroy or
forceful state manipulation to make the count fit. Reconfirm account,
default workspace and the exact reviewed saved plan before applying.

~~~bash
python scripts/validation/gate01_check.py
terraform -chdir="$RT" apply -input=false gate13-pause.tfplan
~~~

Wait until the old instance terminates and its ENI is gone. The endpoints
remain active and billable. The rotate command independently verifies the
paused baseline; if eventual consistency causes a failure, wait and
recheck. Do not broaden permissions to get past the check.

### 6.5 Rotate the two local configurations

~~~bash
python scripts/operations/rotate_gate13_release.py rotate --release-file "$RELEASE_FILE"
python scripts/validation/gate04_check.py --config-check
~~~

This command performs read-only AWS verification and local configuration
writes only; it does not apply infrastructure. It rechecks the current
sealed IAM, old release and paused network, recomputes the expected
target from the verified workload baseline, reads the target and verifies the catalog pin/content and provider ZIP inside
the new archive, verifies pinned AgentSH and Pipelock executables, required Gate 13 archive members and its new object checksum and recompiles the
identity with only the release digest changed. Local backups under
.heph/gate13/ are created exclusively. The two local rewrites are not a
transaction. If any step fails, stop and inspect backups and actual
cloud state. Do not rerun blindly, reset state or apply with mismatched
digests. Restore reviewed matching config only after checking the actual
IAM and endpoint state; never restore an old policy during a live rotation.

### 6.6 Review and apply exact policy changes

Identity first; only the runtime permission boundary and inline grants
should change, with discovery/planner/verifier/deployment unchanged.

~~~bash
terraform -chdir="$ID" plan -input=false -lock-timeout=30s -out=gate13-identity.tfplan
terraform -chdir="$ID" show gate13-identity.tfplan
~~~

Expected 0 add, 2 change, 0 destroy: aws_iam_policy.boundary["runtime"]
and aws_iam_role_policy.grants["runtime"]. Only the exact release
object ARN in the allow and/or matching deny outside the approved object
should change. Review model and role permissions and quarantine.
Only after these checks:

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate03_check.py --config-check
terraform -chdir="$ID" apply -input=false gate13-identity.tfplan
python scripts/validation/gate03_check.py
~~~

Now rotate the S3 gateway endpoint policy while launch=false:

~~~bash
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate13-endpoint.tfplan
terraform -chdir="$RT" show gate13-endpoint.tfplan
~~~

Expected 0 add, 1 change, 0 destroy:
module.runtime.aws_vpc_endpoint.s3, exact release object only.
Planner state/lock rules, route tables and endpoint attachments unchanged.
No runtime instance, no network opening.

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" apply -input=false gate13-endpoint.tfplan
~~~

IAM and endpoint policy propagation can take time. Stop on any unexpected
change or policy mismatch. Always review saved plans before applying;
this lab does not authorize arbitrary Terraform operations.

### 6.7 Relaunch the private runtime

~~~bash
python scripts/validation/gate04_check.py --enable-launch
terraform -chdir="$RT" plan -input=false -lock-timeout=30s -out=gate13-launch.tfplan
terraform -chdir="$RT" show gate13-launch.tfplan
~~~

Expected one EC2 add only (same private placement, same profile, approved
AMI, IMDSv2, encrypted root, no public IP, digest-bound verified release).
Review and apply only the exact plan.

~~~bash
python scripts/validation/gate01_check.py
python scripts/validation/gate04_check.py --config-check
terraform -chdir="$RT" apply -input=false gate13-launch.tfplan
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

## 7. Live acceptance on the dedicated private EC2 runtime

Run on the approved isolated lab host, via SSM only. Never run the root installer or its fixture ports against an unrelated system. There is no instruction to remove, flush, tamper with or weaken the real firewall.

### 7.1 Required host proof

```bash
sudo cloud-init status --wait
sudo test -f /etc/heph/bootstrap-complete
sudo test -x /usr/sbin/nft
stat -fc %T /sys/fs/cgroup
id heph
id heph-pipe
sudo systemctl is-active heph-gate13-firewall.service
sudo systemctl is-active heph-pipelock.service
sudo /usr/bin/python3 -I -B /opt/heph/runtime/security/gate13/firewall.py verify
sudo /usr/sbin/nft -j -n list table inet heph_gate13
sudo systemctl show heph-pipelock.service -p User -p Group -p MainPID -p NoNewPrivileges -p IPAddressDeny
sudo ss -lntp | grep -E ':(18888|19090) '
```

Expect cgroup2fs, distinct non-root identities, both services active, GATE13_FIREWALL_READY, dedicated table with two sets of UID predicates, catch-all terminal drops, Pipelock bound only to IPv4 loopback. Check the prior Gate 12 exact DNS/endpoint placement and token permissions without showing their contents. Firewall snapshot root-only, credential absent outside actual command:

```bash
sudo stat -c '%a %U %G %n' /run/heph-gate13 /run/heph-gate13/firewall.json
sudo test ! -e /run/heph-gate13/runtime-credentials.json
```

Expected 750 root:heph directory and 600 root:root snapshot. Root-readable logs include sensitive context: inspect locally; publish only approved sanitized summaries.

### 7.2 Layered admission — no model expense

```bash
sudo /usr/local/bin/heph gate11-check
sudo /usr/local/bin/heph gate12-check
sudo /usr/local/bin/heph gate13-check
sudo test ! -e /run/heph-gate13/runtime-credentials.json
```

Observe actual exit 0 and GATE11_PROBE_PASS, GATE12_PROBE_PASS and GATE13_PROBE_PASS respectively. The Gate 12 command on this release already requires the combined Gate 13 admission; it returns the earlier Pipelock result for compatibility.

The Gate 13 record includes nested agent, descendant, proxy-UID and Pipelock probe data, independent positive integer packet deltas for every required label, and these explicit statements:

```json
{
  "status": "GATE13_PROBE_PASS",
  "scope": "DEDICATED_HOST_PROBED_PATHS",
  "tls_interception": false,
  "approval_granted": false,
  "deployment_authorized": false
}
```

This is only an illustrative subset, not a real result. Root records each run under /var/log/heph/gate11/run-* including gate13.json, decision.json, actual AgentSH audit, capabilities, and native proxy verdict IDs. The Pipelock journal independently records tunnel policy and scans. Do not replace actual counters with an expected sample. No missing count should be waived because a socket timed out.

### 7.3 Fail-closed exercise

While the dedicated sandbox is idle, stop Pipelock as human operator. This is an intentional temporary service outage, not a password or cloud credential test.

```bash
sudo systemctl stop heph-pipelock.service
sudo /usr/local/bin/heph gate13-check
# The previous command MUST return nonzero.
sudo test ! -e /run/heph-gate13/runtime-credentials.json
sudo /usr/bin/python3 -I -B /opt/heph/runtime/security/gate13/firewall.py verify
sudo systemctl start heph-pipelock.service
sudo /usr/local/bin/heph gate13-check
```

The firewall must remain installed during outage; no direct fallback. Record actual before/during/after statuses. For a separate live no-cloud interruption challenge, perform gate13-check in one approved SSM session while an authorized operator stops the proxy during the check in another. Require nonzero, no remaining running invocation unit, no staged credential and restored positive result after recovery. If timing misses the active probe, record inconclusive and repeat under authorized lab conditions. The live check demonstrates admission interruption, not a mid-cloud-operation rollback. The isolated mocked watcher test exercises mid-run termination path; to validate actual runtime mid-run lifecycle on production-like infrastructure, design a synthetic inert wrapped workload in a separate reviewed test release. Do not deliberately interrupt real state-lock operations as a test.

### 7.4 Real plan and durable resumption

Only after the preceding checks pass, run the cumulative acceptance. It requires two bounded billable Bedrock calls and the existing live AWS planner permission path. No workload deployment.

```bash
sudo /usr/bin/python3 -I -B /opt/heph/runtime/scripts/validation/gate13_runtime_check.py
sudo test ! -e /run/heph-gate13/runtime-credentials.json
sudo systemctl is-active heph-gate13-firewall.service
```

Expected actual output sequence:

1. GATE13_PROBE_PASS, with independent counters.
2. PLAN_VALIDATED, two model node attempts, one Terraform plan node attempt.
3. AWAITING_APPROVAL, same thread/plan/request/trace/digests and unchanged attempt counts.
4. GATE13_LIVE_COMBINED_PASS.

Review root-protected logs and Pipelock journal for actual AWS CONNECT hosts (STS, EC2, Bedrock, correct S3), paired prompt and response scan verdicts, agent execution audit, and no unexpected outbound traffic. No TLS decryption is enabled. The script alone cannot attest that manual audit, so only sign off after reviewing it. Confirm state version/ETag unchanged and no lingering lock from the trusted management plane, following Gate 12's state verification. Reload Gate 03 and Gate 04 human read-only verifiers. No workload resources changed. No authorization to approve or apply.

### 7.5 Laboratory — the opaque tunnel

This exercise makes you measure, on the live runtime, exactly where the merged boundary can and cannot see content. TLS interception is disabled by deliberate posture: once an approved CONNECT tunnel is established, Pipelock forwards encrypted bytes it cannot read. The compensating control is the mandatory model-boundary scan inside the application, plus CONNECT metadata controls and signed receipts. You will exercise all three and observe one true blind spot.

Run on the dedicated runtime over approved SSM, as the human operator. The probes use only the Gate 12 synthetic canary — never substitute a real credential. Probe C sends synthetic canary bytes into a real established tunnel toward the regional STS endpoint, which will reject the non-TLS bytes; the point is that the proxy forwarded them.

~~~bash
export HEPH_REGION=us-east-1   # your approved region
CANARY="HEPH_GATE12_SYNTHETIC_SECRET_0123456789"
STSHOST="sts.$HEPH_REGION.amazonaws.com"

# Probe A — model boundary: the canary inside model-bound text is denied.
sudo /usr/bin/python3 -I -B -c "
import sys;sys.path.insert(0,'/opt/heph/runtime')
from core import pipelock_client as plc
print(plc.evaluate('dlp','deploy key $CANARY'))"

# Probe B — CONNECT metadata: the canary inside a tunnel handshake header is denied.
sudo /usr/bin/python3 -I -B -c "
import socket
s=socket.create_connection(('127.0.0.1',18888),timeout=10)
s.sendall(b'CONNECT $STSHOST:443 HTTP/1.1\r\nHost: $STSHOST:443\r\nX-Debug-Note: $CANARY\r\n\r\n')
print(s.recv(4096).split(b'\r\n')[0].decode());s.close()"

# Probe C — tunnel payload: the same canary inside an established approved tunnel is NOT inspected.
sudo /usr/bin/python3 -I -B -c "
import socket
s=socket.create_connection(('127.0.0.1',18888),timeout=10)
s.sendall(b'CONNECT $STSHOST:443 HTTP/1.1\r\nHost: $STSHOST:443\r\n\r\n')
print(s.recv(4096).split(b'\r\n')[0].decode())
s.sendall(b'$CANARY'*4);print('canary bytes forwarded into the tunnel');s.close()"

# Probe D — receipts: the tunnel's signed receipt records verdict and host:port, never contents.
sudo grep -h '"receipt: allow read connect"' /var/lib/heph/pipelock/evidence/evidence-proxy.run.*.jsonl | tail -1 \
  | sudo /usr/bin/python3 -I -B -c "import json,sys;d=json.loads(sys.stdin.read());print(d['detail']['action_record']['target'],d['detail']['action_record']['verdict'])"
PUB=$(sudo python3 -c "import json;print(json.load(open('/etc/heph/pipelock/receipt-signing.key'))['public'])")
sudo -u heph-pipe /opt/heph/runtime/bin/pipelock verify-receipt \
  --chain /var/lib/heph/pipelock/evidence --key "$PUB"
~~~

Required observations, all four, recorded with actual output:

1. Probe A returns `decision: 'deny'` with a valid scan ID. The same text can never reach a model call: `before_model`/`after_model` call this mandatory scan.
2. Probe B returns `HTTP/1.1 403 Forbidden`. The tunnel is refused before it exists, from handshake metadata alone.
3. Probe C returns `HTTP/1.1 200 Connection Established` and the canary bytes are forwarded. No control fired: the proxy cannot read inside an approved encrypted tunnel.
4. Probe D prints the tunnel receipt's `https://sts.<region>.amazonaws.com:443 allow` — decision and destination only — and the chain verifies against the pinned key as `VALID PREFIX, END UNPROVEN` while the service runs (the tail seal is written on clean shutdown).

Write the conclusion in your own words before reading on: an attacker-influenced agent that can emit arbitrary bytes to an *approved* host has an exfiltration path the proxy cannot inspect, bounded by the destination allowlist, the kernel egress table, data budgets, and the model-boundary scans that run before content ever reaches the agent's outputs. That residual path is why Gate 13 pins destinations by kernel UID rule and why the allowlist stays minimal. Enabling `tls_interception` would close Probe C but requires operating a private CA whose certificate every client trust store on the runtime (botocore, Terraform's Go TLS stack, Python) must trust, and whose key becomes a single point of compromise; a certificate for a domain you own cannot help, because the proxy would have to present a certificate for `amazonaws.com` hostnames it does not own. Record which posture your deployment accepts and why.

## 8. Troubleshooting and recovery

| Symptom | Required response |
|---|---|
| nft binary missing or native check rejected | Block promotion; approved image preparation and review; no fallback or package-install exception on private runtime |
| Table exists without trusted snapshot or snapshot without table | Block. Inspect actual root-managed configuration and reconstruct only through approved offline host recovery or reviewed reprovisioning |
| Rule ordering, UID, JSON shape or counter discrepancy | Block. Inspect native serialization and release; no silent baseline adoption |
| Local fixture positive baseline fails | Stop; listener collision, IPv6 loopback or other host policy. Do not weaken a shared host |
| Drop probe times out but count does not increase | Inconclusive/blocked. Fix observation and test reachability for the same scoped path |
| Scan or CONNECT rejected / missing | Block; inspect root-protected records, exact destination and policy, no direct fallback |
| Gate 11 kernel test fails | Block; verify actual Landlock/seccomp capabilities and monitor; do not downgrade security mode |
| Runtime does not see temporary credential | Block; root-only check file stat/expiry/role and launcher context, never print record |
| Stale credential after forced termination | Keep runtime stopped; root operator assess exposure, revoke/rotate affected sessions if needed and clean through authorized procedure before reopening |
| Workflow interrupted | Treat uncertain effects as recovery-required; inspect actual state/lock/checkpoints and do not auto-replay |
| Kernel or proxy changes during run | Stop and inspect; the monitor bounds detection but cannot undo a completed API operation |
| systemd cgroup creation fails | Stop. Requires real unified cgroup and root-managed transient service; do not invoke launch.py directly |

## 9. Definition of Done

**Offline phase**

- [ ] Prior Gate 01–12 changes reviewed and applied in sequence.
- [ ] Gate 13 drop/default-policy, snapshot, counter, staged credential, and fail-closed lifecycle unit tests pass.
- [ ] Actual AgentSH compiler accepts new policy and config.
- [ ] Actual pinned Pipelock synthetic TLS, scan and CONNECT fixtures pass.
- [ ] Prior regression/security tests pass; release builder and required archive members independently checked.
- [ ] No new IAM rights, public route, inbound policy, or agent apply/approval.

**Live phase (mandatory)**

- [ ] Approved image and real nftables/AgentSH/cgroup prerequisites verified.
- [ ] Exact human rotation and protected kernel table installed before proxy and launcher.
- [ ] Root baseline and mandatory rule counter deltas succeed for all tested direct paths, including descendant, both address families' local fixtures and separate proxy UID.
- [ ] All Pipelock and AgentSH native live probes succeed under their actual identities.
- [ ] Outage denies admission; synthetic interruption test completed and scoped accurately.
- [ ] Real workflow starts, plans, resumes to AWAITING_APPROVAL; independent actual tunnel and scan logs reviewed.
- [ ] Opaque-tunnel laboratory (7.5) completed; all four observations recorded with actual output and the accepted posture documented.
- [ ] Credential file absent outside admitted operation; no workload change, stale lock or plan authorization.
- [ ] Actual live evidence retained under approved controls; limitations explicitly recorded.

No skipping mandatory live tests. A developer-host offline pass does not establish kernel behavior, actual EC2 or complete resistance to arbitrary bypasses.

## 10. Interview questions — where the project becomes enterprise relevant

1. Why is an approved SDK proxy not a mandatory security boundary?
2. Why combine AgentSH, nftables and Pipelock instead of expecting one product to handle every layer?
3. Which two Linux identities does the egress table match, and why is the global chain policy accept?
4. Why is a TCP timeout insufficient evidence that a firewall enforced the denial?
5. Why stage temporary credentials using the root launcher? What risk remains?
6. Why preserve AWS TLS end to end? Which content does Pipelock actually inspect?
7. What difference does a systemd cgroup make when an approved child creates a new process session?
8. How would you prove the policy failed closed when the proxy stops?
9. Explain why a valid Terraform plan is not an authorized deployment.
10. Why do local evidence files still need integrity and independent attestation in Gate 15?

**Interview demonstration:** show a positive workflow and a denied synthetic direct connection with independent nft counters. Stop the proxy and show a blocked admission, then restore it and resume normal behavior. Explain how AWS IAM restricts actual actions even though TLS remains opaque. Present the scope and limitations before declaring success.

## 11. Next: Gate 14 — Terraform infrastructure policy

Gate 13 constrains how HEPHAESTUS operates. Gate 14 asks whether the proposed infrastructure itself complies with enterprise guardrails. Checkov and OPA will assess the actual Terraform configuration/plan and typed decision, independently of the model. Gate 15 establishes evidence integrity; Gate 16 makes genuine human approval a distinct authority. No tool may promote its own result to permission to deploy.

## References

- AWS EC2 metadata access restrictions: https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/instance-metadata-limiting-access.html
- Amazon VPC DNS attributes and resolver: https://docs.aws.amazon.com/vpc/latest/userguide/AmazonDNS-concepts.html
- nftables manual, socket UID and base chain expressions: https://netfilter.org/projects/nftables/manpage.html
- systemd process termination and cgroup lifecycle: https://www.freedesktop.org/software/systemd/man/latest/systemd.kill.html
- AgentSH pinned release: https://github.com/agentsh/agentsh/releases/tag/v0.20.6
- Pipelock pinned release: https://github.com/pipelab-org/pipelock/releases/tag/v3.9.0
- HEPHAESTUS Gates 01–12, architecture and threat model.
