# Gate 13 — Validation record

Date: 2026-12-24. Authoring environment: Linux AMD64, Python 3.12.
Source reconstructed by overlaying the supplied Gate 02–12 incremental packages and applying their patches in order. Gate 01 repository prerequisites remain the student's existing responsibility. No actual AWS account, state or environment was connected to tests.

## Executed

| Check | Result |
|---|---|
| Gate 13 unit suite | PASS — 26 tests |
| Merged unit suite | PASS — 278 tests, includes 26 Gate 13 tests |
| Merged security suite | PASS — 41 tests |
| Total unique tests in combined suites | 319 |
| Gate 11 actual AgentSH v0.20.6 config/policy compiler and 14 existing unit tests | PASS — native compiler, not kernel syscall enforcement |
| Gate 12 actual Pipelock v3.9.0 config compiler and 18 existing unit tests | PASS |
| Gate 12 native local TLS fixture | PASS — validated certificate and hostname; three CONNECT denials / audit records; DLP and word-pattern verdicts; unauthorized evaluation request rejected; no AWS |
| Python compilation, patch whitespace and reverse application against merged source | PASS |
| Gate 13 live nftables packet and syscall verification | NOT EXECUTED — authoring host has no nft executable and no available CAP_NET_ADMIN |
| Gate 13 systemd cgroup, EC2 private endpoints, runtime identity, real model and Terraform workflow | NOT EXECUTED — requires approved sandbox and human live acceptance |

No native nftables rules were installed or modified on the authoring host. Mocked native rule JSON is for structure, fingerprint/counter and lifecycle logic tests only, not a replacement for the live kernel serialization or counter proof. The watchdog interruption check uses mock processes; actual end-to-end termination is a target-host test. Prior unit/security tests are local tests and fixture/mock paths, not cloud calls even if their checker prints a simulated live success.

The pinned artifacts used were Linux AMD64 AgentSH v0.20.6, Pipelock v3.9.0, Terraform 1.14.8 and AWS provider 6.66.0. The native Pipelock fixture is explicitly isolated from the deployed firewall (temporary loopback fixture host, port and trust material). Native compiler acceptance is necessary but not sufficient to prove the policy on the target.

**Release fixture build:** the builder produced a content-addressed archive from a synthetic target and a local reconstructed Git catalog commit. The final archive was approximately 276 MiB; its SHA-256 was a7f920cccdf05eafe47f680d570ba40cba33718f7a8f7aee8e36775b785ef1e5. The cumulative Gate 13 rotation inspector passed, including the reviewed synthetic catalog, provider and native binary pins and required members. Fifteen required new and patched runtime members were compared byte-for-byte with the final source. The synthetic target, release archive and temporary dependencies are not included in the delivered ZIP and must not be uploaded to AWS. Build a new release using real approved target and reviewed catalog revision.

## Remaining on target

1. Verify actual approved AMI has native nft, supported cgroup/kernel and prior prerequisites.
2. Perform digest-bound human rotation; verify native systemd services and nft serialization.
3. Execute the actual admission matrix and check counter evidence independently.
4. Test no-cloud service outage and interruption; recheck restoration.
5. Run real bounded workflow and resume; verify manual audit, state no-change and no approval.
6. Preserve sanitized evidence, clearly recording scope and residual risks.

Gate status: **OFFLINE PASS / LIVE ACCEPTANCE PENDING**. No deployment authorized.

## Addendum — 2026-12-25: opaque-tunnel laboratory added

Section 7.5 of the gate guide adds a four-probe laboratory exercising visibility at each layer. All four probes were executed offline on the authoring host against the real pinned Pipelock v3.9.0 binary with the generated production-shape configuration and receipts enabled:

| Probe | Result |
|---|---|
| A — synthetic canary in model-bound text at the scan API | PASS — `decision: deny` with valid scan ID |
| B — same canary in a CONNECT handshake header to an approved host | PASS — `HTTP/1.1 403 Forbidden`, tunnel refused from metadata |
| C — same canary as payload inside an established approved tunnel | PASS (expected blind spot) — `200 Connection Established`, bytes forwarded uninspected |
| D — signed receipt for the probe-C tunnel | PASS — records verdict and `host:port` only; chain verifies against the pinned key |

Remaining on target, appended to the live list: execute the section 7.5 laboratory on the dedicated runtime over approved SSM and record the four observations with actual output.
