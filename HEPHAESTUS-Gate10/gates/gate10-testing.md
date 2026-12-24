# Gate 10 — Authoring Validation Record

**Scope:** source and incremental merge verification, offline only; no actual AWS or Bedrock requests, workload deployment, or live Terraform provider plan was made for this gate.

## Reproducible test results

Python 3.12 with exact hash-locked dependency files. Actual LangGraph 1.0.5, langgraph-checkpoint 3.0.1, langgraph-checkpoint-sqlite 3.0.0, SQLite, Pydantic 2.13.4.

| Check | Result |
|---|---|
| Gate 10 offline checker | PASS — 17 tests |
| All unit tests, including Gate 10 | PASS — 220 tests |
| All security tests | PASS — 41 tests |
| Combined distinct discovered unit + security suites | PASS — 261 tests |
| Incremental patch applied against merged Gate 09 | PASS |
| Linux x86-64 hash-locked wheel installation | PASS — 48 distributions in release vendor directory |
| Content-addressed release build with previously verified native provider ZIP | PASS |
| Gate 09 release inspection (catalog, pin, provider, CLI config) | PASS |
| Gate 04 bootstrap extraction, expanded limit and safe paths | PASS |
| Packed runtime import (without venv site-packages) | PASS — actual LangGraph and SQLite saver |

The inherited test suite includes tests of mock cloud control surfaces; any log lines indicating a cloud verification pass in that suite come from fixture/stub execution, **not** a live AWS connection.

## Gate 10 test matrix

- Normal graph pause, database closure/reopen and resume; exact plan and receipt hashes unchanged; terminal repeat does not re-run review.
- Start and resume in distinct Python processes; resume fixture rejects any attempted new reasoning, discovery or planning.
- Abrupt process exit using os._exit after a fixture plan publication and prior to checkpoint; new process sees RECOVERY_REQUIRED, does not replay the plan, and preserves the one existing artifact.
- Exception after an uncertain plan attempt; journal prevents retry.
- Real LangGraph checkpoint history verifies each completed stage.
- Unadmitted request before store creation; invalid model stop before discovery.
- Stale inventory, modified plan bytes, modified receipt, missing metadata, changed S3 state fingerprint.
- Changed release pin; unknown or malformed thread; no injected authorization field.
- Private permissions, symlink rejection and concurrent writer refusal.

Actual graph/checkpointer and typed contracts are exercised. External model, EC2, STS/S3, and Terraform process responses are **fixtures**. Plan fixture bytes are non-executable synthetic bytes, not a real Terraform plan and not an independent attestation.

## Artifact build verification

Built a synthetic-target fixture archive using the supplied builder and the reviewed fixture catalog, with the exact earlier provider ZIP. Do not use fixture digest, target, or archive in the live sandbox; build a new content-addressed release from your reviewed account-specific target and Git commit.

- Compressed archive: 242,695,475 bytes (231.45 MiB), below 400 MiB limit.
- Expanded payload: 363,144,853 bytes (346.32 MiB), below 512 MiB limit.
- Verified member inventory, safe extraction through actual earlier bootstrap, and isolated bundled imports.
- Synthetic fixture SHA-256: 280bcf23ea4c0ee3ff0ba36b5174ff3c566534544ffb3751917f0d4f98148e9e.
- The fixture archive and provider binaries are deliberately **not** included in the merge package.

Gate 09's original authoring environment could exercise native Terraform's built-in terraform_data resource but did not complete a real AWS provider plan because local provider RPC was blocked. Gate 10 does not claim that limitation was removed. Live acceptance remains required.

## Unverified and deliberately out of scope

- Real Bedrock, role assumption, or AWS provider plan on your EC2 instance.
- Live AWS IAM/S3 endpoint rotation and cloud-init on your account.
- Production durability across instance replacement, high availability, remote audit, cryptographic signing, approval, policy verification or execution.
- Independent vulnerability assessment of newly pinned dependencies. Review and scan in your approved build process.
- Local store is writable by heph; this is not a signed or independent record. A fully compromised runtime can undermine local checks.

Run the supplied live acceptance checker only after approved Gates 01–09 acceptance and reviewed release rotation. No one has been authorized to apply the workload by this validation.
