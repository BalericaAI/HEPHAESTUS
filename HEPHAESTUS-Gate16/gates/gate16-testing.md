# Gate 16 — Validation record

**Project:** HEPHAESTUS / Mandate of the Forge  
**Test date:** 2026-12-24 (America/Chicago)  
**Scope:** offline engineering acceptance against an assembled Gate 01–15 fixture. No actual AWS calls, cloud changes, real approval, or workload deployment.

## Test environment and outcomes

| Check | Result | Coverage |
|---|---|---|
| Gate 16 validator | PASS: 60 tests | Real LangGraph fixture/checkpoints, canonical wire, actual OpenSSL Ed25519, real private directories/journal, mocked cloud and Terraform |
| Complete unit regression | PASS: 417 tests including Gate 16 | Previous gates plus new approval boundary |
| Complete security regression | PASS: 41 tests | Existing policy/enforcement contracts |
| Native AgentSH | PASS: 14 tests | Real native policy compiler, not live kernel enforcement |
| Native Pipelock | PASS: 18 tests and proxy/scan fixtures | Allow/deny, CONNECT, metadata and wrong-port rejection; TLS interception disabled |
| Native OPA / Checkov | PASS: 32 tests and native plan fixtures | Approved create passes; public IP and out-of-scope subnet denied |
| Overlay patch | PASS | `git apply --check` on an assembled clean Gate 15 fixture |
| Build, inspect and safe extraction | PASS | Real pinned native toolchain and hash-locked packages, explicit new root exporter, no off-host authority sources |
| Live root/SSM run | NOT RUN | Requires dedicated approved AWS sandbox |
| Live independent AWS reviewer and signed human mandate | NOT RUN | Requires human-operated approved reviewer role, separately controlled keys and heads |

Python 3.12, Linux, OpenSSL 3.5.10. Fixture AWS, Bedrock and Terraform interactions were mocked, including actual Botocore Stubber request/response shapes for the read-only reviewer. The native tool tests exercise actual executable behavior on synthetic plans/requests, separately from the fixture workflow. Protected root-read functions use fixture ownership in offline tests; the actual root context is not claimed tested.

Total distinct unit + security tests: **458**. The native checks reuse some unit tests; do not add those counts to the distinct regression total.

## Gate 16 negative tests

- Strict review metadata, no injected approval field, canonical JSON, independent evidence anchor and latest-only evidence match.
- Root rechecks binary, receipt, protected logs, host and settings.
- Exact target scope, independently pinned host/release/catalog/policy and state identity.
- Different approval/evidence keys, exact confirmation, correct key, valid Ed25519 payload/signature.
- Real CLI preview/sign/register/status/sign-revoke/revoke using separate key files.
- Denial, expiry, future/stale snapshots, TTL bounds, replay including alternate nonce/identifiers for the same plan binary, exact initial review and fresh revalidation.
- Signed withdrawal, forged revocation, no revoke after consumption, no duplicate handoff.
- Journal rollback, tampering, wrong external head, concurrent lock, unexpected symlink and pending append.
- Actual read-only reviewer implementation with fixture AWS and Botocore Stubber: wrong role, endpoint, changed state version, versioning suspended, lock present, nonempty workload, incomplete inventory, modified security group egress, state changed between reads, ambient credential overrides.
- Expiry during verification; exact live-state digest; consumption recorded before output. No deployment authorization.

## Release-only fixture

The isolated synthetic target/catalog release build returned SHA-256:

`42c5a7d333974ebd5723a59948b71e9ced65ee75086a0077b3b8b0bfd9d815ff`

- Compressed size: 364,360,726 bytes (about 347.5 MiB), under 400 MiB.
- Extracted file bytes: 710,891,074 (about 678 MiB), under 1 GiB.
- Gate 15 and Gate 16 source/pin inspection passed.
- Safe extraction passed; exact root review exporter verified; no off-host broker/approval source in the runtime archive.

This digest is **only** an engineering fixture identifier, not your approved release or production catalog SHA. Build the target-specific release yourself with your independently reviewed account/target/catalog. The downloadable Gate 16 ZIP is source only, and does not include this fixture archive or any synthetic key.

## Live acceptance

No live cloud behavior, MFA/IdP proof, genuine human decision, trusted timestamp, remote attestation, actual host enforcement, WORM storage or production suitability is asserted. The Gate 16 runbook's live checkboxes remain unmarked. The source implements single-use plan handoff only; no workload apply route, permission grant or deployment authorization is introduced.
