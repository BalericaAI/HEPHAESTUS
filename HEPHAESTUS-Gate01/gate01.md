# Gate 01 — Environment Preparation

Jira: [HEPH-5](https://theowaf.atlassian.net/browse/HEPH-5) | Epic I | Plan-only | No provisioning

## Objective
Establish a reproducible local workspace and verify the intended AWS sandbox before any Terraform bootstrap. This gate does not create cloud resources, invoke Bedrock, or grant IAM permissions.

## 1. Prerequisites
Use a dedicated commercial AWS sandbox, a non-root authorized human identity, and an independently confirmed 12-digit account ID. Prefer IAM Identity Center with temporary credentials. Local macOS/Linux is supported; the later runtime is Ubuntu 24.04 x86-64. Install Git >=2.30, Python >=3.11, AWS CLI v2 and Terraform >=1.10 from official sources. These are proposed minimums, not a fully pinned toolchain; record actual versions and pin tested releases before Gate 02. Terraform 1.10 supports S3 native state locking. Do not install agentsh, Pipelock or model SDKs yet.

## 2. Workspace
From the existing HEPHAESTUS Git repository root, merge the supplied files (review existing files before replacing them). Keep architecture.md, directory.md, README.md and threat-model.md. Create a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
python --version
git --version
aws --version
terraform version
```

The validator uses only the Python standard library. No pip installation is required. `pyproject.toml` declares the initial project; dependency locking arrives at Gate 04.

## 3. AWS identity
Configure an existing authorized Identity Center assignment if available:

```bash
aws configure sso --profile heph-dev
aws sso login --profile heph-dev
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN AWS_SECURITY_TOKEN
export AWS_PROFILE=heph-dev
export HEPH_REGION=us-east-1
export HEPH_EXPECTED_ACCOUNT_ID=REPLACE_WITH_APPROVED_12_DIGIT_ID
```

Replace the placeholder using the approved sandbox account record, not the output of STS itself. Never use production credentials. If SSO is unavailable, use an administrator-approved named profile with temporary credentials. Inspect profile configuration for untrusted credential processes, endpoint overrides and unexpected role chaining. The example YAML is a future runtime configuration template; Gate 01 uses environment variables or explicit CLI flags, not YAML parsing.

## 4. Run preflight

```bash
python scripts/validation/gate01_check.py
```

Expected: all local checks pass, STS identity matches the expected account, and the script prints `GATE 01 LOCAL/IDENTITY PREFLIGHT PASSED; manual review still required`. Exit code 0 means only automated preflight passed. A failure exits 1 and blocks progression. The script performs no provisioning. STS identity does not prove least privilege, account isolation or region entitlement.

## 5. Read-only operator review
After identity preflight, inspect the sandbox (commands may require administrator-approved read permissions):

```bash
aws ec2 describe-vpcs --profile "$AWS_PROFILE" --region "$HEPH_REGION" --query 'Vpcs[].{Id:VpcId,CIDR:CidrBlock,Associations:CidrBlockAssociationSet[].CidrBlock}'
aws ec2 describe-availability-zones --profile "$AWS_PROFILE" --region "$HEPH_REGION" --query 'AvailabilityZones[?State==`available`].ZoneName'
aws bedrock list-foundation-models --profile "$AWS_PROFILE" --region "$HEPH_REGION" --query 'modelSummaries[].modelId'
```

Record whether proposed management 10.40.0.0/16 and workload 10.50.0.0/16 CIDRs overlap existing or connected networks. Check two available AZs, EC2/VPC/EIP quotas, Ubuntu 24.04 x86-64 AMI availability and approved Bedrock model or inference profile entitlement. Listing models does not prove invocation access; defer actual inference to Gate 04. Access denied means unknown, not absent; ask the sandbox administrator. Do not broaden permissions merely to pass a check.

## 6. Cost and connectivity review
Proposed runtime: t3.large, 30 GiB encrypted gp3; deployment worker deferred to Epic III. Estimate EC2, EBS, S3, Bedrock tokens, CloudWatch/CloudTrail, NAT or interface endpoint costs using current regional pricing. Choose a connectivity profile before Gate 02; private subnets require explicit access to required AWS APIs. Have the administrator establish budget alerts and an approved spending threshold separately; alerts are not hard caps. Record teardown owner and schedule. No budget resources are created by this gate.

## 7. Negative tests
Run the validator with `--account 000000000000` (must fail before AWS API access). With a valid sandbox profile, use a deliberately different non-placeholder 12-digit expected account (must fail identity check; no mutations). Test missing profile and missing region by unsetting variables in a subshell. Restore correct settings after tests. Do not test with production credentials.

## 8. Evidence and Definition of Done
- [ ] Actual tool versions recorded; workspace and ignore rules reviewed.
- [ ] Expected account independently confirmed; non-root sandbox identity verified.
- [ ] Positive and negative validator tests recorded with exit codes.
- [ ] CIDRs, AZs, quotas, AMI and Bedrock access reviewed; unknowns resolved or explicitly deferred with owner.
- [ ] Cost estimate, budget alerts, connectivity choice and cleanup owner documented.
- [ ] No credentials, raw identity output, Terraform state or secrets committed.
- [ ] SpeechOPS completed; instructor reviews evidence before closing HEPH-5.

Store sanitized evidence in an ignored `.heph/` directory or approved protected evidence store. No cloud teardown is necessary because this gate provisions nothing. Deactivate the virtual environment and log out of SSO when finished if appropriate.

## 9. SpeechOPS
Explain why STS identity verification differs from authorization; why expected account must be independently configured; why temporary credentials matter; why Terraform remote state and locking arrive in Gate 02; why private subnet does not mean no outbound access; why budget alerts are not spending caps; why the agent must never inherit the human bootstrap role; and why local macOS is not the Linux enforcement research runtime.

## Next
Gate 02 — Terraform Bootstrap (HEPH-6). Do not proceed until Gate 01 acceptance is reviewed.
