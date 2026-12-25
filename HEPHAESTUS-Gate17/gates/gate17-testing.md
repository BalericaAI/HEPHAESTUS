# Gate 17 — Engineering validation record

**Project:** HEPHAESTUS / The Hammer of the Forge  
**Date:** 2026-12-24 (America/Chicago)  
**Scope:** Source overlay, isolated offline fixtures, pinned native tools and engineering release archive. No real AWS account was contacted, no IAM role was created, no real workload plan was applied.

## Results

| Check | Result | What was exercised |
|---|---|---|
| Gate 17 test suite | PASS — 46/46 | Real Gate 15/16 fixture chains and LangGraph checkpoints, signatures, encryption, execution journal, policies and pre/postconditions |
| All unit tests | PASS — 463 | Includes new Gate 17 tests; prior gates preserved |
| All security tests | PASS — 41 | Existing IAM/policy/enforcement contracts |
| Native AgentSH | PASS — 14 tests | Actual compiler; no live kernel assertion |
| Native Pipelock | PASS — 18 tests and fixtures | Real proxy/scan allow/deny; no TLS interception or live AWS |
| Native Checkov + OPA | PASS — 32 tests and native policy fixtures | Approved create and denied public IP/out-of-scope subnet |
| Native Terraform 1.14.8 local fixture | PASS | Built-in terraform_data, exact saved-plan apply once, actual native stale-plan rejection on replay; no AWS |
| Packed AWS 6.66.0 provider init | PASS (offline mirror/dependency lock) | Provider installed from pinned local ZIP |
| Native AWS provider startup/schema handshake | **BLOCKED** | Two native offline attempts failed to load provider schema; reason not independently established. Mandatory actual-host provider smoke test before Gate 17 live exercise |
| Clean overlay | PASS | Patch applied against Gate 16 runtime commit with Gate 16 source overlay; targeted 46 tests and native local validation reran |
| Full Gate 17 runtime release build / inspect / extract | PASS | Real archive from reviewed fixture, exact encrypted exporter; no execution or approval sources in runtime |
| Live AWS IAM / STS / S3 / EC2 acceptance | **NOT RUN** | Separate actual sandbox, roles, change window, provider compatibility and human approval required |

**Distinct unit + security tests: 504** (463 + 41). Native validators reuse some unit cases; do not add them to the unique count. Tests ran on Linux Python 3.12 with OpenSSL 3.x. AWS and Terraform plan/apply calls in unit tests use explicitly mocked fixtures. Native local Terraform apply was deliberately limited to a freshly created temporary local backend and built-in terraform_data resource. The result is not a real AWS apply. Unit test fixtures may contain simulated PASS records; they are not live evidence.

## Representative Gate 17 cases

- Real Gate 16 consumed chain and exact latest head, fresh post-handoff snapshot, independent trusted scope, full context and Ed25519 signature.
- Wrong authority/execution head, old or substituted snapshot, wrong signing key, missing confirmation, forged signature, payload tampering, expired ticket.
- Signed cancellation and forged revocation; single-attempt replay blocked; rollback/truncation rejected; interrupted operation leaves a durable ATTEMPTED record.
- Before any mutation credential, the independent anchor acknowledgement must be accepted; missing acknowledgement, expiration or preapply failure blocks invocation. Apply or postcondition failure yields APPLY_UNCERTAIN rather than retry. A failed preflight leaves no reservation.
- Target-scoped role policy, IAM managed-policy quota, absolute time window, no agent/reviewer trust, no unlisted mutation or deletion of actual state, exact role trust/boundary/grant verification and rejection of unexpected attached grants.
- Actual OpenSSL CMS AES-256-GCM round trip using a temporary recipient certificate; modified ciphertext rejected. Wrong recipient-cert pin and altered runtime plan rejected.
- Deterministic config reconstructed and compared to prior receipts, exact synthetic saved-plan archive layout, modified binary/config/prior state/extra member/module manifest rejected.
- Staged worktree, fixed command sequence, no ambient AWS credentials in local native inspection, second policy deny, repeat binary check immediately before invocation.
- Independent postconditions: state version/lineage and resource, exact cloud scope, networking, encrypted volume and SG; public IP, unencrypted volume, state mismatch, extra resource or lock reject.
- Actual native Terraform local saved plan applied once; native replay rejected as stale with nonzero exit. This does not test S3 lock acquisition in AWS.

## Synthetic release validation

The engineering fixture returned:

`3bc64ca813f17e84a80dcb463c1780e858143afa7b59c248794bbdf35b04693a`

Compressed bytes: 364,360,391 (about 347.5 MiB). Expanded regular-file bytes: 710,892,775 (about 678 MiB). Both under the existing limits. Prior release/source/policy pin validation passed, exact Gate 17 encrypted exporter byte comparison passed, and safe extraction passed. Gate 16 approval, Gate 17 executor and separate authorization code were excluded from the agent runtime archive.

The digest is a synthetic target fixture reference, not the user's release approval pin. Rebuild from the actual approved target and source catalog. The distributed ZIP is incremental source, not this runtime archive.

## Known limitations and live acceptance

- The native AWS provider schema process did not start successfully in the engineering environment even though the packed provider install/checksum passed. Do not claim actual native AWS planning, IAM compatibility or live execution on this basis. The separate designated Ubuntu executor's explicit provider smoke test must pass before starting a live workflow.
- Actual AWS IAM condition evaluation, provider calls, role propagation, S3 backend lock/read/write, state conversion and postcondition behavior need live sandbox acceptance. No particular provider-handshake root cause is asserted.
- The executor comparison of state version/ETag/content and native Terraform locking do not form one atomic cloud-wide transaction. An explicitly approved, administrator-enforced exclusive window and independently maintained anchor heads are mandatory. IAM grants envelope-scoped capability, not cryptographic enforcement of a particular plan or resource count.
- The authority journal is anchored/tamper-evident but not immutable, externally replicated or distributed exactly-once processing. No automatic apply retry, rollback, state reset or destroy. A crash after ATTEMPTED or an ambiguous apply must be reconciled.
- Trusted host/OS, key custody, independent role/clock/anchor controls and authenticated transport assumptions remain. No production acceptance, remote attestation, proof of MFA, legal nonrepudiation or guaranteed resource completeness is asserted.

**Offline source acceptance: PASS. Live AWS execution acceptance: PENDING/BLOCKED until required host smoke test and actual controlled live checks pass.**
