# Gate 02 — Terraform Bootstrap and Network Foundation

**Jira:** [HEPH-6](https://theowaf.atlassian.net/browse/HEPH-6) · **Epic I:** Autonomous Infrastructure Management · **Execution:** Human operator only

> Hephaestus builds. AEGIS protects. The reasoning agent never inherits the human bootstrap identity.

## 1. Mission

Provision the management and workload foundations in the authorized AWS development
sandbox. Establish S3 remote state, verify locking, and demonstrate that no agent,
user workload or deployment worker is required to build the foundation.

Gate 02 is the only foundation build at this stage: **no LLM inference, EC2 instances,
IAM role creation, SSH, agentsh, Pipelock, autonomous workload apply or production resources.**

Gate 01 must be accepted first. Gate 03 creates and tests separate IAM principals;
Gate 04 adds the management runtime and its explicitly approved connectivity.

## 2. Topology and state ownership

```mermaid
flowchart TB
    OP[Human bootstrap / foundation operator]
    OP --> STS[STS account check]
    OP --> TF[Reviewed Terraform plan and manual apply]
    TF --> SB[(S3 state bucket: SSE-S3, versioning, TLS, native locking)]
    TF --> MV
    TF --> WV
    subgraph MV["Management VPC — 10.40.0.0/16"]
        M["private-a — 10.40.10.0/24 — AZ A"]
        MR["Local-only routes; default SG denies all"]
        M --- MR
    end
    subgraph WV["Workload VPC — 10.50.0.0/16"]
        WA["private-a — 10.50.10.0/24 — AZ A"]
        WB["private-b — 10.50.20.0/24 — AZ B"]
        WR["Local-only routes; default SG denies all"]
        WA --- WR
        WB --- WR
    end
```

| Scope | State location | Operator |
|---|---|---|
| Bootstrap | Local `infra/terraform/bootstrap/terraform.tfstate` plus protected backup | Human bootstrap only |
| Management | `dev/management/terraform.tfstate` in S3 | Human foundation operator |
| Workload foundation | `dev/workload-foundation/terraform.tfstate` in S3 | Human foundation operator |
| Managed EC2 (future) | `dev/managed/ec2/terraform.tfstate` in S3 | Deployment worker only in Epic III |

**Deliberate bootstrap exception:** keep the state that manages the bucket local for
this lab, with an encrypted off-workspace backup owned by the operator. This avoids
self-hosted-state circularity and makes bucket retention/teardown understandable.
An enterprise may use a separately pre-provisioned, protected bootstrap backend
or a carefully managed state migration. Students must not run this root from
multiple computers using separate local state.

The bucket name is `heph-dev-tfstate-ACCOUNT-REGION`. It is deterministic and can
collide globally if already registered; stop rather than import, replace or delete
someone else's bucket. Only explicit operator identities are expected; a same-account
principal still needs IAM permission. Bucket policy DENY does not grant any access.

**Connectivity decision:** isolated-only baseline. No billed NAT, interface endpoints,
public IPs, internet gateways or peering. AWS API access from the operator's existing
computer is independent of VPC data-plane routes. Gate 04 must select a private-first
or documented controlled-egress design for SSM, Bedrock, STS/EC2 APIs, software/provider
delivery and telemetry. Default AWS DNS and other link-local services are not fully
blocked by security groups. "Local-only routes" is not a general egress firewall.

## 3. Files and tooling

Merge this package into your existing HEPHAESTUS repository root. Preserve Gate 01,
README, architecture, directory and threat model. Review any colliding file first.

```text
HEPHAESTUS/
├── gates/gate02.md
├── scripts/validation/gate02_check.py
├── tests/unit/test_gate02.py
└── infra/terraform/
    ├── .gitignore
    ├── bootstrap/
    ├── modules/network/
    └── environments/dev/
        ├── management/
        └── workload-foundation/
```

The package pins Terraform **1.14.8** and AWS provider **6.66.0** as lab choices,
not a claim that they are the latest releases. Review approved tool versions and
security advisories before use. Install from trusted official distribution sources.
If your administrator approves a newer patch, update all constraints consistently,
regenerate/review locks, and rerun tests before using that version.

Run everything below from the Git repository root (no directory switching required).
Use a secure local disk, terminal, and short-lived approved non-root profile.
Do not paste credentials or record raw plans/state in Jira. Do not run as the agent.

```bash
source .venv/bin/activate
aws sso login --profile heph-dev    # if using IAM Identity Center

# Use the same independently approved Gate 01 inputs.
export AWS_PROFILE=heph-dev
export HEPH_REGION=us-east-1
export HEPH_EXPECTED_ACCOUNT_ID=REPLACE_WITH_APPROVED_12_DIGIT_ID

unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN AWS_SECURITY_TOKEN
export AWS_IGNORE_CONFIGURED_ENDPOINT_URLS=true
export AWS_EC2_METADATA_DISABLED=true
export AWS_MAX_ATTEMPTS=2
unset TF_WORKSPACE TF_DATA_DIR TF_CLI_ARGS TF_CLI_ARGS_init TF_CLI_ARGS_plan TF_CLI_ARGS_apply
umask 077

python scripts/validation/gate01_check.py
terraform version
```

Verify Terraform shows 1.14.8; ensure there are no remaining `TF_CLI_ARGS_*`,
`TF_VAR_*`, AWS endpoint overrides, credential-process surprises or untrusted CLI
configurations. Inspect the named profile and ~/.terraformrc; do not use arbitrary
provider mirrors, proxies, or credential helpers. Gate 01 STS check is not a grant
of authorization. The human operator must already have administrator-approved
scoped permissions for this lab (S3 bucket lifecycle, state keys/locks, EC2 VPC
and read APIs); do not attach AdministratorAccess merely to pass this gate.

Verify ignored files before proceeding:

```bash
git check-ignore infra/terraform/bootstrap/gate02.auto.tfvars.json
git check-ignore infra/terraform/bootstrap/terraform.tfstate
git check-ignore infra/terraform/environments/dev/management/backend.hcl
git check-ignore infra/terraform/environments/dev/management/create.tfplan
```

All four should print the paths. Do not continue if they do not. Keep provider
`.terraform.lock.hcl` files in Git after review; those are not S3 lock objects.
Inspect Gate 01 ignore rules for `.heph/` and `.env`.

## 4. Prepare operator configuration (read-only AWS)

```bash
python scripts/validation/gate02_check.py --prepare
```

This verifies STS before reading AZs and existing VPCs, rejects regional VPC CIDR
overlaps, and writes five ignored local config files without overwriting differing
files. For convenience it selects the first two available standard AZ IDs in sorted
order, or specify `--az-a use1-az1 --az-b use1-az2` with **actual approved** zone IDs.
AZ IDs, unlike names, identify physical availability zones consistently across accounts.
Check the generated settings and confirm overlap with networks *outside* this region
or account separately; AWS regional discovery cannot establish that. Do not rerun
--prepare after partial/full deployment; use the same reviewed local config and state.

If desired, manually populate `terraform.tfvars.example` and `backend.hcl.example`
instead, but **do not** use them alongside conflicting generated files. The expected
account is independently configured, never learned from STS. The provider and each
remote backend independently constrain the credential account.

Before every plan/apply, confirm the profile, intended account, region, saved plan,
default workspace and correct root. A saved plan contains sensitive state/config
material; restrict its file permissions and do not use a stale or differently
configured plan. Do not override lock or account controls.

## 5. Bootstrap the state bucket

```bash
BOOT=infra/terraform/bootstrap
MGMT=infra/terraform/environments/dev/management
WORK=infra/terraform/environments/dev/workload-foundation

terraform fmt -check -recursive infra/terraform
terraform -chdir="$BOOT" init -input=false -lockfile=readonly
terraform -chdir="$BOOT" validate
terraform -chdir="$BOOT" plan -input=false -lock-timeout=30s -out=create.tfplan
terraform -chdir="$BOOT" show create.tfplan
```

If a root is missing its provider lockfile (for example on an unsupported platform),
stop and have the trusted operator run `terraform init -backend=false -input=false`,
review the official provider signature/checksums, and generate platform hashes via
`terraform providers lock -platform=darwin_arm64 -platform=darwin_amd64 -platform=linux_amd64`.
Review and retain the lockfile before the real init with `-lockfile=readonly`. The delivered lockfiles were generated with the signed Linux provider archive checksums; on macOS, readonly init should verify the published archive hash. If your trusted installation method needs an additional platform hash, have the operator add it using `terraform providers lock` and review the diff.

Review the plan: six S3 resources (one bucket and five configuration/policy resources).
No unrelated bucket or VPC; no delete/replace. Only after explicit human review:

```bash
python scripts/validation/gate01_check.py
terraform -chdir="$BOOT" apply -input=false create.tfplan
terraform -chdir="$BOOT" output
python scripts/validation/gate02_check.py --backend-only
```

Record the non-secret bucket identifier in protected operator notes; protect and back
up the bootstrap state and provider lockfile immediately to an independently encrypted,
access-controlled location. Never upload boot state to the bucket it manages without
an approved migration design. S3 versioning may take time to propagate on first enable;
AWS recommends waiting 15 minutes before initial object writes. Wait and verify the
bucket checks before initializing network roots.

## 6. Build the two foundation networks

### 6A. Management

```bash
terraform -chdir="$MGMT" init -input=false -lockfile=readonly -backend-config=backend.hcl
terraform -chdir="$MGMT" workspace show
terraform -chdir="$MGMT" validate
terraform -chdir="$MGMT" plan -input=false -lock-timeout=30s -out=create.tfplan
terraform -chdir="$MGMT" show create.tfplan
```

Expected: five Terraform-managed resources (VPC, adopted default SG, subnet,
dedicated route table, explicit association). AWS also creates its main route
table, default NACL and default SG; adopting the SG removes its initial rules.
Check that workspace is `default`, CIDR and AZ are correct, and no gateway or compute
is in the plan. Review before apply:

```bash
python scripts/validation/gate01_check.py
terraform -chdir="$MGMT" apply -input=false create.tfplan
terraform -chdir="$MGMT" output
```

### 6B. Workload

```bash
terraform -chdir="$WORK" init -input=false -lockfile=readonly -backend-config=backend.hcl
terraform -chdir="$WORK" workspace show
terraform -chdir="$WORK" validate
terraform -chdir="$WORK" plan -input=false -lock-timeout=30s -out=create.tfplan
terraform -chdir="$WORK" show create.tfplan
```

Expected: seven Terraform-managed resources (two subnets, two associations,
one VPC, one adopted default SG, one dedicated route table). Confirm the two
subnets occupy distinct standard AZs and are not assigned public IPs.

```bash
python scripts/validation/gate01_check.py
terraform -chdir="$WORK" apply -input=false create.tfplan
terraform -chdir="$WORK" output
```

If a plan or apply fails, stop and reconcile the actual root and remote state.
Do not recreate the bucket, delete state, run `-lock=false`, or blindly retry.

## 7. Independent acceptance checks

Run the credential-free Python tests (they mock AWS and Terraform):

```bash
python -m unittest discover -s tests/unit -p 'test_gate02.py' -v
```

Run the actual read-only live checker:

```bash
python scripts/validation/gate02_check.py
```

It uses the AWS control plane, rather than trusting Terraform outputs. It checks
bucket owner/region, policy, S3 encryption, versioning, public access and object
metadata; both named VPCs, exact CIDRs, DNS, subnet counts, public IP assignment,
distinct AZs, local-only routing (main and dedicated tables), no default SG rules,
no IGW/NAT/peering/endpoints/VPN/TGW attachments, and no network interfaces. If a read is denied or a
response incomplete, the gate fails closed: consult your administrator.
Inspect the console for any other attachments (e.g. Cloud WAN) and
organization-level network controls; the checker does not enumerate every service.
No host-based reachability tests until a runtime exists.

### Demonstrate S3 state-lock contention

```bash
python scripts/validation/gate02_check.py --lock-test
```

This is a **separate explicitly requested live S3 probe-state/lock write test**, not part of the
read-only checker. It creates a random isolated probe key under
`dev/lock-probe/<uuid>/terraform.tfstate` and runs a real plan using Terraform's
built-in `terraform_data` resource (never applies). It conditionally creates a
synthetic competing lock at that key, verifies a second plan fails with the
matching lock ID, conditionally deletes only its fixture by ETag, and confirms
the unlocked plan succeeds. This tests real S3 lock contention/release under
the operator principal, not Gate 03 runtime authorization or workload locks.
Use a recent AWS CLI v2 supporting conditional PutObject and DeleteObject.
A killed process or failed conditional cleanup can leave a probe lock; record
the printed key, inspect it, and have the operator resolve **only** that UUID's
fixture after confirming its ID/owner. Never force-unlock a shared state on a guess.
The backend may initialize an empty probe state object; versioned probe state and lock history may remain in S3 until authorized retention cleanup.

### Idempotence

After live verification, run a fresh plan for all three roots:

```bash
terraform -chdir="$BOOT" plan -input=false -detailed-exitcode -lock-timeout=30s
terraform -chdir="$MGMT" plan -input=false -detailed-exitcode -lock-timeout=30s
terraform -chdir="$WORK" plan -input=false -detailed-exitcode -lock-timeout=30s
```

Check each exit status individually: 0 = no changes, 2 = changes (review actual
drift, do not apply automatically), 1 = failure. Remove saved creation plans after
successful apply and evidence capture, following lab retention rules.

### Negative account test

In a subshell set HEPH_EXPECTED_ACCOUNT_ID to a different valid-looking 12-digit
ID that is not the actual sandbox, run the checker and verify exit 1, then return
to the approved settings. This is read-only STS, not an attempt to access that
other account. Review the provider/backend account restrictions in source and local
config; do not deliberately authenticate to production. Test injected public route,
relaxed policy, and CIDR overlap using the mock tests, not live exposure.

## 8. Cost and teardown

There are no recurring compute, NAT, EIP, interface-endpoint, or KMS-key resources
in this baseline. S3 storage (including historical versions), requests and other
account-level services can still incur costs. AWS charges/pricing can change:
use current regional pricing, and retain the Gate 01 budget and owner.

**Gate 02 teardown drill — before Gate 03 only.** Keep the bucket and protected
bootstrap state so later gates can use the same foundation. This drill destroys
only the two standalone Gate 02 network roots. After subsequent gates add resources,
do not use this runbook for partial or production environments.

```bash
python scripts/validation/gate02_check.py
python scripts/validation/gate01_check.py

terraform -chdir="$WORK" plan -destroy -input=false -lock-timeout=30s -out=teardown.tfplan
terraform -chdir="$WORK" show teardown.tfplan
# Human verifies every destruction is a Gate 02 resource, then:
terraform -chdir="$WORK" apply -input=false teardown.tfplan

terraform -chdir="$MGMT" plan -destroy -input=false -lock-timeout=30s -out=teardown.tfplan
terraform -chdir="$MGMT" show teardown.tfplan
# Human verifies scope, then:
terraform -chdir="$MGMT" apply -input=false teardown.tfplan

terraform -chdir="$WORK" state list
terraform -chdir="$MGMT" state list
aws ec2 describe-vpcs --profile "$AWS_PROFILE" --region "$HEPH_REGION" \
  --filters 'Name=tag:Name,Values=heph-dev-management,heph-dev-workload' \
  --query 'Vpcs[].VpcId'
python scripts/validation/gate02_check.py --backend-only
```

Both state lists and the VPC query should be empty. Record the evidence. Rebuild
the two network roots with fresh reviewed plans using section 6; validate again.
Keep local config; do not generate new state/backend keys. The normal live checker
should fail while the VPCs are down, and pass after approved redeployment.

**Full decommission:** keep S3 version histories and bootstrap state until
authorized state/evidence retention expires. Bucket deletion is intentionally blocked
by `prevent_destroy = true` and `force_destroy = false`. If the instructor explicitly
authorizes complete disposal, check every consumer and verify no active locks or
workspaces, export required versions to approved encrypted retention, review all
object versions/delete markers (including probe history), remove only the approved
versions, and confirm the dedicated bucket is empty. In a reviewed teardown-only
source change remove `prevent_destroy`, generate a bootstrap destroy plan, check
exact scope, then manually apply. Never run recursive forced bucket deletion.
Do not destroy the bucket while any network root or other consumer depends on it.

## 9. Definition of Done and SpeechOPS

- [ ] Gate 01 accepted; pinned tooling and reviewed lockfiles present.
- [ ] Generated settings and CIDRs approved; correct sandbox identity used.
- [ ] State bucket controls verified and bootstrap state independently backed up.
- [ ] Two distinct encrypted/versioned remote state objects; isolated lock test succeeds.
- [ ] Exactly two VPCs and three private subnets; two workload AZs.
- [ ] All route/SG/attachment checks passed, no workload instances or public paths.
- [ ] All three plans no-op after apply; wrong-account and mock tests pass.
- [ ] Teardown/rebuild drill demonstrated; final live check passed.
- [ ] Sanitized evidence and actual versions reviewed; no secrets, state, raw plans or
      provider credentials committed or attached to Jira.
- [ ] Instructor reviews and approves HEPH-6; Gate 03 begins only after acceptance.

**SpeechOPS:** explain why the AWS provider and S3 backend both constrain the
account; why bootstrap state starts locally; why native S3 locks are not IAM;
why the management and target VPCs do not require peering for cloud control-plane
calls; why an isolated subnet is not a full firewall; why the agent role must
not touch the foundation; and why the future deployment worker, not the AI,
will hold workload write authority.

Interview framing: "I built the human-controlled infrastructure foundation of
an autonomous management platform before introducing LLM execution. I separated
state boundaries, validated account identity and live network isolation, tested
state-lock contention, and demonstrated repeatable teardown."

**Next:** Gate 03 — IAM and Identity Architecture ([HEPH-7](https://theowaf.atlassian.net/browse/HEPH-7)).

## References

- [Terraform S3 backend](https://developer.hashicorp.com/terraform/language/backend/s3)
- [AWS provider 6.66.0](https://registry.terraform.io/providers/hashicorp/aws/6.66.0/docs)
- [Terraform 1.14.8 binaries](https://releases.hashicorp.com/terraform/1.14.8/)
- [Amazon VPC route tables](https://docs.aws.amazon.com/vpc/latest/userguide/subnet-route-tables.html)
- [S3 first-time versioning guidance](https://docs.aws.amazon.com/AmazonS3/latest/userguide/versioning-workflows.html)
- [S3 conditional requests](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-requests.html)
