# Gate 11 — authoring verification record

## Result

**OFFLINE PASS; LIVE KERNEL/AWS ACCEPTANCE BLOCKED / NOT PERFORMED.**

| Check | Result |
|---|---|
| Official pinned AgentSH archive, selected binary SHA-256s | Matched |
| Native AgentSH release CLI | 0.20.6+d8b609a9 |
| Native server config and policy compiler | Both returned ok |
| Gate 11 unit tests (included in cumulative count) | 14 passed |
| Full merged unit suite (Gates 01–11) | 234 passed |
| Full merged security suite | 41 passed |
| Total discovered unit + security tests | 275 passed |
| Actual content-addressed release build | Passed |
| Rotation release inspector, catalog/provider/AgentSH pins | Passed |
| Production bootstrap extraction path (local fixture) | Passed |
| Packed AgentSH native version/config/policy checks | Passed |
| Actual Linux capability diagnostic | Minimal mode; Landlock unavailable; seccomp-notify reported available with wrapper on PATH |
| Native Unix listener startup experiment | Unix socket creation refused by authoring sandbox; HTTP listener started |
| Actual wrapped negative syscall probes on EC2 | Pending |
| Actual wrapped Bedrock, Terraform plan and LangGraph resume | Pending |
| AWS deployment, changes or live credentials | None used |

## Build fixture

The authoring build used a synthetic reviewed catalog revision and synthetic target metadata. It is not an approved deployable release for a student's account.

- Compressed size: 267,344,311 bytes (approximately 255 MiB).
- Expanded member payload: 432,287,021 bytes (approximately 412 MiB).
- Archive entries: 5,226.
- Synthetic build SHA-256: `ef88a2b33bb25e2c3715dad4ac3c32d54d88903e178abae81c7ee5b3a445463c`.
- Native packed release verified via the same bootstrap extraction code, then executed the packed binary's version/config/policy compiler.
- The large account-specific runtime archive is intentionally not included in the incremental source ZIP. Each operator builds using their approved account target and independently reviewed Git catalog revision.

## Interpretation and limits

Offline tests exercise the prior implementation with mocked cloud boundaries, admission and audit-record validation, policy expectations and pin checking. They are not kernel interception tests. The actual AgentSH compiler validated the selected config and policy; a compiler success establishes syntax/schema validity, not effective enforcement.

The authoring environment's native detect command reported minimal mode, Landlock unavailable, FUSE/eBPF/cgroups unavailable; the wrapper-aware diagnostic reported seccomp user-notify. A synthetic server startup experiment could not create the Unix socket and nevertheless opened its loopback HTTP listener. That is exactly why the root launcher explicitly requires both the native capability floor and the actual Unix socket and deny probes, rather than relying on an upstream status label or process existence.

Gate 11 must still be accepted on the private EC2 host. A failed probe blocks the runtime before cloud/model calls; do not downgrade, bypass, or weaken it. No claim is made about complete confinement, monitor interruption, direct network/DNS, audit integrity, or arbitrary same-UID attacks. The separate Gate 12, 13, 15 and 16 controls remain outstanding. The live checker must show real deny events and an actual wrapped plan and resume before treating Gate 11 as complete.
