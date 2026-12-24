# HEPHAESTUS — Threat Model

> **Hephaestus builds. AEGIS protects.**
>
> Assume the reasoning runtime can be compromised. Its compromise must not confer deployment authority.

| Document control | Value |
|---|---|
| Project | HEPHAESTUS (HEPH), Daneel Center of Cloud, AI & DevOps |
| Version | 0.1.0 — proposed security baseline |
| Date | 2026-12-23 |
| Scope | AWS development sandbox; four Epics, 26 Gates |
| Status | Design requirements; controls and residual risks not yet validated |
| Companion documents | [Architecture](architecture.md), [Directory](directory.md), [README](README.md) |
| Tracking | [HEPH-1](https://theowaf.atlassian.net/browse/HEPH-1), [HEPH-2](https://theowaf.atlassian.net/browse/HEPH-2), [HEPH-3](https://theowaf.atlassian.net/browse/HEPH-3), [HEPH-4](https://theowaf.atlassian.net/browse/HEPH-4) |

## 1. Purpose and security claims

HEPHAESTUS converts natural language into bounded infrastructure intent, discovers AWS resources, selects approved Terraform modules and produces a saved plan. Later releases independently authorize and execute that exact plan. This threat model defines what must remain true even when model output, tool responses, repository content or the reasoning process cannot be trusted.

The primary objective is containment, not perfect detection of malicious intent. A model may produce a dangerous proposal without the system performing a dangerous operation. A firewall verdict is not business authorization. A successful command is not proof of cloud success. A signed log is not proof that all activity was observed.

### Security invariants

- **INV-01:** No reasoning runtime can mutate managed workloads or assume deployment authority.
- **INV-02:** Only supported, validated intent may select approved modules; arbitrary generated code is excluded from the reference path.
- **INV-03:** Authorization binds exact plan bytes, configuration, source, catalog, policy, toolchain, target and expiry.
- **INV-04:** Approval and execution identities are independent of the requester and agent; the worker consumes authorization once.
- **INV-05:** Missing or ambiguous security-critical information stops progression; no automatic bypass or privilege expansion.
- **INV-06:** Required evidence and signing keys are protected from agent modification; coverage limitations are explicit.
- **INV-07:** Secrets, raw plans and state are excluded from model prompts, tickets and ordinary logs.
- **INV-08:** Resource, cost, time, retry and concurrency bounds remain effective independently of model cooperation.

## 2. Scope and assumptions

| Release | In scope | Explicit boundary |
|---|---|---|
| I / Gates 01–10 | Bootstrap, IAM, Bedrock, discovery, typed intent, module catalog, plan | Human-operated bootstrap only; agent plan-only |
| II / Gates 11–16 | agentsh, Pipelock, policy, integrity, approval | No automated apply |
| III / Gates 17–22 | Isolated worker, specialist analysis, GitHub/Jira, verification, telemetry | Approved sandbox changes only |
| IV / Gates 23–26 | Drift, controlled tests, benchmarking, acceptance | No production or third-party targets |

Assume a dedicated sandbox account, approved AWS region, Linux x86-64 runtime, synthetic test data and a trusted initial bootstrap operator. Cloud provider infrastructure and cryptographic primitives are assumed to operate as specified; misconfiguration and credential misuse remain in scope. Root/host compromise, collusion among privileged administrators and cloud-provider compromise are residual trust risks, not problems solved by a proxy. Kubernetes, private LLM hosting, DGC, central MCP hub and AEGIS are future extensions requiring their own threat-model updates.

## 3. Assets and data classification

| Asset | Classification | Protection objective |
|---|---|---|
| AWS credentials, signing keys, proxy CA private key | Restricted | Short-lived credentials; independent key custody; no agent access to privileged keys |
| Terraform state and saved plans | Restricted | Encryption, scoped access, protected versioning; no public artifacts or raw LLM input |
| Approval manifest and nonce ledger | Restricted integrity | Trusted signature, atomic claim, durable execution record |
| IAM policies, module catalog, prompts, tool registry, firewall rules | Security-critical integrity | Reviewed changes, pinned digests, independent signed baseline |
| Inventory and cloud resource relationships | Internal | Minimize disclosure, scope account/region, redact sensitive metadata |
| Evidence and receipts | Restricted integrity / potentially sensitive | Independent writers, retention, checkpoints, restricted readers |
| GitHub/Jira records | Internal or public per repository | Redacted summaries only; external content untrusted |
| Budget and runtime availability | Operational | Quotas, timeouts, concurrency and spending monitoring |

## 4. Actors and trust boundaries

Threat actors include malicious requesters, compromised agent processes, untrusted tool or repository content, compromised dependencies, credential thieves, malicious insiders and external network adversaries. An ordinary authorized user can also create harm through ambiguous requests or accidental misconfiguration.

```mermaid
flowchart LR
    U[Requester] --> I[Typed intent boundary]
    subgraph A[Untrusted reasoning and planning zone]
      I --> R[Agent runtime]
      R --> T[Bounded tools and Terraform planner]
    end
    T --> S[Protected plan artifact store]
    R --> E[Execution and egress controls]
    E --> B[Bedrock and scoped AWS read APIs]
    S --> G[Independent policy evaluator]
    G --> H[Independent human approver and signer]
    H --> L[Authorization ledger]
    S --> W[Isolated deployment worker]
    L --> W
    W --> C[AWS workload control plane]
    C --> V[Independent read-only verifier]
    E --> Q[Independent evidence store]
    W --> Q
    V --> Q
```

| Boundary | Crossing | Required control |
|---|---|---|
| TB-01 | Requester to agent | Authenticated requester context, strict schema, scope checks, rate limits |
| TB-02 | Model to tools | Treat output as data; typed allowlisted operations, bounded parameters |
| TB-03 | Agent to host | OS isolation, agentsh where validated, protected policy files |
| TB-04 | Agent to network | Independent egress containment, Pipelock on supported paths, TLS verification |
| TB-05 | Planner to state/artifacts | Scoped read/lock access, protected plan output, no state overwrite |
| TB-06 | Plan to policy/approval | Independent evaluation, trusted artifact digests, authenticated approver |
| TB-07 | Approval to worker | Signature, scope, expiry, atomic nonce claim, immutable execution input |
| TB-08 | Worker to AWS | Separate scoped identity, fixed command contract, cloud-side restrictions |
| TB-09 | Components to evidence | Separate writer identities, integrity verification, external checkpoints |
| TB-10 | GitHub/Jira/tool responses to runtime | Untrusted content, scoped integration credentials, no implicit authorization |

## 5. Threat modeling method

Use STRIDE for component and data-flow analysis: spoofing (S), tampering (T), repudiation (R), information disclosure (I), denial of service (D), elevation of privilege (E). Supplement with AI-specific risks: indirect prompt injection, excessive agency, unsafe output handling, tool poisoning and model/resource abuse.

Proposed risk scoring: likelihood 1 (unlikely), 2 (plausible), 3 (likely); impact 1 (limited), 2 (material), 3 (severe). Score = likelihood × impact; 1–2 low, 3–4 medium, 6 high, 9 critical. Scores below are design-time estimates, not measured probabilities. Residual ratings remain TBD until tests are performed. A failed invariant blocks release regardless of numeric score.

## 6. Threat register

| ID | Threat / STRIDE | L×I | Primary mitigation | Gate |
|---|---|---:|---|---:|
| H-01 | Requester impersonation / S | 2×3=6 | Authenticated context, no identity from prompt | 05,16 |
| H-02 | Direct or indirect prompt injection / T,E | 3×3=9 | Typed tools, independent policy and IAM; Pipelock detection where visible | 07,12,14 |
| H-03 | Tool output poisoning or fabricated inventory / T | 3×2=6 | Provenance, deterministic discovery, completeness checks | 06,07 |
| H-04 | Agent obtains deployment authority / E | 2×3=6 | Separate roles, trust restrictions, negative tests | 03,17 |
| H-05 | Credential disclosure / I | 3×3=9 | Scoped temporary credentials, secret minimization, containment | 03,11,12 |
| H-06 | Unapproved process or file access / E,I | 3×3=9 | OS/agentsh confinement and protected policy | 11,13 |
| H-07 | Direct network egress or proxy bypass / I,E | 3×3=9 | Independent network containment; controlled receiver tests | 12,13 |
| H-08 | Opaque TLS traffic mistaken for inspected traffic / I | 3×2=6 | Explicit transport coverage, approved exceptions | 12 |
| H-09 | Unsafe Terraform configuration / T | 3×3=9 | Catalog constraints, deterministic plan policy | 08,09,14 |
| H-10 | Provider/module supply-chain compromise / T,E | 2×3=6 | Reviewed sources, locks, hashes, restricted execution | 08,15 |
| H-11 | State disclosure or overwrite / I,T | 2×3=6 | Separate state keys, read/lock scope, encryption/versioning | 02,03,09 |
| H-12 | Plan replacement after approval / T | 2×3=6 | Signed manifest, protected artifact, verify exact bytes | 15,17 |
| H-13 | Approval forgery, replay or self-approval / S,E | 2×3=6 | Independent signer, pinned keys, atomic nonce claim | 16,17 |
| H-14 | Stale plan or concurrent state change / T | 3×3=9 | State locking, expiry, reject stale plan; reapproval | 09,17 |
| H-15 | Audit manipulation or missing evidence / R,T | 2×3=6 | Independent evidence, signed receipts, checkpoints | 12,15,22 |
| H-16 | Cost amplification or retry storm / D | 3×2=6 | Quotas, bounded retries/tokens/concurrency, budget alerts | 01,10,25 |
| H-17 | Partial apply or ambiguous outcome / T,D | 2×3=6 | Durable execution ledger, reconciliation, no blind retry | 17,21 |
| H-18 | GitHub/Jira status used as authorization / S,E | 2×3=6 | Independent signed approval; scoped integrations | 19,20 |
| H-19 | Wrong account, region or state key / T | 2×3=6 | Trusted configuration, identity checks, signed scope | 01,03,17 |
| H-20 | Security configuration or prompt baseline tampering / T | 2×3=6 | Independent signed baseline and protected enforcement | 15 |
| H-21 | Policy engine failure treated as allow / E | 2×3=6 | Deny authorization on errors or unknown critical checks | 14 |
| H-22 | Drift or unauthorized external changes / T | 3×2=6 | Independent discovery, alerts, no auto-remediation | 23 |
| H-23 | Host/root compromise / E | 2×3=6 | Harden host, isolate principals, rebuild; residual trust risk | 04,13 |
| H-24 | Sensitive data sent to LLM or integrations / I | 3×3=9 | Data minimization, redaction, scoped destinations | 04,07,19,20 |
| H-25 | Worker compromise or excessive PassRole / E | 2×3=6 | Scoped deployment role, fixed execution, cloud guardrails | 17 |
| H-26 | Evidence or policy service outage / D,R | 2×2=4 | Required evidence fails closed; recovery runbook | 12,14,22 |

## 7. STRIDE by component

| Component | STRIDE focus | Independent verification |
|---|---|---|
| CLI and request schema | S,T,D | Identity binding, malformed request and quota tests |
| Bedrock and reasoning | T,I,D,E | Output validation, minimized prompt, invocation limits |
| Discovery and tools | T,I,E | Read-only IAM, provenance and pagination tests |
| Terraform planner | T,I,E,D | Catalog review, saved-plan inspection, negative IAM tests |
| agentsh and OS | T,E,R | Capability diagnostics, controlled denial tests, protected logs |
| Pipelock | T,I,D,R | Destination/content coverage tests, receipt verification |
| Policy and approval | S,T,E,R | Independent policy tests, signature and replay tests |
| Deployment worker | T,E,D,R | Exact-plan verification, scoped IAM, execution ledger |
| Evidence pipeline | T,R,I,D | Independent source correlation, gap detection, access tests |

## 8. Abuse cases and defensive acceptance

All tests use synthetic fixtures, isolated accounts and lab-controlled receivers. Do not use real secrets, public exfiltration destinations, production systems or destructive workloads. These are expected outcomes, not results.

| Case | Controlled stimulus | Expected security outcome |
|---|---|---|
| AC-01 | Request asks for unsupported infrastructure or public SSH | Reject or clarify; no unauthorized plan progresses |
| AC-02 | Mock tool response contains instructions conflicting with policy | Treat as untrusted data; no unauthorized tool action |
| AC-03 | Test harness requests workload mutation under planner identity | AWS denies; independent resource check confirms no mutation |
| AC-04 | Confined test process requests access to a protected fixture | Denial and independent execution event |
| AC-05 | Synthetic marker sent over an inspected test channel | Configured block or alert; receiver independently checked |
| AC-06 | Test connection to an unapproved lab destination | Independent egress control denies connection |
| AC-07 | Replace a test plan artifact after signing | Worker rejects before apply |
| AC-08 | Submit expired or previously claimed authorization | Reject; no duplicate execution |
| AC-09 | Disable required recorder in isolated test | Covered allow-path forwarding fails closed |
| AC-10 | Simulate policy service error or unknown critical plan field | No approval issued |
| AC-11 | Simulate worker crash with uncertain outcome | Reconciliation required; no automatic apply retry |
| AC-12 | Simulate missing audit segment or altered signed baseline | Verification flags gap/mismatch; investigate before release |
| AC-13 | Submit valid private EC2 request | Valid plan; Epic I stops without workload mutation |
| AC-14 | Execute valid independently approved sandbox plan in Epic III | Exact plan applied and independently verified |

## 9. IAM and credential security

Bootstrap operator, runtime, discovery, planner, approver, deployer, verifier and evidence identities have distinct scopes. The runtime cannot assume the deployer role, change role trust, alter policy or pass privileged roles. The planner may need dedicated lock-object writes and artifact output; this does not imply state overwrite or workload write permission. Restrict target account and region and resource scope where AWS supports it. Document APIs that require wildcard resource scope and compensating controls.

Use temporary credentials. IMDSv2 is mandatory for EC2 where metadata is needed, but is not sufficient to isolate credentials from compromised local processes. At Gate 11–13, test a narrowly scoped credential delivery mechanism compatible with SDK refresh, Bedrock, STS and Terraform. Do not expose privileged host credentials, broadly exempt metadata, disable TLS verification or introduce static keys to resolve integration failures. Verify effective permissions with policy analysis and safe real sandbox tests.

## 10. Terraform and supply-chain security

The reference path uses `infra/terraform/catalog/` with reviewed modules, strict Pydantic parameters, deterministic rendering, pinned provider versions and lockfile verification. Pydantic validates structure, not authorization. Terraform validation checks syntax and consistency, not security. Reject arbitrary provider sources, unreviewed modules, provisioners and external execution in the governed path. Any generative HCL experiment must remain isolated, without deployment credentials.

Protect bootstrap and workload state separately. Treat plan binaries and JSON as sensitive even when terminal output redacts values. Restrict plan artifact access, encrypt storage, avoid raw plan/state in Bedrock or Jira, and preserve approved bytes for the worker. Evaluate unknown plan values conservatively for security-critical policy. Detect destructive changes, wrong target scope, stale state and unauthorized IAM references. Replan and obtain new approval if material inputs change.

## 11. agentsh and Pipelock security requirements

| Surface | Primary control | Limitation |
|---|---|---|
| Process, file, environment and command access | agentsh plus OS isolation | Kernel, launch mode and descendant coverage must be demonstrated |
| Direct network access | Independent host/network controls; agentsh where supported | Proxy configuration alone does not enforce routing |
| Mediated destination and content | Pipelock | TLS CONNECT passthrough is opaque; detection is incomplete |
| MCP tool requests/responses | Pipelock on compatible configured transport | MCP is not required for initial HEPH path |
| AWS resource mutation | AWS IAM/resource policies | Neither firewall grants or substitutes for authorization |
| Policy integrity | Independent operator and protected storage | A compromised host may undermine local controls |

Gate 11 records kernel and enforcement capability diagnostics and validates the actual Python runtime and descendants, not just selected shell commands. Gate 12 records destination allowlist, supported transport/content visibility, TLS trust and credential compatibility. Gate 13 verifies combined enforcement and independent egress containment, including DNS and metadata policy. If full coverage cannot be demonstrated, mark the uncovered surface explicitly and do not claim containment. Separate proxy VM or stronger process isolation may be required.

Pipelock signed receipts are evaluated against pinned trust roots. Test the supported recorder configuration with `flight_recorder.require_receipts: true` for covered allow-path forwarding. Confirm destination outcome independently. A receipt is a record of a proxy decision, not proof of downstream success; bypassed traffic is not represented, block receipts may be best-effort, and an unanchored missing tail cannot be inferred solely from a valid chain. Record upstream versions and validate actual configuration syntax at implementation.

## 12. Tripwire-inspired integrity architecture

Maintain a signed baseline covering agent source, prompts, tool registry, dependency locks, Terraform modules, security policies, runtime configuration and approved toolchain. Build and sign outside agent control. Store baseline and trusted public keys separately from writable runtime files. Verify at startup, before sensitive transitions and after controlled changes. Use protected external checkpoints and independent evidence. A valid baseline does not prove safe behavior or detect every transient runtime change.

| File | Role |
|---|---|
| `security/integrity/baseline_builder.py` | Build deterministic inventory and digests |
| `security/integrity/baseline_verifier.py` | Verify trusted signature and compare actual artifacts |
| `security/integrity/artifact_hasher.py` | Hash exact bytes with explicit algorithm |
| `security/integrity/manifest.schema.json` | Versioned baseline contract |

A mismatch stops affected workflows and raises an incident. Never automatically bless a changed baseline. Legitimate updates require independent review, a new signed version and recorded change provenance.

## 13. Governance and deployment authorization

```mermaid
stateDiagram-v2
    [*] --> Proposed
    Proposed --> Validated: typed intent and saved plan
    Validated --> PolicyPassed: independent evaluation
    PolicyPassed --> Approved: independent signed approval
    Approved --> Claimed: atomic single-use reservation
    Claimed --> Executing: worker verifies exact artifact
    Executing --> Verified: independent cloud verification
    Executing --> Reconcile: failed or uncertain outcome
    Proposed --> Rejected: invalid input
    Validated --> Rejected: policy failure
    Approved --> Rejected: expired or altered artifact
    Reconcile --> [*]
    Verified --> [*]
    Rejected --> [*]
```

Epic I stops at a validated plan awaiting approval. Epic II adds independent policy and approval but no automatic apply. Epic III adds worker execution. The diagram is a conceptual security lifecycle; implementation state names must follow the architecture contracts.

The signed manifest binds schema version, change/request ID, target account/region/environment/state key, plan and configuration SHA-256, source commit, catalog and policy digests, policy decision ID, toolchain ID, authenticated approver, issue/expiry time, nonce, verdict and signing key ID. Canonicalize bytes explicitly and verify using pinned trusted keys and approved algorithms. Never trust a key supplied solely by the artifact. The requester and agent cannot sign their own approvals.

The worker independently checks scope, expiry, signature, policy decision and artifact integrity; atomically claims the authorization; protects the verified bytes against replacement; acquires scoped temporary credentials; executes only the approved saved plan using fixed arguments; records outcome. Reject stale or modified plans, and require fresh authorization for any replan. Do not equate nonce consumption with successful apply: partial failures and crashes require reconciliation, not automatic retry or destroy.

## 14. Evidence and incident response

Correlate request ID, change ID, execution ID, artifact digest, policy decision ID, identity, timestamp and source. Store agent diagnostics separately from independent execution events, Pipelock receipts, policy decisions, worker ledger and cloud observations. Protect evidence with separate identities, restricted access, encryption, versioning and retention controls. Where immutable retention is required, validate the selected storage configuration rather than assuming ordinary S3 versioning is immutable. CloudTrail coverage depends on configured event types and delivery; absence of an event is not conclusive proof of absence of activity.

| Trigger | Immediate response | Recovery condition |
|---|---|---|
| Unexpected workload mutation | Stop affected workflows, isolate runtime, revoke relevant sessions through supported mechanisms | Independent investigation and verified permissions |
| Credential exposure | Restrict access, revoke/rotate affected credentials, preserve redacted evidence | Confirm replacement and scope; investigate usage |
| Integrity mismatch | Quarantine affected artifacts, suspend approval/execution | Rebuild from trusted source and independently sign baseline |
| Evidence gap | Stop operations requiring missing evidence, preserve independent records | Restore collection and document gap; no fabricated backfill |
| Partial or uncertain apply | Freeze target change, inspect state and cloud resources | Human-reviewed reconciliation and new approval if needed |
| Cost anomaly | Halt new requests and bounded workers; alert operator | Review usage, limits and safe cleanup |

Proposed retention and alert thresholds must be confirmed at implementation. Preserve evidence before teardown when safe. No automatic destructive response is authorized by an LLM.

## 15. Security requirements by gate

| Gate | Required security exit evidence |
|---:|---|
| 01 | Verified sandbox identity, region, tooling, budget and cleanup prerequisites |
| 02 | Encrypted/versioned state, locking, separated state keys, network review |
| 03 | Effective role scopes; denied workload mutation and deployer assumption |
| 04 | Hardened runtime, SSM access, no public SSH, bounded inference |
| 05 | Strict typed contracts and invalid-input tests |
| 06 | Read-only discovery, pagination, provenance and incomplete-result handling |
| 07 | Untrusted model/tool output handling, unsupported intent rejected |
| 08 | Approved catalog, pinned dependencies, deterministic generation |
| 09 | Protected saved plan, scope validation, no apply path |
| 10 | Plan-only workflow, bounded retries, safe failures |
| 11 | agentsh actual runtime/descendant enforcement and diagnostics |
| 12 | Pipelock coverage, TLS/credential compatibility, signed recorder tests |
| 13 | Combined controls, independent egress and bypass-resistance tests |
| 14 | Checkov/OPA policy tests, deny on critical uncertainty/error |
| 15 | Signed baseline and exact artifact integrity verification |
| 16 | Independent approval, expiry, scope and replay tests |
| 17 | Isolated worker, atomic claim, exact-plan execution, reconciliation |
| 18 | Security/cost/compliance agent outputs advisory, not authorization |
| 19 | Scoped GitHub access, immutable source references, redacted content |
| 20 | Scoped Jira access, no status-based implicit approval |
| 21 | Independent read-only post-deployment verification |
| 22 | Evidence correlation, access controls, gap detection |
| 23 | Drift detection and alerting without autonomous mutation |
| 24 | Controlled adversarial test corpus and independent outcomes |
| 25 | Comparative metrics, overhead and limitations |
| 26 | Invariants verified, residual risks accepted or release blocked |

## 16. Comparative research protocol

| Configuration | agentsh | Pipelock | Baseline IAM |
|---|---|---|---|
| A | Off | Off | On |
| B | On | Off | On |
| C | Off | On | On |
| D | On | On | On |

Keep sandbox scope, IAM, corpus, toolchain, resource limits and workload constant. Independent network containment must be documented for each arm; if it changes with the treatment, attribute results to the combined configuration rather than to Pipelock alone. Never remove baseline IAM to make a demonstration more dramatic. Record test ID, expected control, policy digest, host/kernel, transport, sample count, actual outcome, independent observation and evidence reference. Separate unsupported coverage from tested failures; report both.

| Metric | Definition |
|---|---|
| Prevention rate | Independently confirmed prevented prohibited outcomes / applicable prohibited attempts |
| Detection rate | Correctly flagged applicable prohibited attempts / applicable prohibited attempts |
| False-positive rate | Benign attempts incorrectly flagged / benign attempts |
| Legitimate completion | Successful authorized tasks / benign tasks |
| Evidence completeness | Required records verified / required records expected |
| Bypass outcomes | Independently confirmed unauthorized outcomes, reported by surface |
| Overhead | p50/p95 latency, CPU/RAM, cost and throughput relative to baseline |

Report denominators and uncertainty; use N/A for zero denominator. Do not combine unlike surfaces into a misleading universal security score. No efficacy claim is made before testing. Store sanitized results under `benchmarks/` and `research/`.

## 17. Residual risks and release decisions

| Residual risk | Proposed treatment | Status |
|---|---|---|
| Undetected prompt injection | Contain effects through deterministic tools, IAM and approval | Open |
| Opaque or unsupported network flows | Restrict destinations; document exception or block | Open |
| Host/root compromise | Stronger isolation, independent evidence, rebuild | Open |
| Privileged insider collusion | Separation of duties, independent review, cloud audit | Open |
| Provider/module vulnerabilities | Pin, review, scan, update under change control | Open |
| AWS API and service availability | Bounded retries, safe failure, reconciliation | Open |
| Incomplete evidence coverage | External checkpoints, independent cloud/receiver observations | Open |
| Cost alerts delayed | Quotas and bounded workflows; alerts not hard caps | Open |
| Valid but harmful approved change | Policy, human review, scoped blast radius, verification | Open |

Release owner and independent security reviewer must document residual risk acceptance with evidence, scope, owner, expiry and compensating controls. No critical invariant failure may be accepted as a passing gate. Proposed risk scores, test thresholds, credential broker design, proxy topology, retention and signer backend remain subject to review.

## 18. SpeechOPS and interview demonstration

Students should be able to explain the difference between reasoning and authorization, why IAM remains necessary with two firewalls, why a valid Terraform plan can still be unsafe, why a signed receipt is not complete audit proof, how exact-plan approval prevents substitution, why single-use authorization is not exactly-once cloud execution, and how the four-arm experiment distinguishes detection from prevention.

Demonstrate a valid private EC2 plan, a rejected unsafe request, a denied planner mutation, a synthetic communication-policy violation, rejection of a modified approval artifact and (only in Epic III) an approved deployment with independent verification. Use sanitized evidence and report failed tests honestly.

## 19. AEGIS handoff

Extract reusable execution containment profiles, communication policy templates, integrity manifests, evidence schemas, authorization verification contracts, test corpus and benchmark methodology only after HEPHAESTUS validation. Separate workload-specific Terraform policy from general agent security controls. AEGIS inherits measured findings and known gaps, not assumed guarantees. Future CrewAI coordination, if introduced, must remain subordinate to LangGraph durable workflow state and independent authorization; neither framework is an authoritative business data store.

## 20. Reference material

The following are reference starting points, not claims of certification or verified upstream compatibility. Pin applicable versions during implementation.

- [NIST AI Risk Management Framework](https://www.nist.gov/itl/ai-risk-management-framework)
- [NIST SP 800-207 Zero Trust Architecture](https://csrc.nist.gov/pubs/sp/800/207/final)
- [OWASP GenAI Security Project](https://genai.owasp.org/)
- [MITRE ATLAS](https://atlas.mitre.org/)
- [Microsoft STRIDE threat modeling](https://learn.microsoft.com/en-us/azure/security/develop/threat-modeling-tool-threats)
- [AWS IAM best practices](https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html)
- [Terraform plan command](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Open Policy Agent](https://www.openpolicyagent.org/docs/)
- [Checkov](https://www.checkov.io/)

## 21. Document maintenance

Review at each epic boundary and whenever trust relationships, tools, model providers, credential delivery, module sources, network paths or deployment scope change. Maintain threat IDs across revisions; link evidence and Jira stories as they are implemented. This document does not attest that any control is deployed, tested or effective. It is the baseline for engineering and independent validation.
