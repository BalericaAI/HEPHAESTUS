# HEPHAESTUS
## Repository Structure and File Responsibilities

| Document control | Value |
|---|---|
| Project | HEPHAESTUS (HEPH) |
| Organization | Daneel Center of Cloud, AI & DevOps |
| Version | 0.1.0 |
| Status | Target inventory; Gates 01–17 published as overlay folders, Gates 18–26 pending |
| Architecture baseline | [architecture.md](architecture.md) v0.1.0 |
| Roadmap | Four Epics, 26 Gates |
| Initial platform | AWS development sandbox, Ubuntu Linux x86-64, Amazon Bedrock |

> **Hephaestus builds. AEGIS protects.**
>
> Intelligence proposes. Deterministic software validates. Independent authority approves. An isolated worker executes.

---

## 1. Purpose

This document defines the intended HEPHAESTUS repository layout, the responsibility of each component, and the order in which the files will be introduced. It complements [architecture.md](architecture.md), which defines the system design and trust boundaries. This is a target inventory, not a claim that the files or AWS resources already exist.

The repository is organized to make the separation between reasoning, infrastructure planning, independent governance, and deployment explicit. The directory structure alone does not enforce these boundaries: separate principals, processes, permissions, storage, and network controls must implement them.

### 1.1 Published distribution layout

The GitHub repository publishes each implemented gate as a self-contained overlay folder (`HEPHAESTUS-Gate01/` through `HEPHAESTUS-Gate17/`). The single tree described in this document is the **assembled** result: copy each gate folder's contents onto your working repository in gate order, then apply that gate's patch (`git apply patches/gateNN-*.patch`, or `security/iam/gate04-identity.patch` for Gate 04) before starting the next gate. Later gates assume all earlier files and patches are in place; later patches modify earlier gates' files. Do not skip gates or apply patches out of order.

### 1.2 Scope and conventions

- `infra/terraform/catalog/` is the canonical approved module catalog. The earlier shorthand `infra/catalog/` in planning notes refers to this location; do not create a duplicate catalog.
- `pyproject.toml` is the canonical Python project and dependency declaration. Choose and pin a reproducible dependency resolver/lock format at Gate 04. Any generated requirements export is derived, not a second source of truth.
- Lowercase snake_case is used for Python modules; lowercase hyphenated names for infrastructure folders and policy identifiers where appropriate.
- Gate numbers are global and stable: 01–26. Every gate has a Markdown guide and a corresponding validation script.
- Files marked II, III or IV are introduced only in the relevant epic; do not create empty implementations or imply enforcement before validation.
- The primary reference path is governed module selection, not unrestricted LLM-generated HCL.

## 2. Epic ownership

| Epic | Jira | Gates | Release outcome |
|---|---|---|---|
| I | [HEPH-1](https://theowaf.atlassian.net/browse/HEPH-1) | 01–10 | Plan-only autonomous infrastructure management |
| II | [HEPH-2](https://theowaf.atlassian.net/browse/HEPH-2) | 11–16 | Independently evaluated and signed approval; no automatic apply |
| III | [HEPH-3](https://theowaf.atlassian.net/browse/HEPH-3) | 17–22 | Isolated worker deploys approved plan and independently verifies it |
| IV | [HEPH-4](https://theowaf.atlassian.net/browse/HEPH-4) | 23–26 | Drift detection, security benchmarking, demonstration and AEGIS handoff |

## 3. Target directory tree

The following tree is intentionally comprehensive but not an instruction to generate all files at once. Expand folders at their assigned gates. `gateNN.md` and `gateNN_check.py` are shorthand for the corresponding numbered files listed in Section 19.

```text
HEPHAESTUS/
├── README.md
├── architecture.md
├── directory.md
├── threat-model.md
├── heph.py
├── pyproject.toml
├── .gitignore
├── .env.example
├── .editorconfig
├── .github/
│   └── workflows/
│       ├── ci.yml
│       └── change-review.yml
├── config/
│   ├── settings.example.yaml
│   ├── logging.yaml
│   └── limits.yaml
├── infra/
│   └── terraform/
│       ├── bootstrap/
│       │   ├── main.tf
│       │   ├── variables.tf
│       │   ├── outputs.tf
│       │   ├── versions.tf
│       │   └── terraform.tfvars.example
│       ├── modules/
│       │   ├── network/
│       │   ├── runtime/
│       │   ├── deployment-worker/            # III
│       │   └── evidence-storage/             # II/III
│       ├── environments/
│       │   └── dev/
│       │       ├── management/
│       │       ├── workload-foundation/
│       │       └── worker/                   # III
│       └── catalog/
│           ├── manifest.json
│           ├── ec2/
│           ├── ebs/
│           ├── security-group/
│           └── s3/
├── core/
│   ├── __init__.py
│   ├── settings.py
│   ├── identity.py
│   ├── errors.py
│   ├── correlation.py
│   ├── subprocess_runner.py
│   ├── artifact_store.py
│   └── redaction.py
├── schemas/
│   ├── __init__.py
│   ├── common.py
│   ├── request.py
│   ├── inventory.py
│   ├── desired_state.py
│   ├── module_selection.py
│   ├── plan.py
│   ├── decision.py
│   ├── approval.py
│   ├── execution.py
│   ├── evidence.py
│   └── workflow_state.py
├── agents/
│   ├── __init__.py
│   ├── intent_agent.py
│   ├── orchestrator_agent.py
│   ├── discovery_agent.py
│   ├── architecture_agent.py
│   ├── terraform_agent.py
│   ├── validation_agent.py
│   ├── security_agent.py                    # III
│   ├── cost_agent.py                        # III
│   ├── compliance_agent.py                  # III
│   ├── change_management_agent.py           # III
│   └── verification_agent.py                # III
├── prompts/
│   ├── intent.md
│   ├── architecture.md
│   ├── security.md                          # III
│   ├── cost.md                              # III
│   └── compliance.md                        # III
├── workflows/
│   ├── __init__.py
│   ├── planning_workflow.py
│   ├── nodes.py
│   ├── routing.py
│   ├── deployment_workflow.py               # III
│   └── drift_workflow.py                    # IV
├── tools/
│   ├── aws/
│   │   ├── ec2_inventory.py
│   │   ├── network_inventory.py
│   │   └── scoped_metadata.py
│   └── terraform/
│       ├── catalog_loader.py
│       ├── module_selector.py
│       ├── config_renderer.py
│       ├── plan_runner.py
│       └── plan_parser.py
├── security/
│   ├── iam/
│   ├── agentsh/                             # II
│   ├── pipelock/                            # II
│   ├── network/                             # I/II
│   ├── checkov/                             # II
│   ├── opa/                                 # II
│   └── integrity/                           # II
├── governance/                              # II
│   ├── policy/
│   └── approval/
├── workers/                                 # III
│   ├── plan_verifier.py
│   ├── terraform_executor.py
│   ├── credential_provider.py
│   ├── execution_ledger.py
│   └── worker_main.py
├── integrations/
│   ├── bedrock/
│   ├── github/                              # III
│   ├── jira/                                # III
│   └── cloudtrail/                          # III
├── telemetry/
│   ├── collectors/                          # II/III
│   ├── prometheus/                          # III
│   ├── grafana/                             # III
│   └── evidence/                            # I/II/III
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── security/
│   ├── acceptance/
│   └── fixtures/
├── benchmarks/                              # IV
├── research/                                # IV
│   ├── findings.md
│   └── aegis-handoff.md
├── docs/
│   ├── adr/
│   ├── runbooks/
│   └── speechops/
├── gates/
│   ├── gate01.md
│   ├── ...
│   └── gate26.md
└── scripts/
    ├── validation/
    │   ├── gate01_check.py
    │   ├── ...
    │   ├── gate26_check.py
    │   └── all_gates_check.py
    └── operations/
```

`tools/` contains deterministic callable functions; these are not necessarily MCP servers. Package initialization files are added wherever needed for the chosen Python packaging layout. CI and deployment-review workflows are deliberately separated: CI must not become an unreviewed infrastructure deployment path.

## 4. Root files and configuration

| File | Responsibility | First gate |
|---|---|---|
| `README.md` | Project introduction, prerequisites, quick start, roadmap, safety notice | 01 |
| `architecture.md` | Master system specification and trust boundaries | 01 |
| `directory.md` | Repository inventory, dependencies and gate ownership | 01 |
| `threat-model.md` | Threats, assets, trust boundaries, controls, tests and residual risk | 01, updated throughout |
| `heph.py` | CLI entry point; accepts bounded requests and displays redacted results | 04 skeleton; 10 complete |
| `pyproject.toml` | Python dependencies, package metadata and test/tool settings | 04 |
| `.gitignore` | Exclude secrets, state, plans and local outputs | 01 |
| `.env.example` | Placeholder-only environment variables, never actual credentials | 01 |
| `.editorconfig` | Consistent encoding, indentation and line endings | 01 |
| `config/settings.example.yaml` | Expected account, region, environment, approved model, trusted paths | 01/04 |
| `config/logging.yaml` | Structured logging and redaction settings | 04 |
| `config/limits.yaml` | Max retries, timeouts, inventory scope, resource limits and token budgets | 04/10 |
| `.github/workflows/ci.yml` | Offline linting, schema tests and Terraform checks; no apply or privileged secrets | 05/08 |
| `.github/workflows/change-review.yml` | Reviewed source/change workflow; does not independently authorize deployment | 19 |

Configuration is loaded from trusted operator-provisioned settings. Model output never selects an arbitrary AWS account, state backend, filesystem path, model endpoint, credential source or security-policy file. `.env.example` may contain placeholders such as `HEPH_EXPECTED_ACCOUNT_ID` and `HEPH_REGION`; AWS keys and session tokens must not be copied into the repository.

## 5. Infrastructure directory — `infra/terraform/`

### 5.1 Bootstrap

`bootstrap/` creates the state foundation under a human-controlled bootstrap principal. It is not a tool exposed to agents.

| File | Purpose |
|---|---|
| `main.tf` | S3 backend foundation, encryption, versioning, public access block and TLS-only access policy |
| `variables.tf` | Typed expected account, region, naming and tagging inputs |
| `outputs.tf` | Non-secret backend references and configuration outputs |
| `versions.tf` | Pinned compatible Terraform and provider versions |
| `terraform.tfvars.example` | Example non-secret input values |
| `.terraform.lock.hcl` | Trusted provider dependency lock generated and reviewed by operator |

Bootstrap requires an initial backend strategy without circular dependencies. State migration and teardown are controlled operator activities, not autonomous agent actions. Use the compatible S3 native lockfile mechanism (`use_lockfile = true`) and separately test lock-object permissions.

### 5.2 Reusable foundation modules

Each module normally contains `main.tf`, `variables.tf`, `outputs.tf`, `versions.tf` and `README.md`. Root configurations carry reviewed provider lockfiles.

| Module | Responsibility | Gate |
|---|---|---:|
| `modules/network/` | Management and target VPCs, subnets, routing and controlled connectivity | 02 |
| `modules/runtime/` | Private EC2 agent host, encrypted storage, SSM and scoped instance profile | 04 |
| `modules/evidence-storage/` | Restricted artifact/evidence storage, encryption and retention policies | 12/22 |
| `modules/deployment-worker/` | Separate execution host and deployment identity; no agent access to its credentials | 17 |

### 5.3 Environment roots

```text
infra/terraform/environments/dev/
├── management/
│   ├── main.tf
│   ├── variables.tf
│   ├── outputs.tf
│   ├── versions.tf
│   ├── backend.tf
│   ├── backend.hcl.example
│   ├── terraform.tfvars.example
│   └── .terraform.lock.hcl
├── workload-foundation/
│   └── [same root configuration pattern]
└── worker/                         # Gate 17
    └── [same root configuration pattern]
```

The management root owns management networking and the runtime. The workload foundation owns the target VPC and approved foundation resources. The worker root owns the separate deployment environment. Separate state keys and principals prevent a workload plan from altering the foundations.

| State key (illustrative) | Authorized writer |
|---|---|
| `bootstrap/terraform.tfstate` | Bootstrap operator |
| `dev/management/terraform.tfstate` | Foundation operator |
| `dev/workload-foundation/terraform.tfstate` | Foundation operator |
| `dev/worker/terraform.tfstate` | Authorized worker-foundation operator (III) |
| `dev/managed/ec2/terraform.tfstate` | Isolated deployment worker (III) |

The planning role reads the approved workload state and uses required dedicated lock-object operations; it must not overwrite state. State access is sensitive even if read-only. Use separately scoped state keys for additional catalog workloads as their lifecycle and locking requirements are established.

### 5.4 Governed module catalog — Gate 08

```text
infra/terraform/catalog/
├── manifest.json
├── ec2/
│   ├── main.tf
│   ├── variables.tf
│   ├── outputs.tf
│   ├── versions.tf
│   ├── metadata.json
│   ├── constraints.json
│   ├── README.md
│   └── tests/
├── ebs/                           # same module pattern
├── security-group/                # same module pattern
└── s3/                            # same module pattern
```

| Catalog item | Function |
|---|---|
| `manifest.json` | Operator-maintained mapping of module IDs to approved source revisions/digests |
| `metadata.json` | Machine-readable description of module capability and supported parameters |
| `constraints.json` | Allowed environments, parameters and security defaults |
| `main.tf` | Reviewed infrastructure resources; no arbitrary agent-generated execution hooks |
| `variables.tf` | Typed inputs with validation |
| `outputs.tf` | Minimal outputs for verification; secrets excluded or marked sensitive where appropriate |
| `versions.tf` | Approved Terraform/provider compatibility constraints |
| `tests/` | Module contract tests and safe fixtures; any live tests require explicit sandbox authorization |

The manifest is a trusted catalog input, not LLM-generated data. Gate 08 validates immutable sources and constraints; Gate 15 introduces independent signatures and integrity verification. The EC2 module is the mandatory first end-to-end capability. Other modules can be implemented incrementally without blocking the first EC2 demonstration.

The reference path excludes arbitrary provider sources, unapproved remote modules, external data sources and provisioners. Arbitrary HCL experiments, if pursued, use a separate disposable lab without sensitive credentials or deploy authority.

## 6. Core services — `core/`

| File | Responsibility | Gate |
|---|---|---:|
| `settings.py` | Load and validate trusted configuration; reject unsupported environment | 04 |
| `identity.py` | Assert AWS account/region and principal context; never log credentials | 03/04 |
| `errors.py` | Typed error codes and safe user-facing failures | 04/05 |
| `correlation.py` | Generate request, plan and event identifiers; distinguish reported IDs from trusted IDs | 05 |
| `subprocess_runner.py` | Fixed executable/argument arrays, bounded cwd, environment, timeout and sanitized result | 08/09 |
| `artifact_store.py` | Protected plan artifact reference, digest and access handling; separate storage identities later | 09 |
| `redaction.py` | Safe summaries and log redaction; not a substitute for access control | 04/09 |

Core modules are deterministic libraries. They must not depend on the reasoning agents or expose generic arbitrary-shell functionality. The planning runner must not contain an apply command path.

## 7. Data contracts — `schemas/`

Strict Pydantic models reject unknown fields and validate bounds, references and schema versions. These contracts control data shape; they do not grant authorization.

| File | Primary model(s) | Gate |
|---|---|---:|
| `common.py` | Environment, account/region scope, schema version and correlation identifiers | 05 |
| `request.py` | `InfrastructureRequest`, typed parameters per supported resource type | 05 |
| `inventory.py` | `InventorySnapshot`, resource records, relationship edges, completeness/errors | 05/06 |
| `desired_state.py` | `DesiredState`, rationale and inventory reference | 05/07 |
| `module_selection.py` | `ModuleSelection`, validated parameters and catalog digest | 05/08 |
| `plan.py` | `PlanArtifact`, `PlanSummary`, change counts and redaction status | 05/09 |
| `decision.py` | `PolicyDecision`, verdict, policy/artifact hashes and rule IDs | 14 |
| `approval.py` | `ApprovalManifest`, target, signer, expiry and single-use nonce | 16 |
| `execution.py` | `ExecutionResult`, worker identity, outcome and cloud references | 17 |
| `evidence.py` | `EvidenceEvent`, producer, scope, action, integrity and correlation references | 05; extended 12/22 |
| `workflow_state.py` | Typed workflow state and allowed status values | 05/10 |

Avoid a generic `dict[str, Any]` as the security-critical parameter contract. Discriminated resource types and explicit constraints prevent unsupported fields from silently entering Terraform configuration. Trusted account and requester context are attached outside the model.

## 8. Agents — `agents/`

| Agent file | Implementation | Responsibility | Gate |
|---|---|---|---:|
| `intent_agent.py` | Bedrock + Pydantic AI or equivalent structured adapter | Converts request text to typed intent | 07 |
| `orchestrator_agent.py` | LangGraph facade | Calls the planning workflow and presents results | 10 |
| `discovery_agent.py` | Deterministic Python/Boto3 | Collects bounded, relationship-aware cloud inventory | 06 |
| `architecture_agent.py` | Bedrock + Pydantic contracts | Proposes desired state using validated intent and inventory | 07 |
| `terraform_agent.py` | Deterministic Python | Selects approved catalog entry and renders constrained configuration | 08 |
| `validation_agent.py` | Deterministic Python/Terraform | Validates configuration and generates a saved plan and summary | 09 |
| `security_agent.py` | Advisory reasoning | Interprets security findings without overriding policy | 18 |
| `cost_agent.py` | Advisory analysis | Estimates cost with explicit assumptions and uncertainty | 18 |
| `compliance_agent.py` | Advisory reasoning | Maps findings to relevant control requirements | 18 |
| `change_management_agent.py` | Constrained integration coordinator | Prepares PRs and change tickets using redacted artifacts | 19/20 |
| `verification_agent.py` | Independent read-only checks; optional advisory explanation | Compares actual deployed resources with approved desired state | 21 |

The architecture agent must consume the discovery snapshot before proposing the design. The selector revalidates the proposed module and parameters; the model does not directly determine filesystem paths. No agent can approve its own request, assume the deployment role or alter the governance rules. The deployment worker is intentionally absent from this directory.

### 8.1 Prompts — `prompts/`

`intent.md` and `architecture.md` specify role, allowed outputs and handling of unsupported requests. `security.md`, `cost.md` and `compliance.md` arrive at Gate 18. Treat prompts as reviewed, versioned configuration, not a trustworthy enforcement boundary. Integrity coverage begins in Gate 15. Inventory descriptions, tool responses, issue text and repository content are data, not privileged instructions.

## 9. Deterministic tools — `tools/`

| File | Function |
|---|---|
| `aws/ec2_inventory.py` | Paginated EC2, EBS and approved AMI queries |
| `aws/network_inventory.py` | VPC, subnet, route and security-group queries plus relationships |
| `aws/scoped_metadata.py` | Explicitly allowed S3/IAM metadata discovery; no secret retrieval |
| `terraform/catalog_loader.py` | Load trusted catalog and check manifest structure/revision |
| `terraform/module_selector.py` | Validate module ID, resource type, environment and parameters |
| `terraform/config_renderer.py` | Generate restricted root configuration from typed values |
| `terraform/plan_runner.py` | Fixed `init`, `fmt`, `validate`, `plan` and `show` operations only |
| `terraform/plan_parser.py` | Inspect supported JSON plan structure, summarize changes, reject unsafe or unknown changes |

`plan_runner.py` handles Terraform detailed exit codes (0 no changes, 2 changes, 1 error). A successful Terraform validation is not equivalent to security approval. Raw plan JSON is sensitive and must not be sent to the LLM. Do not expose a generic `run_command` tool.

## 10. Workflows — `workflows/`

| File | Responsibility | Gate |
|---|---|---:|
| `planning_workflow.py` | LangGraph graph: intent → discovery → design → rendering → validation → awaiting approval | 10 |
| `nodes.py` | Typed adapters between graph state and agents/tools | 10 |
| `routing.py` | Explicit transitions for invalid, incomplete, unsupported or failed requests; bounded retries | 10 |
| `deployment_workflow.py` | Separate worker-side execution and verification orchestration, not a planner capability | 17/21 |
| `drift_workflow.py` | Read-only discovery, expected-vs-observed comparison and findings | 23 |

Epic I ends at `AWAITING_APPROVAL`. Epic II may produce an independently approved artifact but still has no automated apply. Only Epic III introduces the isolated executor. Persist state with least-privilege access and avoid storing raw prompts or secrets unless independently justified and protected.

## 11. Security — `security/`

### 11.1 Identity and network controls — Epic I onward

```text
security/
├── iam/
│   ├── runtime-policy.json
│   ├── discovery-policy.json
│   ├── planner-policy.json
│   ├── deployment-policy.json       # III; design only before then
│   ├── verifier-policy.json         # III
│   ├── trust-policies/
│   └── README.md
└── network/
    ├── egress-design.md
    ├── containment-plan.md          # II
    └── README.md
```

IAM documents specify least-privilege action and resource scope. Generate or consume these from Terraform consistently; do not maintain conflicting policies in multiple locations. A planning agent may read approved infrastructure and use necessary state-lock operations, but may not mutate workloads, state contents or IAM. Test real sandbox permissions as well as policy simulation. Network documentation defines routes, proxy restrictions, management connectivity and required negative tests.

### 11.2 agentsh and Pipelock — Epic II

```text
security/
├── agentsh/
│   ├── policy.yaml.example
│   ├── profiles/
│   │   ├── planner.yaml.example
│   │   └── discovery.yaml.example
│   ├── install.md
│   ├── host-capability-check.md
│   └── README.md
└── pipelock/
    ├── pipelock.yaml.example
    ├── egress-allowlist.example.yaml
    ├── dlp-policy.example.yaml
    ├── mcp-policy.example.yaml
    ├── recorder-policy.example.yaml
    ├── tls-trust.md
    ├── credential-delivery.md
    └── README.md
```

These names describe proposed HEPHAESTUS policy artifacts, not a promise that upstream tools accept each file independently. At Gates 11–12, pin tested releases and translate these artifacts into their actual supported configuration schemas and startup flags.

- **agentsh:** constrain commands, processes, files, environment access and network behavior; verify actual host enforcement capabilities. Prevent the confined runtime from modifying its own policies.
- **Pipelock:** mediate supported network/MCP paths, inspect content, enforce configured rules and emit signed receipts. TLS passthrough does not expose encrypted body content. Enforce non-bypassable egress independently and test AWS SDK/Bedrock/Terraform compatibility.
- **Credential delivery:** solve the EC2 metadata restriction using a tested short-lived credential path without granting agents access to privileged credentials or relying on static keys.
- **Recorder:** protect signing keys and evidence storage outside the agent's control; test required allow-path receipts and verify signatures against pinned keys. Receipt coverage is not proof of all network activity or downstream success.

### 11.3 Infrastructure policy and integrity — Epic II

```text
security/
├── checkov/
│   ├── config.example.yaml
│   └── README.md
├── opa/
│   ├── policies/
│   │   ├── ec2.rego
│   │   ├── storage.rego
│   │   ├── network.rego
│   │   └── scope.rego
│   ├── tests/
│   └── README.md
└── integrity/
    ├── manifest.schema.json
    ├── baseline.example.json
    ├── baseline_builder.py
    ├── baseline_verifier.py
    ├── artifact_hasher.py
    └── README.md
```

Checkov and OPA/Conftest produce deterministic findings and verdicts from exact inputs. Policy errors or unavailable evaluation stop authorization. Integrity tooling implements the Tripwire-inspired signed baseline for source, prompts, tool definitions, dependencies, modules and security configuration. A baseline must be generated and signed by an independent trusted operator. A hash alone is not authenticity, and a valid baseline is not proof that runtime behavior is safe.

## 12. Governance — `governance/` (Epic II)

```text
governance/
├── policy/
│   ├── evaluator.py
│   ├── decision_builder.py
│   └── README.md
└── approval/
    ├── canonicalize.py
    ├── manifest_builder.py
    ├── signer.py
    ├── signature_verifier.py
    ├── authorization_store.py
    └── README.md
```

| File | Responsibility |
|---|---|
| `evaluator.py` | Invoke deterministic scanners/policy engine, bind verdict to exact artifact and policy bundle |
| `decision_builder.py` | Construct typed, attributable decision with rule IDs and digest |
| `canonicalize.py` | Specify canonical signed bytes, schema version and algorithm handling |
| `manifest_builder.py` | Assemble exact plan/config/catalog/source/scope/policy references and approval metadata |
| `signer.py` | Independent signing interface; signing key not accessible to agent runtime |
| `signature_verifier.py` | Verify against pinned trusted keys and approved algorithm, never trust key supplied by artifact |
| `authorization_store.py` | Durable independent authorization records and atomic single-use claims; worker consumes in Epic III |

DGC is a future adapter, not a prerequisite. The independent authorization mechanism must operate without model approval. The signing process, storage identity and nonce claim are real boundaries, not simply Python imports shared with the agent.

## 13. Deployment workers — `workers/` (Epic III)

| File | Responsibility |
|---|---|
| `plan_verifier.py` | Independently validate plan bytes, signature, scope, source, policy and toolchain; reject expired or altered artifacts |
| `credential_provider.py` | Acquire scoped temporary deployment credentials inside the worker only |
| `execution_ledger.py` | Bind execution to atomic nonce reservation, target state key and durable execution record |
| `terraform_executor.py` | Execute only exact approved saved plan with fixed arguments, no replanning or arbitrary command |
| `worker_main.py` | Isolated worker entry point, independent identity and structured result handling |

The worker receives protected artifact references, not a shell command or arbitrary path. Verify before execution and protect bytes against replacement between checks and apply. On partial or uncertain outcomes, reconcile with state and cloud evidence; never automatically retry apply or destroy. No agent deployment credentials, deployer trust or worker signing secrets belong in `agents/`, `tools/` or `config/`.

## 14. Integrations — `integrations/`

| Folder / file | Purpose | Gate |
|---|---|---:|
| `bedrock/client.py` | Bounded inference client with timeout and approved model selection | 04 |
| `bedrock/structured_output.py` | Validate structured model output; safe error handling | 07 |
| `github/client.py` | Scoped repository operations | 19 |
| `github/pull_request.py` | Proposed code/change PR and immutable commit reference | 19 |
| `jira/client.py` | Scoped change-ticket operations | 20 |
| `jira/change_record.py` | Redacted summary, decision and approval reference | 20 |
| `cloudtrail/collector.py` | Retrieve scoped independent cloud audit observations | 22 |

Repository and ticket text are untrusted inputs. GitHub merge status and Jira issue status are not cryptographic approval by themselves. Never transmit raw Terraform state, plan JSON, secret values or signing keys to any integration. Future MCP and Kong adapters are optional and should not be introduced before the direct reference path is validated.

## 15. Telemetry and evidence — `telemetry/`

```text
telemetry/
├── collectors/
│   ├── agentsh_collector.py
│   ├── pipelock_collector.py
│   └── cloud_event_collector.py
├── evidence/
│   ├── event_writer.py
│   ├── receipt_verifier.py
│   ├── normalizer.py
│   └── correlator.py
├── prometheus/
│   ├── prometheus.yml.example
│   └── alert-rules.yml
└── grafana/
    └── dashboards/
        ├── planning.json
        ├── runtime-security.json
        └── evidence-health.json
```

Gate 05 introduces the event schema and Gate 10 structured workflow logs. Gate 12 introduces receipt collection and pinned-key verification. Gate 22 integrates independent sources, correlation, protected storage, operational metrics and dashboards.

The normalizer maps producer records into `EvidenceEvent`. The correlator distinguishes producer-reported identifiers from trusted boundary IDs and marks uncertain matches and missing sources. Preserve raw protected evidence references. An allow decision is not an execution success; the latter requires worker records and independent cloud observations. Metrics must avoid high-cardinality identifiers and sensitive values. Keep administrative/metrics interfaces outside agent access.

## 16. Testing — `tests/`

| Directory / representative file | Test purpose |
|---|---|
| `unit/test_schemas.py` | Strict data contracts and invalid inputs |
| `unit/test_catalog.py` | Approved module selection, immutable references and parameter bounds |
| `unit/test_plan_parser.py` | Change summaries, unknown/destructive actions and redaction |
| `unit/test_routing.py` | Explicit workflow transitions and bounded retries |
| `integration/test_aws_discovery.py` | Sandbox identity, pagination, permissions and inventory completeness |
| `integration/test_bedrock.py` | Approved model, typed output and failure behavior |
| `integration/test_terraform_plan.py` | Saved plan, lock behavior and protected artifacts; no workload apply |
| `security/test_identity_boundaries.py` | Agent cannot mutate resources or assume worker identity |
| `security/test_agentsh.py` | Expected local execution restrictions (II) |
| `security/test_pipelock.py` | Mediated communication, DLP, MCP and receipt checks (II) |
| `security/test_combined_enforcement.py` | Controlled direct-egress and combined-control tests (II) |
| `security/test_integrity.py` | Altered artifact or baseline rejected (II) |
| `security/test_approval.py` | Wrong signer, target, expiry and replay rejection (II/III) |
| `acceptance/test_plan_only.py` | Natural-language request reaches awaiting approval without mutation (I) |
| `acceptance/test_approved_deployment.py` | Exact approved plan executed by independent worker (III) |
| `acceptance/test_drift.py` | Expected-versus-observed findings without automatic remediation (IV) |
| `fixtures/` | Synthetic resource records, mock responses, redacted plans and fake credentials only |

Use offline fixtures by default. Live cloud tests require an explicit opt-in, verified sandbox account and narrowly scoped credentials. Any mutation test belongs to a disposable test environment and is operator-authorized, not part of the default gate checker. Security tests must distinguish observed prevention, detection, warning, unsupported coverage and unknown outcomes.

## 17. Benchmarks and research — Epic IV

```text
benchmarks/
├── README.md
├── scenarios.yaml
├── runner.py
├── metrics.py
└── report_template.md
research/
├── findings.md
├── limitations.md
└── aegis-handoff.md
```

Run equivalent controlled scenarios under four configurations: restricted baseline, agentsh only, Pipelock only, and combined. Record exact versions, policy revisions, workload, repetitions, test conditions, pass/fail criteria, false positives, latency and evidence completeness. Store real raw results externally; publish only reviewed sanitized summaries. Results are empirical observations under stated conditions, not universal guarantees.

`aegis-handoff.md` identifies validated reusable execution policies, egress patterns, integrity tooling, receipt adapters, test fixtures and known gaps. It must separate reusable security controls from HEPHAESTUS-specific Terraform and AWS logic. AEGIS is a subsequent project, not an implementation folder in this repository.

## 18. Documentation and operations

| Location | Purpose |
|---|---|
| `docs/adr/` | Individual architectural decision records; keep the summary in architecture.md synchronized |
| `docs/runbooks/bootstrap.md` | Human-controlled deployment of foundations |
| `docs/runbooks/teardown.md` | Scoped teardown order, account checks, preservation of needed evidence |
| `docs/runbooks/recovery.md` | Failed plan/apply and uncertain-outcome reconciliation |
| `docs/runbooks/incident-response.md` | Containment, preservation and independent review (II onward) |
| `docs/runbooks/key-rotation.md` | Independent signing/trust key rotation (II onward) |
| `docs/speechops/` | Gate-specific interview explanations; filenames `gateNN.md` |
| `scripts/operations/` | Operator-only lifecycle helpers; no agent access to privileged operations |

SpeechOPS explains what was built, why it matters, what the trust boundary is, how it can fail and how the student verified the result. It may live inside the gate guide initially; dedicated SpeechOPS files are optional extracts, not duplicate sources of truth.

## 19. Gate documents and validation scripts

Every gate has `gates/gateNN.md` and `scripts/validation/gateNN_check.py`. The table below is the authoritative planned mapping. Child stories for Gates 11–26 are not created yet; no Jira IDs are invented for them.

| Gate | Jira | Guide | Validator | Primary deliverable |
|---:|---|---|---|---|
| 01 | [HEPH-5](https://theowaf.atlassian.net/browse/HEPH-5) | `gate01.md` | `gate01_check.py` | AWS identity, prerequisites, safety and cost preflight |
| 02 | [HEPH-6](https://theowaf.atlassian.net/browse/HEPH-6) | `gate02.md` | `gate02_check.py` | Backend, VPCs and foundation state |
| 03 | [HEPH-7](https://theowaf.atlassian.net/browse/HEPH-7) | `gate03.md` | `gate03_check.py` | Independent IAM principals and trust |
| 04 | [HEPH-8](https://theowaf.atlassian.net/browse/HEPH-8) | `gate04.md` | `gate04_check.py` | Runtime, Python/Terraform, Bedrock |
| 05 | [HEPH-9](https://theowaf.atlassian.net/browse/HEPH-9) | `gate05.md` | `gate05_check.py` | Strict schemas and tests |
| 06 | [HEPH-10](https://theowaf.atlassian.net/browse/HEPH-10) | `gate06.md` | `gate06_check.py` | Structured read-only AWS inventory |
| 07 | [HEPH-11](https://theowaf.atlassian.net/browse/HEPH-11) | `gate07.md` | `gate07_check.py` | Intent and architecture agents |
| 08 | [HEPH-12](https://theowaf.atlassian.net/browse/HEPH-12) | `gate08.md` | `gate08_check.py` | Approved module catalog and rendering |
| 09 | [HEPH-13](https://theowaf.atlassian.net/browse/HEPH-13) | `gate09.md` | `gate09_check.py` | Validation, protected saved plan |
| 10 | [HEPH-14](https://theowaf.atlassian.net/browse/HEPH-14) | `gate10.md` | `gate10_check.py` | Plan-only LangGraph workflow |
| 11 | HEPH-2 | `gate11.md` | `gate11_check.py` | agentsh runtime enforcement |
| 12 | HEPH-2 | `gate12.md` | `gate12_check.py` | Pipelock mediation and receipts |
| 13 | HEPH-2 | `gate13.md` | `gate13_check.py` | Combined enforcement tests |
| 14 | HEPH-2 | `gate14.md` | `gate14_check.py` | Checkov/OPA deterministic evaluation |
| 15 | HEPH-2 | `gate15.md` | `gate15_check.py` | Signed integrity baseline |
| 16 | HEPH-2 | `gate16.md` | `gate16_check.py` | Independent approval manifest |
| 17 | HEPH-3 | `gate17.md` | `gate17_check.py` | Isolated deployment worker |
| 18 | HEPH-3 | `gate18.md` | `gate18_check.py` | Security, cost, compliance agents |
| 19 | HEPH-3 | `gate19.md` | `gate19_check.py` | GitHub integration |
| 20 | HEPH-3 | `gate20.md` | `gate20_check.py` | Jira change management |
| 21 | HEPH-3 | `gate21.md` | `gate21_check.py` | Independent verification |
| 22 | HEPH-3 | `gate22.md` | `gate22_check.py` | Telemetry and evidence correlation |
| 23 | HEPH-4 | `gate23.md` | `gate23_check.py` | Drift detection |
| 24 | HEPH-4 | `gate24.md` | `gate24_check.py` | Controlled adversarial tests |
| 25 | HEPH-4 | `gate25.md` | `gate25_check.py` | Comparative benchmarks |
| 26 | HEPH-4 | `gate26.md` | `gate26_check.py` | Enterprise acceptance and handoff |

The validators default to non-mutating checks, report explicit PASS/FAIL/SKIP with reasons, and exit nonzero when required checks fail or cannot be performed. A skipped mandatory security check does not satisfy Definition of Done. `all_gates_check.py` runs only applicable implemented validators up to a specified gate, records results and does not infer success from missing scripts.

## 20. Runtime artifacts — not Git source

```text
# Illustrative local scratch layout; production storage is separate
.heph/
├── requests/
│   └── <request-id>/
│       ├── intent.json
│       ├── inventory.json
│       ├── desired-state.json
│       ├── generated-config/
│       ├── plan.tfplan
│       ├── plan-summary.json
│       └── artifact-manifest.json
├── logs/
└── cache/
```

Even redacted summaries may be sensitive. Only use local scratch for a bounded lab with restrictive permissions and lifecycle cleanup. The approved artifact, signature and independent evidence live in protected storage; the agent's scratch directory is not the authority for deployment. Actual storage locations are trusted configuration, never LLM-provided paths. Preserve evidence needed for audit/recovery before cleanup.

| Data | Storage boundary |
|---|---|
| Terraform state | Encrypted S3 backend, narrowly scoped state keys |
| Saved plans and raw plan JSON | Restricted encrypted artifact store; not Git or model input |
| Approval records and nonce claims | Independent protected authorization store |
| Signing private keys | Isolated signer or approved key-management service |
| Pipelock receipts and independent logs | Protected recorder and external evidence storage |
| Sanitized benchmark reports | Reviewed research outputs; safe for repository if approved |

Suggested `.gitignore` starting point (review at Gate 01):

```gitignore
.env
.env.*
!.env.example
.venv/
__pycache__/
.pytest_cache/
.heph/
**/.terraform/
*.tfstate
*.tfstate.*
*.tfplan
*.tfvars
*.tfvars.json
!*.tfvars.example
backend.hcl
*.pem
*.key
crash.log
*.log
```

Commit reviewed `.terraform.lock.hcl` files. Do not commit actual secrets even if their names are not ignored. Use secret scanning, access controls and review; `.gitignore` is not a security boundary. Do not store private signing material in Git even if encrypted unless a separate reviewed key-management design explicitly requires it.

## 21. Dependency and trust direction

```mermaid
flowchart TD
    CLI[heph.py] --> WF[Planning workflow]
    WF --> A[Agents]
    A --> S[Schemas]
    A --> T[Deterministic tools]
    A --> B[Bedrock integration]
    T --> C[Core services]
    T --> M[Approved module catalog]
    T --> P[Protected plan artifact]
    P --> G[Independent governance II]
    G --> O[Signed authorization]
    O --> W[Isolated worker III]
    P --> W
    W --> V[Independent verification]
    A -. diagnostics .-> E[Evidence collection]
    G -. decisions .-> E
    W -. outcomes .-> E
    V -. observations .-> E
```

The arrows describe data and dependency flow, not network routes or direct access privileges. Core and schemas must not import agents or workers. The planner does not import or call the deployment executor. Independent governance and worker components may share versioned schema definitions and verification libraries, but run under separate identities. agentsh surrounds runtime execution; Pipelock mediates its supported communications. Their policies and signing keys remain outside the runtime's write access.

## 22. Epic I minimum working tree

The first milestone needs only root documentation/configuration, Terraform bootstrap and foundation, runtime, IAM controls, core services, Epic I schemas, six planning components, tools, Bedrock, the module catalog, tests and Gates 01–10. It does not need a functioning deployment worker, Pipelock, agentsh, OPA, Checkov, a web UI, Kubernetes, MCP federation, Jira runtime integration, self-hosted LLM, NeMo Guardrails or AEGIS.

Expected demonstration:

```text
Request: Plan a private Ubuntu EC2 instance with 30 GiB encrypted storage.
Intent: valid
Discovery: complete within approved scope
Design: approved catalog candidate selected
Configuration: generated and validated
Plan: saved and summarized
Workflow status: AWAITING_APPROVAL
Workload infrastructure mutations by agent: none
```

The exact change count depends on the selected module and discovered resources. The student must show actual test results, not simply this expected transcript.

## 23. Definition of Done for repository changes

- [ ] File belongs to the current gate and documented directory owner.
- [ ] Code is reviewable, reproducible and uses pinned trusted inputs.
- [ ] No secrets, sensitive plans, state or raw evidence are committed.
- [ ] Relevant positive and negative tests pass in the intended environment.
- [ ] Required validation script passes; skipped required checks are unresolved.
- [ ] Trust boundaries and permission implications are documented.
- [ ] SpeechOPS and cleanup/recovery instructions are available.
- [ ] Jira story and documentation reflect actual implementation status.

## 24. Open decisions and maintenance

This inventory adds proposed `core/`, `config/`, `tools/`, `prompts/`, `docs/` and `benchmarks/` directories to the high-level tree in architecture.md. They are organizational refinements, not new mandatory technologies. Confirm exact dependency lock format, upstream agentsh/Pipelock configuration schemas, credential delivery, artifact storage and signer backend at their implementation gates. Actual repository contents and deployed resources have not been inventoried or verified by this document.

When a gate changes a public contract, trust boundary, path or dependency, update this document, [architecture.md](architecture.md), the threat model and the associated Jira story as appropriate. Preserve previous gate numbering and avoid redundant directories. Use architecture decision records for material design changes.

**Next document:** [README.md](README.md), followed by [threat-model.md](threat-model.md) and Gate 01.
