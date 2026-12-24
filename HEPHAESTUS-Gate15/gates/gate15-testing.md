# Gate 15 — Verification record

**Scope:** merged fixture from the Gate 02–14 incremental source overlays, all actual earlier patches applied, plus Gate 15. The Gate 01 AWS sandbox and user's private live environment are not present. No real cloud request, credentials, workload deployment, approval, key placement on EC2, or IAM change performed during authoring. Tests with "live" in their names use mocked AWS clients in this fixture.

## Reproduction

Run from the merged repo root with the Gate 10 hash-pinned Python dependencies installed, Python 3.12, and OpenSSL 3.x at /usr/bin/openssl.

```bash
git apply --check patches/gate15-evidence.patch  # only BEFORE applying
git apply patches/gate15-evidence.patch
python scripts/validation/gate15_check.py
python -m unittest discover -s tests/unit -v
python -m unittest discover -s tests/security -v
```

The source bundle is an incremental patch and new source files; not the generated Linux release.

## Actual authoring validation

| Check | Result |
|---|---|
| Gate 15 tests | 47 passed |
| Cumulative Gate 02–15 unit suite | 357 passed (includes 47 above) |
| Cumulative security suite | 41 passed |
| Total unique unit + security tests | **398 passed** |
| Actual OpenSSL | 3.5.10 (authoring host); Ed25519, not mocked |
| Actual real LangGraph and SQLite + Pydantic canonical plan fixture | pass; AWS/Bedrock/Terraform and policy decisions mocked for this integrated test |
| Two-record signature chain | pass |
| Separate CLI key-pin, genesis verify, append and independent public-key verify | pass |
| CLI verify after removing the only signed record in a disposable verifier copy, keeping the original trusted head | correctly blocked |
| Gate 11 actual upstream AgentSH compiler validations, 14 tests | pass; no live kernel claim |
| Gate 12 actual upstream Pipelock fixture, 18 tests, positive TLS proxy flow, four scan decisions and three real 403 denials | pass; no live direct-egress claim |
| Gate 14 native Checkov/OPA strict policy and three-case baseline/disagreement plus three additional combined and eight OPA negative fixtures; 32 associated tests | pass; synthetic plan JSON, not deployed workload |

No user secret or signing material was retained. Synthetic keys and disposable ledger test files were generated and removed by the test/CLI fixtures. The release and test artifacts are not proof of source authenticity on a target host.

The core fixture proves the real workflow emits PLAN_VALIDATED, publishes canonical artifacts, executes a distinct review and emits AWAITING_APPROVAL. The root-capture logic runs over test-owned directories using the current test UID to exercise file and path protection. It records two observations, exports exact redacted evidence and appends/verifies it with actual native Ed25519. The production root supervisor, actual owner checks at installed paths, dedicated host systemd and kernel remain live acceptance items.

### Negative test matrix

| Negative case | Expected and observed |
|---|---|
| Changed binary/receipt, extra file, unsafe symlink/hardlink/permissions | blocked |
| Missing audit or completion marker, modified protected log, wrong run ID or resume thread | blocked |
| Counter below required probe minimum, incorrect release, approval flag, bool treated as integer, duplicate JSON keys | blocked |
| Failed or repeated terminal review | no fresh review observation |
| Replayed workflow/correlations or changed phase bindings | blocked |
| Wrong private key, other public-key algorithm, wrong trusted key pin, chain ID, release or host | blocked |
| Signature changed, signed payload modified even with recalculated candidate head | blocked |
| Prefix or tail removed, reordered records, wrong previous anchor | blocked |
| Unexpected pending file, concurrent writer, symlinked record, noncanonical JSON, exposed private-key mode | blocked |
| Unexpected field or permission grant in exported record | blocked |

### What still requires actual live acceptance

- Bootstrap the content-addressed Gate 15 archive on the approved EC2 Linux AMD64 Ubuntu 24.04 host.
- Actual AgentSH Landlock/seccomp user-notify and audit, Pipelock proxy and supported scans, mandatory nftables counters, dedicated systemd cgroup, prior IAM/endpoint and discovery/plan/policy controls.
- Actual two successful, root-supervised observations from separate process invocations: check root marker owner/mode; no credential remains.
- Exact root export via approved SSM, independent account/instance/release context and management-plane state/workload verification; off-host custodian seals real evidence and auditor verifies against independently retained head.
- No apply, approval, new runtime IAM role, new network route, new storage service, or external signer access by the agent.

A completed offline gate is not a production evidence audit or proof of all activity. Root capture is a historical local observation; signing authenticates the sealed bytes, not the truth of every claim. The ledger is tamper-evident only against separate verified anchors, not immutable/WORM storage. Real keys and raw evidence must stay out of Git and teaching bundles.

## Content-addressed Linux release fixture

- Actual final runtime builder: PASS.
- Fixture release SHA-256: `a2f6d49d87c13a9a8263352b6352c4ce132a250e1715717740918a9e7f3a847a`
- Archive size: 364,358,048 bytes (347.48 MiB), under 400 MiB cap.
- Expanded file bytes: 710,887,631 (677.96 MiB), under 1 GiB cap.
- Gate 15 rotation inspector including prior pins and exact current capture/control-path source: PASS.
- Actual bootstrap extraction into disposable local destination: PASS. Exact root-capture source verified, custodian signer absent, native Terraform/AgentSH/Pipelock/OPA executable modes verified.
- Reapplied Gate 15 patch/overlay to a clean Gate 14 worktree and reran the 47-test checker: PASS.

The fixture target is synthetic; the archive is intentionally not shipped. Rebuild from reviewed source and your actual verified target. The fixture SHA is not an approved deployment digest.
