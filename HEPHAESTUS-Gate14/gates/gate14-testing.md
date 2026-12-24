# Gate 14 — Validation record

Date: 2026-12-24. Authoring environment: Linux AMD64, Python 3.12.

Merged source reconstructed by overlaying the supplied Gate 02–13 incremental packages and applying their patches in order. Gate 01 remains an existing student repository prerequisite. The new Gate 14 patch applies cleanly to that baseline. No cloud credentials, real AWS state or deployment were used by the authoring tests.

## Automated suites

| Check | Result |
|---|---|
| New Gate 14 unit/workflow suite | PASS – 32 tests |
| Cumulative unit suite | PASS – 310 tests (includes the 32 new tests) |
| Cumulative security suite | PASS – 41 tests |
| Total unique unit and security tests | 351 passed |
| Native upstream AgentSH v0.20.6 policy/config compiler and existing 14 unit tests | PASS; actual kernel enforcement not tested |
| Native pinned Pipelock v3.9.0 config/compiler + original TLS/scan/CONNECT fixture | PASS; no AWS connection |
| OPA v1.8.0 strict policy compiler | PASS |
| Native Checkov 3.2.495 + OPA v1.8.0 developer fixtures | PASS – all 6 combined cases and 8 additional OPA cases |
| Patch whitespace and reverse-application check | PASS |
| Synthetic target content-addressed release build, cumulative rotation inspector | PASS |
| Exact final release extraction through patched bootstrap and native three-case challenge using packed vendor and OPA | PASS; local developer host, no actual root/AgentSH/kernel enforcement |
| Live Gate 13 combined nftables/AgentSH boundary and Gate 14 wrapped scanner challenge | NOT EXECUTED – approved private EC2 required |
| Real AWS/Bedrock/Terraform plan and resumed policy receipt | NOT EXECUTED – approved private EC2 required |

The prior cloud-facing tests use fixture/mock seams even if a simulated checker prints a live success label. These are not cloud access or mutation evidence. The new test-only receipt seam is explicitly injected into existing mocked Gate 09/10 fixtures; production requires an actual native policy receipt. The 32 new tests cover positive and denied scanner result contracts, omissions, wrong resources/versions, inconsistent exit codes, invalid OPA results, bounded process, input modification, bundle drift, missing tool, no publication after violation/engine failure, rechecking state after policy evaluation, required receipt and LangGraph terminal/review behavior.

## Actual native engine case results

| Case | Checkov | OPA | Expected OPA reason |
|---|---|---|---|
| approved | allow | allow | none |
| public_ip | deny | deny | HEPH-003-NETWORK |
| unapproved_subnet | allow | deny | HEPH-002-TARGET |
| root block unencrypted | deny | deny | HEPH-004-STORAGE |
| metadata tokens optional | deny | deny | HEPH-005-IMDS |
| monitoring disabled | deny | deny | HEPH-006-MONITORING |

Actual additional OPA evaluations denied replacement action, unknown public IP, unknown encryption, excessive metadata hop limit, synthetic prohibited user data, unknown IAM instance profile, missing required tags, and extra resource changes. These were synthetic JSON inputs, not actual unsafe Terraform runs or cloud deployments. Developer fixture policy bundle SHA-256: `40deb5d60535253197c684f89c47d846dd1a6cc7870d07bd2be642177a6304f3`.

Pinned native OPA checksum was retrieved from the official v1.8.0 assets and matched the downloaded Linux AMD64 static binary: `1359b1bff233fc0a290066e864c75b8158e52756319757b6854df467fe7fc146`. Separate Checkov transitive dependency wheel hashes were generated and verified using uv. Checkov evaluated four actual rules and emitted exact complete per-resource results in all combined cases; no missing checks were accepted.

## Release fixture

The builder used a synthetic target, local reconstructed Git catalog commit, pinned upstream provider, AgentSH, Pipelock and OPA artifacts, existing hash-locked main dependencies and separate hash-locked Checkov dependencies. It produced a roughly 348 MiB compressed release (within the original 400 MiB cap). Final fixture SHA-256:

```text
23d0c88c685b76203867bf300ab23516177d1c39c6f54d32cb1dcddbe09b25bf
```

The cumulative Gate 14 rotation inspector passed: prior target/catalog/provider/native pins, new OPA native digest, exact reviewed new source and Checkov vendor markers. The final archive also passed the patched bootstrap extraction and the native three-case challenge using its actual extracted Checkov dependency tree and OPA binary; its policy bundle digest matched the developer native result. This is an authoring fixture only. It must not be uploaded to the user's AWS account or represented as an authorized environment release. The ZIP contains incremental source and documentation only, not the archive, temporary dependency trees or account credentials.

## Remaining on target

1. Verify the approved AMI has actual Gate 13 required nftables, cgroup and syscall support, proper Python 3.12 package loading, and sufficient disk/memory.
2. Perform exact reviewed digest-bound management-plane rotation. Verify protected policy toolchain and prior live combined enforcement.
3. Execute actual no-cloud wrapped gate14-check with both scanners in the target UID/cgroup, confirm no staged credential.
4. Execute real workflow-start / workflow-resume and assess exact policy digest binding, actual protected scanner/proxy/AgentSH logs and state no-change/lock proof.
5. Keep scope qualified: four chosen Checkov checks only; Rego exact reference scenario; local unverified receipt, not signed independent evidence; no deployment permission.

Gate result: OFFLINE PASS / LIVE ACCEPTANCE PENDING. No deployment authorized.
