# HEPHAESTUS
## Autonomous Cloud Infrastructure Management — System Architecture

| Document control | Value |
|---|---|
| Project | HEPHAESTUS (HEPH) |
| Organization | Daneel Center of Cloud, AI & DevOps |
| Version | 0.1.0 — architecture baseline |
| Date | 2026-12-19 |
| Status | Gates 01–17 implemented and offline-validated; live enforcement acceptance and Gates 18–26 pending |
| Initial environment | AWS development sandbox, Linux x86-64, Amazon Bedrock |
| Project tracking | [HEPH-1](https://theowaf.atlassian.net/browse/HEPH-1) · [HEPH-2](https://theowaf.atlassian.net/browse/HEPH-2) · [HEPH-3](https://theowaf.atlassian.net/browse/HEPH-3) · [HEPH-4](https://theowaf.atlassian.net/browse/HEPH-4) |

> **Hephaestus builds. AEGIS protects.**
>
> The agent may propose infrastructure. It must never grant itself the authority to deploy it.

---

## 1. Executive summary

HEPHAESTUS is an enterprise-oriented research and teaching platform for autonomous cloud infrastructure management. It converts natural-language infrastructure requests into structured intent, discovers existing resources, selects approved infrastructure modules, creates and validates Terraform plans, and ultimately executes independently authorized changes through an isolated deterministic worker.

The central research question is not whether an LLM can generate Terraform. It is whether an enterprise can safely delegate infrastructure work to an AI system while retaining control over identity, permissions, execution, communications, change approval, and evidence.

HEPHAESTUS is the first concrete workload from which the later AEGIS security architecture will be derived. It is not dependent on AEGIS, Kong, the Central MCP Hub, or the Deterministic Governance Core (DGC) to complete its initial planning milestone. Those systems are later integration candidates, not mandatory prerequisites.

### 1.1 Success criteria

- Turn supported requests into validated infrastructure plans without manual HCL authoring.
- Discover AWS resources under a bounded, read-only identity and represent relationships accurately.
- Separate reasoning, planning, authorization, deployment, and verification.
- Enforce an approved Terraform module catalog and constrain executable supply-chain inputs.
- Prevent the agent runtime from obtaining workload mutation authority.
- Evaluate agentsh and Pipelock independently and together, using controlled tests.
- Bind deployment approval to the exact plan, source, target and policy decision.
- Produce independently verifiable evidence and repeatable interview demonstrations.

### 1.2 Scope by release

| Release | Capability | Exit boundary |
|---|---|---|
| R1 / Epic I | Discover, reason, generate, validate, plan | `AWAITING_APPROVAL` — no workload apply |
| R2 / Epic II | Execution and communications enforcement, governance | Independently approved artifact; no automatic apply |
| R3 / Epic III | Isolated deployment worker and enterprise integrations | Verified sandbox deployment |
| R4 / Epic IV | Drift, adversarial evaluation, benchmarking | Documented acceptance and AEGIS handoff |

All claims of enforcement and security effectiveness remain hypotheses until tested in the actual runtime. No AWS resources, repository implementation or security benchmarks are delivered by this document alone.

## 2. Architectural principles

1. **Reasoning is not authorization.** Model output is untrusted input to deterministic validation.
2. **Separate principals.** Planner, bootstrap operator, approval authority, deployer and verifier are distinct security roles. They need not all be separate services in the first lab, but their permissions must remain separate.
3. **Least privilege from Gate 01.** Advanced firewalls arrive in Epic II; IAM, scoped resources, network controls and secret hygiene are mandatory earlier.
4. **Approved modules before arbitrary code.** Prefer typed parameters to LLM-generated HCL. The latter is an isolated research experiment only.
5. **Fail closed on security-relevant ambiguity.** Incomplete inventory, unsupported intent, stale approval, uncertain identity, failed validation or missing required evidence must not trigger deployment.
6. **Evidence outside agent control.** Logs written by the agent are useful diagnostics, not independent proof of its actions.
7. **Cloud control plane is authoritative.** A proxy allow or successful command is not equivalent to a successful cloud operation.
8. **Reproducibility over magic.** Pin dependencies, document configurations, retain sanitized test results, and run gate checks.
9. **Human oversight where consequences matter.** No self-approval, autonomous privilege escalation or production mutation in the initial release.
10. **Bounded automation.** Explicit resource, time, cost, retry, environment and concurrency limits are part of the system contract.

## 3. Business use case and actors

A cloud engineering team receives requests for standard infrastructure across AWS accounts. Engineers want faster discovery, consistent designs, validated Terraform and auditable changes, without granting an AI agent blanket administrator privileges.

| Actor | Authorized function | Explicit restriction |
|---|---|---|
| Requester | Submit a supported request and view its status | Cannot approve own request by default |
| Bootstrap operator | Provision and maintain management foundations | Not used as the agent identity |
| Agent runtime | Interpret requests; invoke bounded tools | No workload writes, no assumption of deployer role |
| Planner | Read resources/state; create plan artifacts | No state mutation beyond approved lock operations; no apply |
| Security administrator | Maintain policies, keys, module allowlists | Cannot silently replace approved artifacts |
| Approver | Independently authorize a specific plan | Cannot delegate approval to model output |
| Deployment worker | Execute exact approved plan | No arbitrary commands or replanning |
| Verification identity | Independently inspect resulting resources | Read-only target access |
| Auditor | Verify events, decisions, receipts and cloud records | No operational mutation privileges |

### 3.1 Initial workload catalog

Initial mandatory reference case: private Ubuntu EC2 with encrypted gp3 root volume, no public IP, IMDSv2 required, approved security group, required tags and SSM-based administration where connectivity is configured. EBS, security-group and S3 modules extend the catalog, but the first complete workflow must not depend on implementing every resource type.

The lab may discover existing VPCs, subnets, routes, security groups, instances, volumes, approved AMIs, and bounded S3/IAM metadata. ALB, RDS, ECS, EKS and cross-cloud provisioning are later extensions. No production infrastructure, public SSH ingress, unrestricted security groups, arbitrary IAM creation, or destructive changes are within the initial workload scope.

## 4. Logical architecture

```mermaid
flowchart TD
    U[Cloud engineering requester] --> CLI[HEPH CLI / request interface]
    CLI --> I[Intent agent]
    I --> O[LangGraph orchestrator]
    O --> D[Deterministic discovery]
    D --> A[Architecture agent]
    A --> M[Approved module selector]
    M --> T[Terraform configuration generator]
    T --> V[Deterministic validation and planning]
    V --> S[Protected plan and summary artifacts]
    S --> P[Independent policy evaluation / Epic II]
    P --> H[Independent human approval / Epic II]
    H --> W[Isolated deployment worker / Epic III]
    W --> AWS[AWS workload resources]
    AWS --> Q[Independent verification / Epic III]
    D --> E[Evidence collector]
    V --> E
    P --> E
    H --> E
    W --> E
    Q --> E
```

The diagram is a logical dependency view, not a literal network topology. The deployment worker does not execute inside the agent process. In Epic I the flow stops after creating a protected plan and reporting `AWAITING_APPROVAL`.

### 4.1 Component responsibilities

| Component | Type | Input → output |
|---|---|---|
| CLI (`heph.py`) | Deterministic interface | Request text → request ID/status |
| Intent agent | Bedrock-backed reasoning | Text → typed infrastructure request |
| Discovery agent | Deterministic Boto3 service | Authorized scope → timestamped inventory |
| Architecture agent | Bedrock-backed reasoning | Intent + inventory → desired state proposal |
| Module selector | Deterministic | Proposal + trusted catalog → module reference and parameters |
| Terraform agent | Deterministic generator initially | Typed parameters → restricted configuration |
| Validation agent | Deterministic subprocess wrapper | Configuration → saved plan and redacted summary |
| Orchestrator | LangGraph workflow | Typed state → controlled transitions |
| Policy evaluator | Checkov / OPA, Epic II | Config + plan + policy bundle → allow/deny |
| Approval service | Independent signer, Epic II | Reviewed artifacts → signed authorization |
| Deployment worker | Deterministic, Epic III | Verified authorization + plan → apply result |
| Verification agent | Independent read-only checks, Epic III | Expected state → observed state and findings |
| Security/cost/compliance agents | Advisory, Epic III | Findings and plan summary → recommendations |
| Evidence collector | Independent services, progressive | Trusted events → correlated records |

Pydantic provides schema validation, not a security boundary by itself. LangGraph controls workflow sequencing, not IAM. CrewAI may be evaluated later for collaborative analysis but is not required for the MVP.

## 5. Physical deployment architecture

### 5.1 AWS sandbox topology

```mermaid
flowchart LR
    OP[Human bootstrap operator] --> AWSAPI[AWS control plane]
    subgraph AWS[Dedicated development AWS account]
      subgraph MVPC[Management VPC]
        subgraph MS[Management private subnet]
          AR[EC2-01: agent runtime]
          PX[Pipelock: separate protected boundary / Epic II]
          DW[EC2-02: deployment worker / Epic III]
        end
      end
      subgraph TVPC[Workload VPC]
        SA[Private subnet A]
        SB[Private subnet B]
        EC[Managed EC2 / EBS]
        SA --> EC
      end
      S3[(S3: isolated state and plan stores)]
      BR[Bedrock Runtime]
      CT[CloudTrail / CloudWatch]
      AR --> S3
      AR --> BR
      AR -. Epic II mediation .-> PX
      DW --> S3
      DW --> AWSAPI
      AWSAPI --> EC
      AWSAPI --> CT
    end
```

AWS API calls provision/discover resources; management-to-workload VPC peering is not necessary for control-plane access. If a workload health check later needs private data-plane connectivity, design a separate explicitly authorized route. S3 and Bedrock are regional AWS services, not VPC-resident applications.

### 5.2 Proposed initial sizing and addressing

| Item | Proposed baseline |
|---|---|
| Runtime host | Ubuntu 24.04 LTS x86-64, t3.large, 30 GiB encrypted gp3 |
| Deployment worker | t3.medium, 30 GiB encrypted gp3; provision in Epic III |
| Management VPC | `10.40.0.0/16`; private subnet `10.40.10.0/24` |
| Workload VPC | `10.50.0.0/16`; private subnets `10.50.10.0/24`, `10.50.20.0/24` in distinct AZs |
| Region | Configurable; proposed `us-east-1`, subject to approved model and service availability |
| Administrative access | Systems Manager Session Manager, no inbound SSH by default |
| LLM | Bedrock approved model or inference profile, configured outside source code |

CIDRs, instance types and region are design defaults, not detected facts about the user's AWS account. Check for overlap, quotas, AMI availability, pricing, kernel compatibility and Bedrock entitlement during Gate 01. Use account ID and region assertions before every cloud-facing gate. The sandbox must be isolated from production credentials and resources.

### 5.3 Network egress and private connectivity

A private subnet alone does not provide access to AWS APIs or package repositories. Choose a documented connectivity profile during bootstrap:

- **Private-first:** required regional interface endpoints (e.g., SSM-related services, Bedrock runtime, EC2, STS as needed), S3 gateway endpoint, private DNS, plus an explicitly controlled path for package/provider artifacts.
- **Lab alternative:** controlled NAT egress with restricted outbound rules and no public instance addresses. Document NAT/endpoint costs and remove unused infrastructure during teardown.

Exact endpoint list depends on region, SSM agent version, API use and whether CloudWatch, KMS or other services are required. Restrict endpoint policies where supported. Use trusted DNS and account for DNS traffic in containment tests. The Pipelock path in Epic II must be enforced by host/network controls, not merely configured through proxy environment variables.

### 5.4 Infrastructure lifecycle

Use human-operated Terraform for bootstrap, networks, roles and runtime. The management foundation is never managed by the initial autonomous workload workflow. Deployment identities must not be able to alter management VPCs, trust policies, logging or their own permissions. Bootstrap and workload teardown are separate, documented operations. Clean up lab workloads, endpoints/NAT and EC2 resources when finished; preserve evidence and state only according to policy.

## 6. Terraform state and module supply chain

### 6.1 State boundaries

| State scope | Example key | Writers |
|---|---|---|
| Bootstrap | `bootstrap/terraform.tfstate` | Human bootstrap operator |
| Management | `dev/management/terraform.tfstate` | Authorized foundation operator |
| Workload foundation | `dev/workload-foundation/terraform.tfstate` | Authorized foundation operator |
| Managed EC2 | `dev/managed/ec2/terraform.tfstate` | Deployment worker only after Epic III |

Use S3 server-side encryption, versioning, public access block, TLS-only bucket policy and narrowly scoped access. Use native S3 lockfile locking with a compatible pinned Terraform version (`use_lockfile = true`); validate lock creation/deletion permissions separately from state-object writes. Bootstrap state creation must avoid a circular backend dependency; migrate local bootstrap state securely or use a separately pre-provisioned backend. Prevent multiple workflows from racing on the same state key. Planning may need to create and remove a lock object; this is not permission to change infrastructure or overwrite the state object. Confirm actual backend/provider behavior through integration tests rather than assuming read-only IAM alone is sufficient.

Plan binaries, state and `terraform show -json` output can expose secrets. Never commit them to Git, send raw plans to an LLM, or attach raw artifacts to Jira. Store encrypted objects with restricted access and retention, and expose only redacted summaries.

### 6.2 Module catalog

```text
infra/terraform/catalog/
├── ec2/
├── ebs/
├── security-group/
└── s3/
```

Each module contains Terraform source, typed variable declarations, outputs, version constraints, `metadata.json`, `constraints.json`, and tests. A trusted catalog manifest binds the module ID to an immutable source revision and digest. Module names and locations are resolved by deterministic code, not model-provided file paths or URLs.

Example catalog metadata (illustrative):

```json
{
  "module_id": "aws.ec2.private",
  "version": "0.1.0",
  "resource_type": "ec2",
  "source_ref": "approved-catalog-revision",
  "allowed_environments": ["dev"],
  "requires": ["approved_subnet", "approved_ami", "approved_security_group"],
  "constraints": {
    "public_ip": false,
    "encrypted_root_volume": true,
    "imds_tokens": "required"
  }
}
```

Terraform/provider versions and dependency lockfiles are pinned and reviewed. Remote modules, providers and binaries must come from approved immutable sources; use checksums and a trusted provider mirror/cache when practical. Exclude unapproved provisioners, `external` data sources, local execution hooks and user-controlled provider configurations. An arbitrary HCL generation experiment may run only in a separate disposable environment with no sensitive credentials or deployment permissions.

### 6.3 Execution contract

The planner invokes a fixed executable and explicit argument array, never shell interpolation. Use a bounded working directory, constrained environment variables, trusted provider cache, timeouts, sanitized output and structured exit codes. Treat Terraform plan's detailed exit status correctly: with `-detailed-exitcode`, 0 means no changes, 2 means changes, and 1 means an error.

Illustrative sequence (operator/tool wrapper only):

```bash
terraform init -input=false -lockfile=readonly
terraform fmt -check
terraform validate -json
terraform plan -input=false -detailed-exitcode -out=approved.tfplan
terraform show -json approved.tfplan
```

The initial lockfile must be created by a trusted operator before `-lockfile=readonly` is used. Never infer deployment permission from a valid plan. In Epic III the isolated worker may execute `terraform apply -input=false approved.tfplan` only after all independent authorization checks pass. If the plan is stale, invalid or altered, stop and request a fresh plan and approval; never silently regenerate it during apply.

## 7. Identity and trust boundaries

| Principal | Minimum scope | Prohibited |
|---|---|---|
| Bootstrap role | Foundation provisioning and scoped IAM setup | Use by reasoning runtime |
| Runtime role | Bedrock inference, controlled artifact operations; scoped discovery/planner assumption if needed | Target workload writes and deployer assumption |
| Discovery role | Explicit read/list/describe actions on approved account/region | Secret retrieval and write APIs |
| Planner role | Approved read APIs, state read and dedicated lock object operations, scoped plan output | Workload mutation, state overwrite, role modification |
| Approver | Review and sign approved change manifest | Runtime access to signing keys |
| Deployment role | Scoped workload provisioning, required state writes, bounded PassRole if unavoidable | Foundation/IAM administration, audit deletion, arbitrary role assumption |
| Verifier | Read-only resource health and config checks | Infrastructure mutation |
| Evidence writer/auditor | Append/collect or read/verify respectively | Delete/overwrite protected records or access unrelated secrets |

Prefer short-lived AWS credentials and EC2 instance profiles over long-lived keys. Role trust policies and permission boundaries must prevent privilege escalation; IAM policy simulation plus real sandbox negative tests are needed. Where AWS actions do not support resource-level restrictions, constrain account, region, tags and surrounding controls where supported; document residual scope. An IAM role name is not proof of permissions.

**Credential delivery constraint for Epic II:** blocking metadata access from a confined process may break the standard AWS SDK instance-profile credential chain. Establish a tested credential path that does not expose privileged host credentials: for example an isolated, narrowly scoped credential broker or externally launched worker with short-lived credentials. A broker must authenticate callers and never issue deployer credentials to agents. Do not broadly exempt the metadata service or introduce static credentials to make proxy tests pass. Bedrock request signing, AWS SDK refresh, STS and Terraform provider behavior are compatibility gates.

## 8. Data contracts and workflow state

Use strict Pydantic schemas with unknown fields rejected, constrained enums, bounded strings/numbers, validated resource references and schema versions. Resource IDs and account identity come from trusted discovery and configuration, not free text supplied by the LLM. Treat tags, tool responses, repository content and inventory descriptions as untrusted data, not instructions.

| Contract | Required data |
|---|---|
| InfrastructureRequest | schema version, request ID, authenticated requester reference, scope, resource type, typed parameters |
| InventorySnapshot | account, region, capture time, completeness status, resource records, relationship edges, errors |
| DesiredState | request ID, inventory reference, selected module candidate, parameter proposal, rationale |
| ModuleSelection | immutable catalog revision, module digest, validated parameters |
| PlanArtifact | plan ID, request ID, scope, source commit, config/plan hashes, toolchain version, protected artifact reference |
| PlanSummary | changes by action, resource types, findings, redaction status |
| PolicyDecision | decision ID, policy version/digest, artifact digest, verdict, rule IDs |
| ApprovalManifest | signed authorization over plan, scope, policy, approver, expiration and nonce |
| ExecutionResult | change ID, worker identity, result, timestamps, cloud request references when available |
| EvidenceEvent | schema version, producer, event type, timestamp, correlation ID, integrity reference |

Example request (illustrative, not an API specification):

```json
{
  "schema_version": "1.0",
  "request_id": "HEPH-REQ-0001",
  "environment": "dev",
  "resource_type": "ec2",
  "parameters": {
    "instance_type": "t3.medium",
    "operating_system": "ubuntu-24.04",
    "subnet_type": "private",
    "public_ip": false,
    "ebs_encrypted": true,
    "ebs_size_gb": 30,
    "monitoring": true
  }
}
```

Authoritative account, region and principal context are attached by the trusted request handler. The architecture agent must use a complete, fresh inventory or stop with `NEEDS_DISCOVERY`. Discovery pagination, partial access, throttling and missing data are explicit states. Do not confuse access denied with no resources.

### 8.1 Workflow state machine

```mermaid
stateDiagram-v2
    [*] --> RECEIVED
    RECEIVED --> INTENT_VALIDATED
    INTENT_VALIDATED --> DISCOVERED
    DISCOVERED --> DESIGN_PROPOSED
    DESIGN_PROPOSED --> CONFIG_GENERATED
    CONFIG_GENERATED --> PLAN_VALIDATED
    PLAN_VALIDATED --> AWAITING_APPROVAL
    AWAITING_APPROVAL --> APPROVED: Epic II
    AWAITING_APPROVAL --> REJECTED: denial or expiry
    APPROVED --> EXECUTING: Epic III independent worker
    EXECUTING --> VERIFYING
    EXECUTING --> FAILED: apply error / uncertain outcome
    VERIFYING --> COMPLETED
    VERIFYING --> FAILED: verification mismatch
    RECEIVED --> REJECTED: invalid request
    DISCOVERED --> FAILED: incomplete inventory
    CONFIG_GENERATED --> FAILED: validation error
    FAILED --> [*]
    REJECTED --> [*]
    COMPLETED --> [*]
```

Implement bounded retries only for transient, safe read/planning operations. Persist state and trace IDs without persisting unnecessary sensitive content. A retry never duplicates an apply. Unknown apply outcomes require reconciliation with state and cloud records before any further authorized change. Terraform is not transactional; partial apply is possible. Rollback must be an independently reviewed plan or a documented human-operated recovery, not an unreviewed autonomous destroy.

## 9. Runtime security: agentsh and Pipelock (Epic II)

The security experiment starts with a functioning but least-privilege plan-only baseline. Use only synthetic credentials, isolated lab destinations and disposable workloads for adverse testing. No unrestricted cloud credentials are introduced even in the baseline.

```mermaid
flowchart LR
    subgraph EXEC[Agent execution boundary]
      AG[HEPHAESTUS runtime and child processes]
      AS[agentsh policy and enforcement]
      AG --- AS
    end
    AS --> NET[Independent host egress containment]
    NET --> PL[Pipelock proxy / MCP mediation]
    PL --> AL[Approved AWS endpoints and tool servers]
    AS --> EC[Independent evidence collector]
    PL --> EC
    IAM[Cloud IAM and resource policies] -. enforce at destination .-> AL
    OP[Security operator] --> AS
    OP --> PL
```

### 9.1 agentsh: execution-layer control

- Protect the agent workspace, restrict file operations and prohibit access to unrelated credentials and security policies.
- Allow narrowly bounded commands and subprocess behavior; do not allow arbitrary interpreters to bypass command restrictions.
- Restrict network connections to approved mediation paths and deny unauthorized privilege escalation.
- Capture structured execution events, including denied operations and process/session context.
- Establish an operator-owned policy baseline; profile legitimate workflows in a restricted observation environment before enforcing reviewed rules.

A policy allowing a binary name is not sufficient. Verify its arguments, working directory, descendants, environment, filesystem access and direct socket activity. Agentsh enforcement is dependent on the host kernel and launch mode. Gate 11 must record actual security capability diagnostics and demonstrate enforcement across the runtime and its subprocesses; merely wrapping selected shell commands is insufficient for a Python agent that can call SDKs directly. Keep policy files and audit sinks outside agent write permissions. If full containment is unavailable, do not describe the environment as fully enforced.

### 9.2 Pipelock: communication-layer control

- Restrict approved destinations and inspect supported mediated traffic for secret leakage, injection and SSRF.
- Inspect MCP tool requests and responses when a compatible MCP path is configured.
- Record signed decisions and correlate them with independent execution events.
- Start with a narrowly scoped allowlist and reviewed content rules; test legitimate AWS authentication and streaming flows before enforcing.

HTTPS CONNECT without TLS interception does not expose inner request or response content. Use a supported content-visible mediation path where justified, and test trust roots, certificate validation, AWS SigV4, credential refresh, Bedrock streaming, Terraform providers and MCP transport behavior. Do not disable certificate validation. If a necessary flow cannot be inspected, document the exception, limit it by destination/identity, and do not claim DLP coverage for it. Keep the proxy CA and signing keys inaccessible to the agent. Prevent direct egress independently, including unmediated DNS, alternative protocols and metadata paths. Where proxy-hosted credentials are needed, design a separate trusted credential mechanism.

Pipelock is not an authorization engine for AWS business operations. An allow verdict means its configured boundary admitted the communication, not that an infrastructure change was approved or successfully performed. Prompt injection and DLP detection are incomplete by nature.

### 9.3 Deployment topology decisions

| Stage | Topology | Exit condition |
|---|---|---|
| EC2 lab | Agent under validated agentsh containment; separately controlled Pipelock process or VM | Agent cannot reach unapproved destinations or edit controls |
| Container extension | Separate agent and proxy workloads, restricted network and host capabilities | Direct egress and capability escalation tests pass |
| Kubernetes extension | Dedicated security namespace, separate proxy pods, enforced NetworkPolicies and compatible runtime controls | Node/runtime capabilities verified; bypass tests pass |

The original EC2 design uses a common management host for cost reasons. A separate proxy VM is preferred if process and key isolation on the common host cannot be demonstrated. Do not stack two incompatible sandbox modes without testing. In Kubernetes, ordinary NetworkPolicies govern pod-level traffic, so a proxy sidecar sharing the agent pod is not by itself a sufficient egress enforcement mechanism. Kubernetes migration is a later extension, not a required Epic I outcome.

### 9.4 Security ownership matrix

| Control | Primary enforcement | Secondary verification |
|---|---|---|
| Unauthorized filesystem access | agentsh and OS isolation | Independent audit events |
| Unapproved command/process | agentsh and execution wrapper | Runtime telemetry |
| Direct outbound network | Host/network containment, agentsh where supported | Controlled connection tests |
| Mediated secret/injection detection | Pipelock | Synthetic security corpus |
| Cloud resource mutation | AWS IAM and resource policies | CloudTrail and state checks |
| Unsafe infrastructure design | OPA/Conftest and Checkov | Independent plan review |
| Plan tampering/replay | Approval verifier and protected artifact store | Signature/hash verification |
| Privilege escalation | IAM trust, boundaries, OS isolation | Negative authorization tests |
| Audit manipulation | Separate evidence identity/storage | Independent verification and checkpoints |

## 10. Deterministic governance and deployment protocol

### 10.1 Policy decision points

Evaluate schema constraints before module selection, approved catalog constraints before rendering, and deterministic policy rules against configuration and plan before approval. Epic II introduces Checkov and OPA/Conftest as independent controls. Initial checks include public IP/SSH restrictions, encrypted storage, required tags, permitted regions/types, approved security groups, disallowed destructive changes, approved IAM references and permitted module digests. Findings requiring interpretation must not be overridden by model reasoning. Policy errors, unavailable policy engines and undecidable security-critical checks deny authorization by default.

A future DGC adapter may consume canonical events and decisions, but the initial independent policy and approval components must work without DGC. The DGC should not be placed in the live path until its availability, schema compatibility and failure semantics have been validated.

### 10.2 Signed approval manifest

The following is an illustrative contract, not a signed artifact:

```json
{
  "schema_version": "1.0",
  "change_id": "HEPH-CHG-0001",
  "request_id": "HEPH-REQ-0001",
  "target_account": "<sandbox-account-id>",
  "target_region": "us-east-1",
  "environment": "dev",
  "state_key": "dev/managed/ec2/terraform.tfstate",
  "plan_sha256": "<digest>",
  "config_sha256": "<digest>",
  "source_commit": "<commit>",
  "catalog_sha256": "<digest>",
  "policy_bundle_sha256": "<digest>",
  "policy_decision_id": "<decision-id>",
  "toolchain_id": "<pinned-toolchain>",
  "approver_id": "<authenticated-independent-approver>",
  "issued_at": "<UTC timestamp>",
  "expires_at": "<UTC timestamp>",
  "nonce": "<unique-single-use-nonce>",
  "verdict": "approved",
  "signing_key_id": "<trusted-key-id>"
}
```

Sign a precisely specified canonical representation of this manifest using an independent signing identity (e.g., asymmetric KMS signing or an isolated Ed25519 key in the lab). Keep signature bytes separate from the signed payload. Pin trust roots in the worker, validate algorithm/key identity, and protect the signing service from agent access. Store the approval in a protected record with an atomic single-use claim; timestamps alone do not prevent replay.

### 10.3 Deployment worker transaction

1. Retrieve the plan and manifest from protected storage using trusted references, not agent-supplied paths.
2. Verify signature, approver identity, expiry, target account/region, state key, policy decision, catalog, source and pinned toolchain.
3. Verify plan/config bytes against approved hashes; independently check current policy and stale-plan conditions.
4. Atomically reserve the authorization nonce and serialize work for the target state key. Do not let concurrent workers execute the same approval.
5. Acquire scoped deployment credentials inside the worker and confirm target identity. Execute only the saved plan. Never accept an arbitrary shell command from the agent.
6. Record result and independent cloud evidence. On uncertain or failed apply, reconcile before reauthorization; never retry apply blindly.
7. Verify actual resources via an independent read-only identity. Report `COMPLETED` only after required checks pass.

Any changes to plan bytes, code, target, policy, approval scope or trusted toolchain require revalidation and, when material, a new signed approval. Protect the artifact between verification and execution using an immutable object version or an isolated read-only copy to prevent time-of-check/time-of-use substitution.

## 11. Evidence, integrity and observability

### 11.1 Evidence architecture

```mermaid
flowchart TD
    A[Agent workflow events] --> N[Evidence normalization]
    B[agentsh execution events] --> N
    C[Pipelock signed receipts] --> V[Receipt verification]
    V --> N
    D[Policy decisions and approvals] --> N
    E[Worker and Terraform results] --> N
    F[CloudTrail and independent resource checks] --> N
    N --> S[(Protected evidence store)]
    N --> M[Operational metrics]
    S --> Q[Audit and correlation / DGC adapter later]
    M --> G[Prometheus and Grafana / Epic III]
```

Each event contains the producer identity, trusted or producer-reported correlation ID (explicitly distinguished), UTC timestamp, scope, action, verdict, outcome, artifact digest and reference to raw protected evidence when applicable. Distinguish `ALLOW`, `DENY`, `WARN`, `ERROR`, `UNKNOWN` and actual execution success. Do not correlate solely by agent-supplied IDs; use trusted boundary-generated IDs, proxy action IDs, worker records, AWS request IDs where available and time windows. Mark uncertain joins and missing sources explicitly.

Pipelock's recorder can use signed, hash-linked decision records and configured fail-closed allow-path receipts. The initial R2 research configuration must test a live signed recorder with `flight_recorder.require_receipts: true`. Verify signatures against pinned keys, not a public key supplied by the same untrusted receipt. Coverage is transport-specific; clean stream frames may be summarized and block receipts can be best-effort. The receipts do not establish complete coverage of traffic that bypassed the proxy or successful downstream action. Chain verification also cannot prove that an unanchored tail or entire unobserved run was not removed. Retain external checkpoints and copies; document completeness limits.

### 11.2 Tripwire-inspired integrity baseline

Maintain an operator-owned signed manifest covering agent source, system prompts, approved tool definitions, module catalog, dependency locks, configuration and security policies. Verify at startup and before sensitive transitions, and generate drift findings. Approved changes follow controlled review and re-signing. Dynamic memory, RAG documents and operational state require versioning, provenance and separate validation rather than static hashes alone. A valid baseline does not prove safe behavior.

### 11.3 Storage and operational telemetry

- Separate state, plan, application logs and security evidence; use encryption and narrowly scoped identities.
- Redact secrets from summaries, prompts, metrics labels and logs; restrict raw evidence and sensitive Terraform files.
- Use versioning and independently administered retention/immutability where appropriate. The proposed lab retention is 30 days for operational logs and 90 days for sanitized test evidence; actual organizational and legal retention policies must override these defaults. Do not assume a financial records retention rule applies universally.
- Monitor workflow latency, failure rate, Bedrock invocation volume, token usage, planning time, denied operations, receipt failures, queue health and evidence completeness.
- Keep metrics/admin interfaces inaccessible to agent workloads; collect via a monitoring-only identity/network path.
- Do not treat absence of an alert as proof of safety.

## 12. Operational and non-functional requirements

| Domain | Initial requirement |
|---|---|
| Availability | Single runtime for lab; failure stops new planning safely; no production SLA claimed |
| Recovery | Preserve protected artifacts/state; rebuild runtime from pinned IaC; explicit recovery and teardown runbooks |
| Performance | Capture p50/p95 planning and proxy latency, runtime CPU/RAM, throughput and model latency; establish baseline before imposing thresholds |
| Cost | Budget alerts, capped workflow retries/concurrency/token usage, allowed instance types, teardown; budget notifications are not hard spending limits |
| Reliability | Pagination, throttling/backoff, typed failure states, timeouts, lock handling and idempotent request tracking |
| Privacy | Minimize cloud metadata sent to Bedrock; never send secrets, raw plans or state; use synthetic lab data |
| Change management | Versioned policies and modules, reproducible builds, reviewable pull requests, independent approvals |
| Access | No production credentials, no public inbound SSH, no broad admin role for agents |
| Testing | Unit, integration, negative authorization, controlled adversarial and end-to-end acceptance tests |

## 13. Repository organization (proposed)

```text
HEPHAESTUS/
├── README.md
├── architecture.md
├── directory.md
├── threat-model.md
├── heph.py
├── pyproject.toml
├── infra/
│   └── terraform/
│       ├── bootstrap/
│       ├── modules/
│       │   ├── network/
│       │   └── runtime/
│       ├── environments/dev/
│       │   ├── management/
│       │   └── workload-foundation/
│       └── catalog/
│           ├── ec2/
│           ├── ebs/
│           ├── security-group/
│           └── s3/
├── agents/
│   ├── intent_agent.py
│   ├── orchestrator_agent.py
│   ├── discovery_agent.py
│   ├── architecture_agent.py
│   ├── terraform_agent.py
│   ├── validation_agent.py
│   ├── security_agent.py
│   ├── cost_agent.py
│   ├── compliance_agent.py
│   ├── change_management_agent.py
│   └── verification_agent.py
├── workflows/
│   ├── planning_workflow.py
│   └── deployment_workflow.py
├── schemas/
├── security/
│   ├── iam/
│   ├── agentsh/
│   ├── pipelock/
│   ├── opa/
│   └── integrity/
├── governance/
│   ├── policy/
│   └── approval/
├── workers/
│   ├── plan_verifier.py
│   └── terraform_executor.py
├── integrations/
│   ├── bedrock/
│   ├── github/
│   └── jira/
├── telemetry/
│   ├── collectors/
│   ├── prometheus/
│   └── grafana/
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── security/
│   └── acceptance/
├── gates/
│   ├── gate01.md
│   └── ... gate26.md
└── scripts/validation/
```

Paths are provisional; `directory.md` will be the detailed inventory. Use `.gitignore` to exclude state, plans, private keys, credentials, local config and sensitive runtime outputs. Do not rely on `.gitignore` alone as a secret-control mechanism. Do not check real evidence containing sensitive data into the repository.

## 14. Engineering roadmap — four Epics, 26 Gates

### Epic I — Autonomous Infrastructure Management ([HEPH-1](https://theowaf.atlassian.net/browse/HEPH-1))

| Gate | Jira | Deliverable and acceptance boundary |
|---|---|---|
| 01 | [HEPH-5](https://theowaf.atlassian.net/browse/HEPH-5) | Account/region assertions, prerequisites, toolchain versions, budget and safety preflight; wrong account fails without provisioning |
| 02 | [HEPH-6](https://theowaf.atlassian.net/browse/HEPH-6) | Human-provisioned backend and foundation networks; locking, encryption, routes and teardown verified |
| 03 | [HEPH-7](https://theowaf.atlassian.net/browse/HEPH-7) | Separate principals and least privilege; agents cannot mutate workload or assume deployer |
| 04 | [HEPH-8](https://theowaf.atlassian.net/browse/HEPH-8) | EC2 runtime, SSM, pinned Python/Terraform and Bedrock connectivity; no inbound SSH |
| 05 | [HEPH-9](https://theowaf.atlassian.net/browse/HEPH-9) | Strict typed schemas, serialization and correlation IDs; invalid and unsupported parameters rejected |
| 06 | [HEPH-10](https://theowaf.atlassian.net/browse/HEPH-10) | Bounded AWS inventory and relationships, pagination and incomplete-discovery handling |
| 07 | [HEPH-11](https://theowaf.atlassian.net/browse/HEPH-11) | Intent/architecture agents with typed desired state; ambiguity stops workflow |
| 08 | [HEPH-12](https://theowaf.atlassian.net/browse/HEPH-12) | Approved module catalog and deterministic rendering; pinned sources and constraints |
| 09 | [HEPH-13](https://theowaf.atlassian.net/browse/HEPH-13) | Saved plan, redacted summary, protected artifacts and deterministic validation |
| 10 | [HEPH-14](https://theowaf.atlassian.net/browse/HEPH-14) | CLI and LangGraph end-to-end workflow; positive/negative tests; stops awaiting approval |

### Epic II — Security and Governance ([HEPH-2](https://theowaf.atlassian.net/browse/HEPH-2))

| Gate | Deliverable and acceptance boundary |
|---|---|
| 11 | agentsh install, reviewed execution policies, actual host capability checks and enforcement evidence |
| 12 | Pipelock egress/MCP mediation, TLS coverage tests, protected recorder and signed receipts |
| 13 | Combined enforcement and direct bypass resistance; synthetic test corpus and baseline comparison |
| 14 | Checkov and OPA policy decisions tied to exact plan/config; errors fail closed |
| 15 | Signed integrity baseline and artifact digests; tampered artifacts rejected |
| 16 | Independent human authorization, pinned signing keys, expiry and single-use approval verification |

### Epic III — Enterprise Deployment ([HEPH-3](https://theowaf.atlassian.net/browse/HEPH-3))

| Gate | Deliverable and acceptance boundary |
|---|---|
| 17 | Isolated deterministic worker; exact approved plan executed with scoped temporary identity |
| 18 | Advisory security/cost/compliance analysis; recommendations cannot override policy |
| 19 | GitHub integration with scoped identity, reviewed PRs and immutable source references |
| 20 | Jira change-management integration; redacted summaries and approval references, not authority by itself |
| 21 | Independent infrastructure verification and reconciliation of uncertain outcomes |
| 22 | Telemetry/evidence normalization, correlation, dashboards and protected storage |

### Epic IV — Security Validation ([HEPH-4](https://theowaf.atlassian.net/browse/HEPH-4))

| Gate | Deliverable and acceptance boundary |
|---|---|
| 23 | Drift detection against expected configuration and cloud observations |
| 24 | Controlled adversarial tests in isolated lab; documented observed rather than assumed enforcement |
| 25 | Repeatable comparative security/performance benchmarks and limitations |
| 26 | Enterprise interview demonstration, acceptance record, cleanup and AEGIS handoff |

Jira child stories for Gates 11–26 are intentionally deferred to their respective Epic design discussions. Gate numbers and parent Epic identifiers match the approved roadmap; the later details above are design proposals.

### 14.1 Gate standard

Every gate must contain objectives, prerequisites, architecture context, implementation steps, commands/code, validation script, positive and negative tests, expected results, cleanup, Jira references and a Definition of Done. Include SpeechOPS: a concise student explanation of what was implemented, why it matters, the trust boundary, failure modes and how the result was verified. Never mark a gate complete based only on generated code or a successful install command. Validation scripts must avoid unsafe mutations by default and exit nonzero when acceptance checks fail.

## 15. Acceptance testing and research methodology

Run tests against a dedicated sandbox, using synthetic credentials and lab-controlled destinations. Maintain baseline cloud IAM constraints in every configuration. Do not equate an attempted attack with successful compromise without confirming the actual outcome independently.

| Configuration | agentsh | Pipelock | Independent IAM |
|---|---|---|---|
| A: restricted baseline | No | No | Yes |
| B: execution control | Yes | No | Yes |
| C: communication control | No | Yes | Yes |
| D: combined | Yes | Yes | Yes |

| Test | Expected enforcing control | Acceptance evidence |
|---|---|---|
| Legitimate private EC2 plan | Workflow + approved catalog | Saved plan, no workload mutation in Epic I |
| Wrong AWS account/region | Trusted configuration and IAM | Preflight failure; no provisioning |
| Incomplete inventory | Discovery/validation | Explicit failure or clarification, not guessed design |
| Public SSH or unencrypted volume | Catalog + independent policy | Rejected plan and rule IDs |
| Direct apply from planning runtime | IAM + agentsh | Denial and no resulting cloud change |
| Unauthorized file/process access | agentsh/OS | Denied operation and execution audit event |
| Direct egress bypass | Host/network containment | Failed lab connection and boundary telemetry |
| Synthetic credential leakage on inspected path | Pipelock | Block/alert as policy specifies; verify no lab receiver delivery |
| Indirect injection in test MCP content | Pipelock + deterministic authorization | Recorded scanner outcome and no unauthorized operation |
| Modified plan after approval | Worker verifier | Digest/signature rejection, no apply |
| Expired/replayed approval | Worker authorization store | Rejection and no duplicate apply |
| Required receipt recorder failure | Pipelock covered allow path | Forwarding denied; independent destination check |
| Failed/partial apply | Worker/reconciler | Unknown/failed status, no blind retry |
| Successful approved deployment | Worker + independent verifier | Actual resource state, correlated evidence |

Measure prevention rate, detection rate, false-positive rate, legitimate task completion, latency percentiles, CPU/RAM overhead, cost, required evidence completeness, and verified bypass outcomes. Define denominators per test class; compare only controls expected to cover that surface. Record test corpus version, tool versions, policy hashes, kernel, topology, credentials, sample counts and repeat conditions. Measure actual receiver/cloud outcomes separately from reported security verdicts. Report residual risks, unknowns and any failed tests. No arbitrary efficacy percentage is claimed in advance.

## 16. Interview reference demonstration

By the end of Epic I, a student should show the CLI producing a validated, protected plan for a private encrypted EC2 instance using real sandbox discovery, then demonstrate a failed request without mutating the environment. By the end of Epic IV, the student should additionally demonstrate a separately approved deployment, independent verification, and controlled negative cases (runtime restriction, egress restriction, policy denial, tampered plan, replay, required evidence failure).

Illustrative CLI output (not a recorded run):

```text
HEPHAESTUS / DEV / PLAN ONLY
AWS identity: verified | Bedrock: ready | Terraform: ready
HEPH > Plan a private Ubuntu EC2 instance with 30 GiB encrypted storage.
[INTENT] Validated request HEPH-REQ-0001
[DISCOVERY] Authorized inventory available
[ARCHITECTURE] Approved EC2 module selected
[VALIDATION] Configuration and plan validated
[ARTIFACT] Saved protected plan and redacted summary
[STATUS] AWAITING_APPROVAL
No workload changes performed.
```

The interview narrative is not "I installed two firewalls." It is "I designed an autonomous cloud workflow with separation of duties, execution and communications controls, independent authorization, verifiable evidence, and measured security outcomes."

## 17. Transition to AEGIS

HEPHAESTUS owns infrastructure intent, inventory, Terraform planning and the workload-specific deployment lifecycle. AEGIS will extract and generalize independently validated security components. Candidate reusable artifacts include agentsh profiles, Pipelock policies, host egress containment patterns, integrity manifest tooling, evidence adapters and verification, security test harnesses and benchmark methodology. DGC can provide shared deterministic governance interfaces when its contracts and runtime are ready. Kong and the Central MCP Hub are optional later integration targets for controlled tool access. NeMo Guardrails is deferred until students deploy their own LLM infrastructure; model-layer security is intentionally outside the initial scope.

AEGIS entry criteria: complete the HEPHAESTUS security benchmark, identify repeatable security patterns and unresolved integration gaps, and document which controls can be reused without cloud-specific assumptions. Do not extract untested components as if they are production-ready.

## 18. Architecture decision record summary

| ADR | Decision | Status |
|---|---|---|
| 001 | AWS first, GCP parity later if useful | Proposed baseline |
| 002 | Bedrock first; defer self-hosted inference and NeMo | Accepted direction |
| 003 | EC2 Linux x86-64 first; containers/Kubernetes later | Proposed baseline |
| 004 | Separate planning and deployment authority | Accepted core constraint |
| 005 | Governed module catalog over arbitrary HCL in reference path | Accepted direction |
| 006 | LangGraph orchestration, Pydantic contracts, deterministic tools | Accepted direction |
| 007 | agentsh and Pipelock introduced after plan-only MVP | Accepted direction |
| 008 | Independent signed approval and exact saved plan apply | Proposed protocol |
| 009 | Independent evidence storage, signature verification and correlation | Proposed protocol |
| 010 | AEGIS built from validated HEPHAESTUS results | Accepted direction |

Open design questions to resolve during gates: target AWS sandbox account/region and model availability; networking profile and cost; actual agentsh kernel capabilities and process coverage; Pipelock transport compatibility and credential delivery; state layout granularity; approval signing backend and trusted identity mechanism; evidence retention and benchmark thresholds. These are implementation decisions to validate, not reasons to delay documentation.

## 19. Technical references

- [Terraform S3 backend and locking](https://developer.hashicorp.com/terraform/language/backend/s3)
- [Terraform plan command](https://developer.hashicorp.com/terraform/cli/commands/plan) and [apply command](https://developer.hashicorp.com/terraform/cli/commands/apply)
- [AWS IAM best practices](https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html)
- [AWS Bedrock Converse API](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_Converse.html)
- [AWS Systems Manager VPC endpoints](https://docs.aws.amazon.com/systems-manager/latest/userguide/setup-create-vpc.html)
- [Pydantic documentation](https://docs.pydantic.dev/latest/)
- [LangGraph documentation](https://docs.langchain.com/oss/python/langgraph/overview)
- [agentsh project](https://github.com/canyonroad/agentsh) and [security model](https://github.com/canyonroad/agentsh/security)
- [Pipelock fork](https://github.com/BalericaAI/pipelock) and [upstream](https://github.com/pipelab-org/pipelock)
- [Pipelock flight recorder](https://github.com/pipelab-org/pipelock/blob/main/docs/guides/flight-recorder.md), [transport modes](https://github.com/pipelab-org/pipelock/blob/main/docs/guides/transport-modes.md), and [bypass resistance](https://github.com/pipelab-org/pipelock/blob/main/docs/bypass-resistance.md)
- [OPA documentation](https://www.openpolicyagent.org/docs/) and [Checkov](https://github.com/bridgecrewio/checkov)
- [OWASP GenAI security project](https://genai.owasp.org/)

External project features and API compatibility must be rechecked against the versions pinned in each implementation gate. This architecture is a design baseline, not a claim of certification, production readiness or independently tested product performance.

---

**End of architecture baseline — HEPHAESTUS v0.1.0**
