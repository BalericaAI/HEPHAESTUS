# Gate 06 — Engineering verification

**Offline engineering report.** No actual AWS API request, runtime replacement,
Terraform plan/apply or model inference occurred during engineering.

| Verification | Result |
|---|---|
| Merged source with Gates 02–05 and Gate 04 compatibility patch | PASS |
| Gate 06 CLI patch applies against delivered Gate 04 CLI | PASS |
| Fresh Python 3.12 environment with both hash-locked dependency files | PASS — 12 packages |
| Gate 06 tests | PASS — 39/39 |
| Gate 05 regression | PASS — 59/59, 10 schemas match |
| Gate 03/04 regression | PASS — 19/19 (mocked tests only) |
| Actual Botocore SDK model, arguments and response shapes | PASS — empty and populated synthetic workload using Stubber |
| Normalized empty foundation | PASS — 7 records, 5 edges, 6 EC2 calls, explicit EBS skip |
| Normalized populated fixture | PASS — 9 records, 8 edges, 7 EC2 calls |
| Pagination / bounded errors / fail-closed data discard | PASS |
| Exact discovery role assumption / wrong-role refusal | PASS — mocked |
| Direct and geographic profile release rotation policy preservation | PASS — local contract, no IAM mutation |
| Build Linux x86-64 CPython 3.12 runtime archive | PASS — 47,585,367 bytes, 12 hash-locked packages, pinned Terraform checksum |
| Embedded target manifest read and verified against fixture | PASS |
| Gate 04 bootstrap safe extraction of final archive | PASS |
| Import bundled pydantic-core/Boto3 and discovery module under CPython 3.12 | PASS |
| Bundled Terraform invocation | PASS — 1.14.8 linux_amd64 |
| Actual AWS control-plane and runtime release rotation | PENDING — requires approved lab account |
| Live SSM, IMDSv2, STS, EC2 endpoint, discovery and deny-on-mutation | PENDING — requires approved lab account |

The host CPython 3.13 interpreter cannot import the deliberately CPython
3.12-bound native Pydantic Core wheel; the import passed using Python
3.12.16 with site packages disabled and only the extracted vendored
dependencies. The Gate 04 Ubuntu 24.04 image must retain Python 3.12.

The generated test archive uses a synthetic target and is not delivered
for deployment. The operator builds and reviews a fresh account-specific
archive using the independently verified live target. No credentials
or state are included in the source package.

The scope projection and observed classifications cannot prove global AWS
inventory completeness, network reachability, AMI attestation, durable
workflow state or enforcement against a compromised Python process.
Live acceptance remains separate from the offline checks.
