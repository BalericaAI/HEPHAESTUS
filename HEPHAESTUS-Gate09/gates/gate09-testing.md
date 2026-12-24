# Gate 09 — Engineering Verification Record

## Verification performed

| Check | Result |
|---|---|
| Merge Gates 02–08 with earlier patches, check and apply Gate 09 patch | PASS |
| Gate 09 Python tests (contracts/fixtures, simulated SDK/Terraform responses and actual bounded-runner subprocess tests) | 52/52 PASS |
| Gate 08 regression | 34/34 PASS |
| Gate 07 regression | 32/32 PASS |
| Gate 06 regression | 39/39 PASS |
| Gate 05 regression | 59/59 PASS; 10 schema baselines verified |
| Gates 03–04 regressions | 19/19 PASS |
| Total Python automated tests | 235/235 PASS |
| Real Terraform 1.14.8, credential-free built-in terraform_data fixture | PASS: init, plan detailed exit 2, actual binary, show JSON 1.2 |
| Real Terraform reading synthetic v4 empty-state format | PASS: show -json accepted the state |
| Provider ZIP from exact official HTTPS release URL | PASS; checksum matched provider release checksums and existing approved lockfile |
| Actual packed-mirror init on synthetic Gate 08 root with backend disabled and readonly lock | PASS; local module plus AWS 6.66.0 ZIP installed |
| Native AWS provider validate | BLOCKED: local Unix socket denied by workspace |
| Production-shaped release build with 12 hash-locked dependencies, reviewed synthetic catalog commit/target and verified packed provider ZIP | PASS |
| Final archive digest, catalog/pin, provider ZIP/mirror config inspection, Gate 04 bootstrap extraction | PASS |
| Final extracted vendored Python imports, embedded catalog/provider digest, CLI and tool version | PASS |

The native built-in fixture used an isolated local working directory, no
AWS credentials, no external provider and no backend. Its only planned
resource was a terraform_data demonstration. It generated a genuine
Terraform saved plan and confirmed the actual version 1.14.8 JSON field
shape (including pass-status variable checks). It is not an EC2 plan or
an acceptance artifact and is not included in the package.

## Synthetic release and verified provider evidence

- Reviewed test catalog commit: 74bc1825b1bb695db42a8b5510f62d5b75c6c747
- Provider ZIP bytes: 186,871,360
- Provider ZIP SHA-256: 156fe7164a3d26ef6b35734c43e99fb198df90575ed897d1182b8e930b8cd523
- Final test release bytes: 231,676,605
- Final test release SHA-256: 575fe83dc2e53d94ae1a2408cdd316f898c45439c9b92252ef36c42a6c0c342d
- CLI: identity, heartbeat, discover, reason, catalog, render, plan.
- Toolchain: Terraform 1.14.8 linux_amd64, AWS provider 6.66.0.

This synthetic release digest is not an approved student/account
deployment. Build a fresh release with the actual approved target
and reviewed Git commit. The release binary and provider ZIP are not
included in the merge package; the verified workstation builder
fetches/packs them.

The local filesystem mirror installation used the original verified
ZIP and readonly dependency lock. Terraform reported it as
"unauthenticated" (local mirror without upstream signature metadata).
The verified exact ZIP hash matches the existing reviewed lock and
official release checksum list; no fresh independent signature check
on the private mirror is claimed.

## Plan-verifier coverage

- Initial empty state v4, serial 0, canonical UUID, state encryption
  and non-null version, exact account-owned S3 read and lock prefix.
- State version/ETag/byte hash comparison, rejection of nonempty or
  changed state and held lock; actual state write not performed.
- Fixed local-only provider, clean child environment, scoped backend
  and bound configuration hash; exact subprocess command allowlist.
- Actual test subprocesses verified bounded output, timeout, exit
  status interpretation and rejection of disallowed commands.
- One exact EC2 create, no imported/moved/other action, provider and
  resource address, exact known requested values, controls and tags.
- Unknown/changed critical settings, nonempty role/user data/key,
  extra planned resources, drift, failed/unknown checks and bad JSON.
- Working tree override/tamper, concurrency, stale inventory, changed
  binary, validation failure and private artifact publication.
- PlanArtifact/PlanSummary/receipt hash correlation and Gate 05
  workflow transition with the final backend-bound configuration hash.
- End-to-end synthetic report redacts private normalized records,
  never grants approval, and reports the correct saved artifact hash.

## Remaining live acceptance

The AWS provider process launched but the environment denied its
Unix RPC socket: "listen unix ...: socket: operation not permitted."
As in Gate 08, native AWS validation cannot complete in this
environment. No mocked AWS module tests or AWS EC2 plan were run here.
No AWS accounts were accessed, no actual Bedrock model request was
sent, no S3 state seed or lock was created and no cloud resource was
created, modified or destroyed by this engineering verification.

The human must perform Gate 08 native tests, review the actual
source, seed only a previously nonexistent empty managed state,
rotate the actual disposable runtime, run prior control-plane
checks and execute the actual live Gate 09 checker in SSM. The
planner's backend/API compatibility, actual provider field
representation, state/lock lifecycle, and live saved plan acceptance
are outstanding. Retain the sanitized summary, verify the exact
binary hash and independently verify the state and cloud baseline
before marking Gate 09 accepted. Do not broaden IAM or weaken
the verifier to get a pass.
