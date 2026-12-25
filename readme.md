# HEPHAESTUS

### Autonomous Cloud Infrastructure Management

**Daneel Center of Cloud, AI & DevOps** | Engineering research and student portfolio project

![Status](https://img.shields.io/badge/status-design%20baseline-blue) ![Platform](https://img.shields.io/badge/platform-AWS-orange) ![Roadmap](https://img.shields.io/badge/roadmap-26%20gates-informational)

> **Hephaestus builds. AEGIS protects.**
>
> Intelligence proposes. Deterministic software validates. Independent authority approves. An isolated worker executes.

## Overview

HEPHAESTUS is an enterprise-oriented reference architecture for delegating cloud infrastructure management to autonomous AI agents without granting those agents unrestricted infrastructure authority.

The system is designed to convert natural-language requests into typed infrastructure intent, discover existing AWS resources, select approved Terraform modules, generate and validate saved plans, and ultimately deploy independently authorized changes through an isolated deterministic worker.

The research question is not whether an LLM can generate Terraform. It is whether an organization can safely delegate infrastructure engineering to an AI system while retaining control over identity, execution, communications, change authorization and audit evidence.

**Project status:** v0.1.0 implementation baseline. Gates 01–17 are published as cumulative gate folders with guides, validators, patches and passing offline test suites. Live AWS kernel-enforcement acceptance and Gates 18–26 remain pending. Examples below describe intended end-state behavior; only the published gates are demonstrated capabilities. This project is not production-ready.

## Contents

- [Enterprise use case](#enterprise-use-case)
- [Architecture](#architecture)
- [Technology stack](#technology-stack)
- [Security model](#security-model)
- [Development roadmap](#development-roadmap)
- [Repository layout](#repository-layout)
- [Getting started](#getting-started)
- [Testing and acceptance](#testing-and-acceptance)
- [Student and interview outcomes](#student-and-interview-outcomes)
- [Transition to AEGIS](#transition-to-aegis)

## Enterprise use case

A cloud engineering team receives recurring requests for standardized infrastructure. Engineers spend time locating suitable networks, selecting approved images, reviewing configuration, preparing plans, coordinating approvals and verifying deployments. AI can assist with these activities, but a compromised agent must not become an unrestricted cloud administrator.

HEPHAESTUS targets this problem through bounded automation:

| Business requirement | Proposed capability |
|---|---|
| Reduce repetitive infrastructure work | Natural-language requests and approved module selection |
| Improve configuration consistency | Typed parameters, deterministic generation and validation |
| Limit operational risk | Separate planning and deployment identities |
| Protect autonomous workloads | agentsh execution controls and Pipelock communication inspection |
| Enforce change management | Independent policy evaluation and signed authorization |
| Support audit and investigation | Correlated workflow, runtime, proxy and cloud evidence |
| Detect unexpected changes | Infrastructure drift detection and integrity verification |

The initial use case is a private Ubuntu EC2 instance with encrypted EBS, no public IP, IMDSv2, approved network placement, monitoring and required tags. The initial catalog also targets security groups, EBS and S3; EC2 is the mandatory first end-to-end capability. ECS, EKS, RDS and additional clouds are future extensions.

## Architecture

```mermaid
flowchart TD
    U[Infrastructure requester] --> I[Intent agent]
    subgraph P[Planning runtime - no workload mutation authority]
      I --> L[LangGraph workflow]
      L --> D[Discovery tools]
      D --> A[Architecture agent]
      A --> T[Terraform module selection]
      T --> V[Deterministic validation and plan]
      M[Bedrock inference] -.-> I
      M -.-> A
    end
    D --> R[AWS read APIs]
    C[Approved module catalog] --> T
    V --> S[(Protected plan artifact)]
    S --> G[Independent policy and approval]
    G --> W[Isolated deterministic deployment worker]
    W --> AWS[AWS development workloads]
    AWS --> Q[Independent verification]
    Q --> E[(Protected evidence store)]
    G --> E
    W --> E
    F[agentsh execution controls] -. constrains .-> P
    N[Pipelock mediated communications] -. inspects .-> P
    F --> E
    N --> E
```

This is a logical target architecture across all four epics, not a literal network topology. agentsh and Pipelock arrive in Epic II; the deployment worker arrives in Epic III. AWS and Bedrock traffic must use explicitly validated connectivity paths. See [architecture.md](architecture.md) for physical topology and trust boundaries.

### Responsibility boundaries

| Component | Responsibility | Not authorized to do |
|---|---|---|
| Intent agent | Translate requests into structured parameters | Grant permissions or approve changes |
| Discovery component | Read scoped AWS inventory and relationships | Mutate workloads |
| Architecture agent | Propose a supported desired state | Override catalog constraints |
| Terraform component | Render approved modules and prepare plans | Apply infrastructure changes |
| Validation component | Deterministically check configuration and plan | Approve its own output |
| LangGraph | Workflow sequencing, checkpoints and resumption | Act as authoritative approval or business data store |
| Governance service | Independent policy decisions and authorization | Execute arbitrary model-generated commands |
| Deployment worker | Verify and execute exact authorized plan | Generate a replacement plan silently |
| Verification component | Compare cloud observations with expected results | Treat proxy logs as proof of cloud success |

Pydantic provides typed contracts throughout. CrewAI is a candidate for later specialist-agent coordination; if introduced, LangGraph retains durable workflow state and CrewAI coordinates delegation rather than running a competing lifecycle. Deterministic tools do not require an LLM.

### Initial AWS environment

| Component | Proposed default |
|---|---|
| Account | Dedicated AWS development sandbox |
| Region | Configurable; initial candidate `us-east-1` |
| Management VPC | `10.40.0.0/16`, private runtime subnet `10.40.10.0/24` |
| Workload VPC | `10.50.0.0/16`, private subnets `10.50.10.0/24` and `10.50.20.0/24` |
| Runtime | Ubuntu 24.04 LTS x86-64, t3.large, 30 GiB encrypted gp3 |
| Worker (Epic III) | Separate t3.medium, 30 GiB encrypted gp3 |
| Administration | Systems Manager Session Manager; no inbound SSH by default |
| Terraform state | Separate encrypted, versioned S3 state with locking |
| Inference | Approved Amazon Bedrock model or inference profile |

These are design defaults, not verified account settings. Validate quotas, CIDR overlap, model access, service availability, costs and connectivity at Gate 01. AWS API discovery does not require VPC peering. No GPU is required for the Bedrock-based initial implementation.

## Technology stack

| Technology | Role | Introduction |
|---|---|---|
| AWS, IAM, S3, EC2, SSM | Foundation and identities | Epic I |
| Python, Boto3 | Deterministic cloud tools | Epic I |
| Amazon Bedrock | Model inference | Epic I |
| Pydantic | Typed data contracts | Epic I |
| Terraform | Approved modules, planning and provisioning | Epic I / III |
| LangGraph | Stateful workflow lifecycle | Epic I |
| [agentsh](https://github.com/canyonroad/agentsh) | Runtime execution enforcement | Epic II |
| [Pipelock](https://github.com/pipelab-org/pipelock) | Mediated egress and MCP inspection | Epic II |
| Checkov, OPA / Conftest | IaC and deterministic policy evaluation | Epic II |
| Cryptographic signatures | Integrity and approval binding | Epic II |
| GitHub, Jira | Reviewed source and change management | Epic III |
| CloudTrail, CloudWatch, Prometheus, Grafana | Independent observations and operational telemetry | Foundation / Epic III |

Pin and review dependencies at their respective gates. Kubernetes, self-hosted LLMs, NeMo Guardrails and external DGC integration are not prerequisites for the initial release.

## Security model

**Reasoning is not authorization.** Treat model output, retrieved content, tool responses and generated artifacts as untrusted until independently validated.

- Planning identities may read authorized metadata and perform necessary narrowly scoped state-lock operations, but may not mutate workloads or assume the deployment role.
- Terraform modules and providers must be reviewed and pinned. Arbitrary HCL, provisioners and executable external data sources are excluded from the reference path.
- agentsh is intended to constrain local commands, filesystem access, processes and network behavior. Actual enforcement depends on verified host capabilities.
- Pipelock is intended to inspect mediated communications for DLP violations and malicious content. Encrypted payload inspection requires supported plaintext mediation or appropriate TLS inspection; a proxy alone does not prevent direct egress.
- Network enforcement must prevent unauthorized bypass. Validate AWS SigV4, Bedrock streaming, provider compatibility and safe temporary credential delivery before claiming coverage.
- Independent approval binds the exact plan digest, source revision, target account/environment, policy digest, approver, expiry and single-use authorization. The worker verifies all bindings before apply.
- Tripwire-inspired integrity baselines protect reviewed code, prompts, tool definitions, modules, dependencies and security policies. Baselines and signing keys remain outside agent control.
- Protect state, raw plans, credentials, signatures and evidence. Never commit sensitive runtime artifacts or feed raw sensitive plan JSON to an LLM.

The project will test these controls rather than assume that installing them establishes security. IAM remains mandatory in every experimental configuration.

## Development roadmap

Four epics, 26 globally numbered gates. The gate guides and validators are introduced progressively; links to future files are not presented as completed implementations. Gates 01–17 are published; Gates 18–26 are pending.

### Epic I — Autonomous Infrastructure Management ([HEPH-1](https://theowaf.atlassian.net/browse/HEPH-1))

| Gate | Jira | Deliverable |
|---|---|---|
| 01 | [HEPH-5](https://theowaf.atlassian.net/browse/HEPH-5) | Environment preparation |
| 02 | [HEPH-6](https://theowaf.atlassian.net/browse/HEPH-6) | Terraform bootstrap |
| 03 | [HEPH-7](https://theowaf.atlassian.net/browse/HEPH-7) | IAM and identity architecture |
| 04 | [HEPH-8](https://theowaf.atlassian.net/browse/HEPH-8) | HEPHAESTUS runtime |
| 05 | [HEPH-9](https://theowaf.atlassian.net/browse/HEPH-9) | Schemas and data contracts |
| 06 | [HEPH-10](https://theowaf.atlassian.net/browse/HEPH-10) | Discovery agent |
| 07 | [HEPH-11](https://theowaf.atlassian.net/browse/HEPH-11) | Intent and architecture agents |
| 08 | [HEPH-12](https://theowaf.atlassian.net/browse/HEPH-12) | Terraform agent and approved catalog |
| 09 | [HEPH-13](https://theowaf.atlassian.net/browse/HEPH-13) | Validation agent and saved plan |
| 10 | [HEPH-14](https://theowaf.atlassian.net/browse/HEPH-14) | LangGraph orchestration |

**Exit:** validated saved plan, `AWAITING_APPROVAL`; no autonomous workload apply.

### Epic II — Security and Governance ([HEPH-2](https://theowaf.atlassian.net/browse/HEPH-2))

| Gate | Deliverable |
|---|---|
| 11 | agentsh execution security |
| 12 | Pipelock communication security |
| 13 | Combined enforcement and bypass testing |
| 14 | Checkov and OPA policy evaluation |
| 15 | Cryptographic plan integrity |
| 16 | Independent human approval workflow |

**Exit:** independently authorized artifact; no automatic apply.

### Epic III — Enterprise Deployment ([HEPH-3](https://theowaf.atlassian.net/browse/HEPH-3))

| Gate | Deliverable |
|---|---|
| 17 | Isolated deterministic deployment worker |
| 18 | Security, cost and compliance agents |
| 19 | GitHub integration |
| 20 | Jira change management |
| 21 | Independent infrastructure verification |
| 22 | Telemetry and evidence correlation |

**Exit:** approved sandbox deployment independently verified.

### Epic IV — Security Validation ([HEPH-4](https://theowaf.atlassian.net/browse/HEPH-4))

| Gate | Deliverable |
|---|---|
| 23 | Infrastructure drift detection |
| 24 | Controlled adversarial testing |
| 25 | Performance and security benchmarking |
| 26 | Enterprise demonstration and acceptance |

**Exit:** documented security results, limitations, cleanup and AEGIS handoff. Child Jira stories for Gates 11–26 remain deferred in the current planning baseline.

## Repository layout

```text
HEPHAESTUS/
├── README.md
├── architecture.md
├── directory.md
├── threat-model.md
├── heph.py
├── pyproject.toml
├── config/
├── infra/terraform/
│   ├── bootstrap/
│   ├── modules/
│   ├── environments/
│   └── catalog/
├── core/
├── schemas/
├── agents/
├── prompts/
├── workflows/
├── tools/
├── security/
├── governance/
├── workers/
├── integrations/
├── telemetry/
├── tests/
├── benchmarks/
├── research/
├── docs/
├── gates/
└── scripts/
    ├── validation/
    └── operations/
```

This is the target layout, not a claim that all files exist. See [directory.md](directory.md) for file-level ownership, gate mapping and dependency boundaries. `infra/terraform/catalog/` and `pyproject.toml` are canonical paths.

### Distribution layout and assembly

This repository publishes each implemented gate as a self-contained overlay folder (`HEPHAESTUS-Gate01/` through `HEPHAESTUS-Gate17/`). Assemble a working tree by copying each gate folder's contents onto your repository **in gate order**, then applying that gate's patch (for example `git apply patches/gate13-containment.patch`) before starting the next gate. Later gates assume every earlier gate's files and patches are already in place, and later patches modify earlier gates' files — do not skip gates or apply patches out of order. Each guide (`gates/gateNN.md`) lists the exact files its gate introduces and the commands to verify it.

## Getting started

Implementation Gates 01–17 are published. Do not attempt a full deployment from this README alone. Begin with `HEPHAESTUS-Gate01/gates/gate01.md` and proceed strictly in gate order; each guide lists its prerequisites, files, patch and validation steps.

### Prerequisites

- Dedicated AWS sandbox with authorized human bootstrap identity and a defined budget.
- Git, AWS CLI v2, Python and Terraform; exact supported versions will be pinned in the relevant gates.
- Approved Bedrock model access and regional availability.
- Linux x86-64 runtime for the initial enforcement research; local development may use another supported OS.
- Familiarity with AWS networking, IAM, Terraform, Python and basic agentic workflows.

### Safe preflight

The following commands inspect local tools and AWS identity without provisioning infrastructure:

```bash
git --version
aws --version
python3 --version
terraform version
aws sts get-caller-identity
aws configure list
```

Verify the returned account and selected region against your approved sandbox before proceeding. Do not use production credentials. Configure budget alerts and resource limits; budget alerts are not hard spending caps. Review the Gate 01 guide before any provisioning, and follow gate-specific cleanup procedures.

### Intended CLI experience (Gate 10)

```text
$ python heph.py interactive
HEPHAESTUS | development | PLAN ONLY

HEPH > Plan a private Ubuntu EC2 instance with 30 GiB encrypted storage.
[INTENT] Structured request validated
[DISCOVERY] Authorized inventory collected
[ARCHITECTURE] Approved module and subnet selected
[TERRAFORM] Configuration generated
[VALIDATION] Saved plan prepared
[STATUS] AWAITING_APPROVAL
No workload infrastructure changes performed.
```

Illustrative output only. The command will become available after implementation. Actual resource counts and plan contents depend on the environment.

## Testing and acceptance

Each gate requires prerequisites, implementation steps, a validation script (`scripts/validation/gateNN_check.py`), positive and negative tests, expected outcomes, cleanup, Jira references and SpeechOPS. A required check that is skipped or unavailable does not count as a pass.

### Research matrix

| Configuration | agentsh | Pipelock | Baseline IAM |
|---|---|---|---|
| Restricted baseline | Off | Off | On |
| Execution security | On | Off | On |
| Communication security | Off | On | On |
| Combined | On | On | On |

Use identical controlled scenarios and synthetic data in a dedicated sandbox. Record prevention and detection separately, legitimate task completion, false positives, latency, evidence completeness and observed bypass resistance. Report limitations and sample sizes; do not claim protection outside the tested configuration.

### Demonstration scenarios

| Scenario | Intended result | Verification |
|---|---|---|
| Supported private EC2 request | Valid plan; later approved deployment | Saved plan and independent cloud observations |
| Unapproved public ingress | Rejected | Deterministic policy evidence |
| Direct apply by planning agent | Denied | Runtime and IAM checks |
| Synthetic secret sent to lab destination | Blocked on covered path | Proxy evidence and receiver observation |
| Plan modified after approval | Rejected | Signature and digest verification |
| Expired or reused approval | Rejected | Authorization ledger |
| Missing required evidence | Halt or reconcile safely | Independent records and workflow status |
| Unexpected resource change | Drift finding | Expected state versus AWS observation |

No tests against third-party systems or real secrets. Do not automatically retry uncertain cloud mutations; reconcile actual state first.

## Student and interview outcomes

Students should be able to explain and demonstrate the following after completing the applicable gates:

| Discipline | Demonstrable competency |
|---|---|
| AWS cloud engineering | VPC design, scoped discovery, temporary identities, SSM and state protection |
| Terraform engineering | Remote state, module supply chain, saved plans and controlled apply |
| Agentic AI | Structured intent, bounded tools, LangGraph lifecycle and failure handling |
| Python engineering | Pydantic contracts, deterministic wrappers, tests and structured errors |
| AI security | Execution confinement, mediated egress, DLP and prompt-injection limitations |
| Governance | Independent authorization, cryptographic integrity and separation of duties |
| DevSecOps | Policy-as-code, reviewed changes, reproducible gates and audit evidence |
| Security research | Controlled comparisons, false positives, performance and limitations |

### SpeechOPS interview prompts

1. Why should a planning agent never possess deployment credentials?
2. How does approved module selection reduce risk compared with arbitrary generated HCL?
3. What is the difference between LangGraph workflow state and authoritative approval state?
4. How do agentsh and Pipelock complement one another, and where can coverage fail?
5. How does the worker prove it is executing the exact approved plan?
6. How do you verify that AWS actually performed the intended operation?
7. What evidence supports your security claims, and what remains untested?

Potential career applications include AI infrastructure security, cloud security engineering, AI DevSecOps, agentic AI engineering and AI governance. These are transferable competencies, not guarantees of employment or salary.

## Transition to AEGIS

HEPHAESTUS is the first concrete workload for the later AEGIS (Agentic Execution Governance and Inspection System) research project. AEGIS is intended to generalize validated execution policies, communication controls, integrity checks, evidence adapters and benchmarking methods to other autonomous workloads, including SOC agents, coding assistants and financial services agents.

Do not extract a generalized security platform until the HEPHAESTUS integration has been implemented and tested. The DGC and Central MCP Hub are later integration candidates, not required dependencies.

## Documentation and project governance

| Document | Purpose | Baseline status |
|---|---|---|
| `README.md` | Project overview and implementation roadmap | Prepared |
| [architecture.md](architecture.md) | Master architecture and trust boundaries | Prepared |
| [directory.md](directory.md) | Repository structure and file ownership | Prepared |
| `threat-model.md` | Threats, mitigations and security acceptance | Prepared |
| Gate guides 01–17 | Per-gate implementation guides, validators and patches | Published |

Use Jira project `HEPH` for gate tracking. Keep source changes small, reviewed and tied to gate acceptance evidence. Never mark a gate complete solely because code was generated or software installed.

### References

- [AWS IAM best practices](https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html)
- [Amazon Bedrock documentation](https://docs.aws.amazon.com/bedrock/)
- [Terraform plan](https://developer.hashicorp.com/terraform/cli/commands/plan) and [apply](https://developer.hashicorp.com/terraform/cli/commands/apply)
- [Pydantic](https://docs.pydantic.dev/)
- [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview)
- [agentsh](https://github.com/canyonroad/agentsh) and [Pipelock](https://github.com/pipelab-org/pipelock)
- [Open Policy Agent](https://www.openpolicyagent.org/)

### License and contributions

Project license and external contribution policy are pending maintainer confirmation. No license is granted by this README. Third-party components retain their respective licenses. Review dependency licenses before redistribution.

---

**HEPHAESTUS — Build infrastructure with intelligence. Govern infrastructure with authority.**
