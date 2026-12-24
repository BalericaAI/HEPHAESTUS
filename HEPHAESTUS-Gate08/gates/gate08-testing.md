# Gate 08 — Engineering Verification Record

## Observed results

| Check | Observed result |
|---|---|
| Merge Gates 02–07, apply previous patches, apply Gate 08 incremental patch | PASS |
| Gate 08 unit and integration fixtures | 34/34 PASS |
| Gate 07 regression | 32/32 PASS |
| Gate 06 regression | 39/39 PASS |
| Gate 05 regression | 59/59 PASS; 10 exported schema baselines verified |
| Gates 03/04 regression | 19/19 PASS |
| Total Python automated checks | 183/183 PASS |
| Exact reviewed-commit catalog check | PASS against a locally created synthetic Git review fixture |
| Fixture construction | PASS; actual six-file configuration, selection and file manifest generated |
| Terraform 1.14.8 fmt -check -recursive | PASS |
| Native child-module init -backend=false -lockfile=readonly | PASS; hashicorp/aws 6.66.0 installed, reported signed by HashiCorp |
| Rendered root init with backend disabled and readonly lock | PASS; local ./module resolved and pinned provider reused from local installed mirror |
| Native Terraform validate (module and rendered root) | BLOCKED: provider local RPC socket permission denied |
| Native Terraform test (3 mocked plan runs) | BLOCKED before tests ran: provider local RPC handshake failed |
| Hash-locked release build, 12 Python dependencies | PASS; synthetic target and source commit only |
| Release archive inspection, embedded catalog and bootstrap extraction | PASS |
| Installed vendored imports and embedded catalog verification (nonproduction fixture mode) | PASS |
| Packaged CLI help and Terraform binary version | PASS; identity, heartbeat, discover, reason, catalog, render; Terraform 1.14.8 linux_amd64 |

## Synthetic build evidence

- Test catalog Git revision: 74bc1825b1bb695db42a8b5510f62d5b75c6c747
- Catalog manifest SHA-256: 009a5a52ec5945ba68f7431ecd859544aeb8e1bc1ed96a9deb49fb29bd81dfbe
- Module SHA-256: deae87e8eb81dc2b2cdf094ed52d6c4b193225121f4a42aba2b05e9a808bd2f1
- Test configuration SHA-256: af3806a00162a77140f270e8aa0ffe7833ae055654867d8415d6e9f773656c26
- Built archive SHA-256: 714ef9fd114f6a96364eb03466121b0df725bcb439978ffb52847d2ff8fdfc53
- Archive size: 47,600,243 bytes

The fixture Git revision and test artifact digests are not the student's
approved repository commit, real target, or approved production release.
Build a fresh release after independent review of the actual checkout.
The large test archive and provider binary are not included in the merge ZIP.
The root-init check reused the signed-origin provider from a local unpacked
mirror; Terraform reported the mirror install as unauthenticated, with the
reviewed dependency lock in readonly mode. Do not infer a separate provider
signature verification at the mirror stage.

## Native checks blocked

The Terraform CLI and exact versioned provider were installed successfully.
Terraform CLI trace showed the provider process starting and then the error
"listen unix ...: socket: operation not permitted." Consequently the
provider schema could not be loaded and no mocked plan tests ran.
Do not report native validate or Terraform test as passed. Run the supplied
credential-free workstation commands under a supported local provider RPC
environment. Do not disable or bypass the host security boundary.

## Coverage

- Exact fixed catalog source/version, metadata and constraints; byte-level
  SHA-256, changed provider lock, manifest tampering, duplicate entries,
  hidden overrides, symlinks, extra/missing files and rehashed unapproved
  content relative to the original pin.
- Actual Git blob comparison against a full commit; branch names and
  working-tree tampering rejected.
- Rebinding scope, inventory freshness, correlation, original parameters
  and approved subnet/SG/AMI; strict synthetic-name constraints.
- Module selection and exact six-file deterministic rendering; no arbitrary
  module URL, provider path, credentials, user data, arbitrary HCL or
  mutable control settings; content-manifest tamper detection.
- Two Gate 07 model calls with the actual earlier collector against stubbed
  data; zero additional calls for selection/rendering; catalog rejected
  before inference; ambiguous requests stop.
- Existing Gate 05 workflow contracts accept MODULE_SELECTED then
  CONFIG_GENERATED and no plan; earlier regressions remain passing.

No actual Bedrock models or AWS services were called, no real state was
read or written, no real cloud Terraform plan ran, and no workload or
management resources were changed by this engineering verification.
Native validation, mocked module tests, reviewed actual release rotation
and the student's live acceptance are outstanding. Do not mark the live
gate accepted based only on offline checks.
