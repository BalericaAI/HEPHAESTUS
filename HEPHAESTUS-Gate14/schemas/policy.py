"""Gate 14 local policy evidence. Not deployment approval or independent signature."""
from typing import Literal
from schemas.common import Contract,Digest,PlanId
CHECK_IDS=("CKV_AWS_8","CKV_AWS_79","CKV_AWS_88","CKV_AWS_126")
OPA_VERSION="1.8.0"
CHECKOV_VERSION="3.2.495"
POLICY_VERSION="heph-gate14-v1"
class PolicyReceipt(Contract):
    version: Literal["1.0"]="1.0"
    plan_id: PlanId
    plan_sha256: Digest
    plan_json_sha256: Digest
    config_sha256: Digest
    release_sha256: Digest
    selection_sha256: Digest
    policy_bundle_sha256: Digest
    checkov_output_sha256: Digest
    opa_output_sha256: Digest
    checkov_version: Literal["3.2.495"]=CHECKOV_VERSION
    opa_version: Literal["1.8.0"]=OPA_VERSION
    policy_version: Literal["heph-gate14-v1"]=POLICY_VERSION
    checkov_passed: tuple[Literal["CKV_AWS_8"],Literal["CKV_AWS_79"],Literal["CKV_AWS_88"],Literal["CKV_AWS_126"]]
    opa_allow: Literal[True]
    decision: Literal["PASS"]="PASS"
    integrity: Literal["LOCAL_UNVERIFIED"]="LOCAL_UNVERIFIED"
    deployment_authorized: Literal[False]=False
