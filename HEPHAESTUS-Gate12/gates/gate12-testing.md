# Gate 12 — authoring verification record

**NATIVE SYNTHETIC FIXTURE PASS; OFFLINE REGRESSION PASS; LIVE PRIVATE EC2 ACCEPTANCE PENDING.**

| Test | Result |
|---|---|
| Official Pipelock v3.9.0 Linux AMD64 release archive SHA-256 | Matched published release metadata |
| Selected executable SHA-256 | Matched |
| Native Pipelock config validation | OK, intentional TLS opacity warning |
| Native Scan API benign text | Allow |
| Native Scan API synthetic DLP canary | Deny |
| Native Scan API benign wording | Allow |
| Native Scan API synthetic prompt injection | Deny |
| Native Scan API without bearer token | HTTP 401 |
| Native strict proxy unapproved CONNECT target | HTTP 403 |
| Native strict proxy metadata literal CONNECT target | HTTP 403, no metadata contact |
| Native strict proxy port 80 CONNECT | HTTP 403 |
| Native proxy denial journal records | All 3 distinct classes observed |
| Native, certificate-validated HTTPS through CONNECT to a synthetic local TLS origin | 200, real origin hit and tunnel-open event |
| Real fixed HEPHAESTUS system prompts and representative benign intent/architecture snapshots | Native pre-send text evaluations allowed |
| Gate 12 unit tests | 18 passed |
| Full Gates 01–12 unit suite | 252 passed |
| Full existing security suite | 41 passed |
| Total discovered unit and security tests | 293 passed |
| Native AgentSH config / policy compiler after patch | Both OK |
| Patch application check against merged Gate 11 source | Passed |
| Synthetic content-addressed release build | Passed |
| Rotation inspector incl. AgentSH and Pipelock pins | Passed |
| Production bootstrap extraction path with fixture release | Passed |
| Packed AgentSH and Pipelock native version/config/policy checks | Passed |
| Actual systemd boot/service identity on private AWS host | Pending |
| Live Gate 11 kernel enforcement + wrapped Gate 12 preflight | Pending |
| Actual Bedrock, AWS SDK, Terraform/provider proxy traffic + resume | Pending |
| Direct egress/DNS bypass resistance, IMDS isolation | Not established; Gate 13 |
| Production deployment / AWS credentials | None used |

## Synthetic release build

The fixture used a synthetic target and synthetic reviewed Git revision; this digest is NOT a student's deployable approved release.

- Synthetic release SHA-256: `da7f209bb43dca18832bf7ef392756d05ffe82227c9b468186708075ac72d859`
- Compressed archive bytes: 289,004,745 (about 276 MiB)
- Expanded member payload: 490,931,937 (about 468 MiB)
- Archive entries: 5,234
- Runtime checks included approved provider/mirror and exact AgentSH/Pipelock binary pins. Real packed binaries ran the validators after extracting using the bootstrap code. The compressed and expanded release limits remained unchanged.
- The source ZIP does not contain the account-specific runtime or downloaded binaries. Build one per reviewed target using the supplied scripts and original prior gates.

## Limits and method

Native fixture traffic was confined to temporary local listeners and a reserved synthetic hostname with a disposable certificate/resolver override and test CONNECT port. The real production configuration has no fixture hostname, resolver override, or non-443 CONNECT port. No AWS call, real credential, live model or production mutation occurred during verification. Pipelock's native HTTP CONNECT, DLP, injection, authentication and audit checks were real; application unit/regression tests used controlled or mocked cloud boundaries. Model template examples are representative, not an exhaustive detector assessment.

TLS interception is deliberately disabled: the real AWS SDK/provider tunnels will have metadata-only proxy coverage. Application-level text evaluation is separate, with bounded verdict validation and no fallback. The existing AgentSH authoring environment cannot establish Landlock enforcement, and the systemd hardening directives have not been verified on the target service. Do not conflate local fixture success with live cloud acceptance or all-network containment.

## Addendum — 2026-12-25: signed flight-recorder receipts enabled

The Pipelock flight recorder is now configured in `security/pipelock/policy.py` with `require_receipts: true`, a recorder directory of `/var/lib/heph/pipelock/evidence` (inside the service's writable state path) and a root-installed Ed25519 signing key at `/etc/heph/pipelock/receipt-signing.key` generated during cloud-init by `security/pipelock/install.py` (root:heph-pipe 0640). Verified offline on the authoring host against the real pinned Pipelock v3.9.0 binary:

| Check | Result |
|---|---|
| `pipelock check` on generated config | PASS — configuration valid; previous "flight_recorder dir unset; no receipts" advisory no longer emitted |
| Startup posture | PASS — "Receipts: enabled (action receipts signed)", recorder active on configured directory |
| Gate 12 preflight (`GATE12_PROBE_PASS`) with `require_receipts: true` | PASS — allow and deny paths unchanged |
| Signed receipts written | PASS — hash-linked `evidence_receipt`/`action_receipt` entries; CONNECT receipts carry decision and `host:port` target only |
| `verify-receipt --chain` against pinned public key, service running | PASS — `VALID PREFIX, END UNPROVEN` (expected while unsealed) |
| `verify-receipt --whole-recorder --chain` after SIGTERM shutdown | PASS — `CHAIN VALID`, transcript_root seal written, signed checkpoint verified |
| Restart continuity | PASS — chain-link file written; successor run links the predecessor's tail |
| Merged unit suite (463) and security suite (41) with the new configuration | PASS |

Receipts prove what the proxy decided, not what traveled inside approved tunnels and not traffic that bypassed the proxy; kernel-level bypass resistance remains Gate 13's responsibility and off-host evidence integrity remains Gate 15's.
