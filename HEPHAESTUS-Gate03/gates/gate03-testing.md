# Gate 03 — Package engineering verification

**Status: development package validated offline; live sandbox acceptance pending.**

| Check | Observed result |
|---|---|
| Python syntax compilation | Passed for core identity, policy compiler and checker |
| Python standard-library tests | 11 passed |
| Policy contract cases, model disabled | 64 tested with the local narrow policy-subset evaluator |
| Policy contract cases, model enabled | 66 tested with the local narrow policy-subset evaluator |
| Terraform dependency versions | 1.14.8 / AWS 6.66.0, consistent with Gate 02 |
| Terraform binary archive checksum | Matched HashiCorp checksum |
| Terraform formatting | Passed |
| Offline init with reviewed Gate 02 lockfile and synthetic local fixture | Passed; Terraform reported AWS provider signed by HashiCorp |
| Provider schema validation | Blocked by development sandbox restriction on local Unix plugin sockets |
| AWS IAM policy simulation and STS/API live authorization | Not performed; requires user's approved sandbox |
| Terraform plan/apply, seal, idempotence and teardown | Not performed |

Unit tests model a restricted subset of IAM policy semantics and mock subprocess
operations. They are not the AWS IAM service. No actual AWS account credentials,
IAM resources, role sessions, model invocation or state were accessed. The live
checker and trust-seal workflow must be run after reviewing the operator's
configuration and before progressing to the Gate 04 runtime.

Known integration requirements: verify the deny-only quarantined trust in the
actual IAM service, the restricted SSM Agent role on the actual EC2 host, the
exact role simulation context evaluation, and the Terraform planner read/lock-only
backend behavior at the later planning gate. Stop on a provider or service
compatibility failure rather than broadening rights to obtain a green result.
