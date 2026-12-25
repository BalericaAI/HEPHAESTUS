"""Off-host Gate16 contracts. Deliberately not included in runtime release."""
from typing import Annotated, Literal
import re
from pydantic import Field, StringConstraints, model_validator
from schemas.common import Contract, Digest, Timestamp, Scope, RequestId, TraceId, PlanId, parse_time
from schemas.executive import ThreadId
from schemas.plan import PlanArtifact,PlanSummary
from schemas.module_selection import ModuleSelection
from schemas.planner import PlannerReceipt
from schemas.catalog import RenderManifest
from core.request_boundary import ApprovedTarget,CatalogPin

ChainId=Annotated[str,StringConstraints(pattern=r"^[0-9a-f]{32}$")]
MandateId=Annotated[str,StringConstraints(pattern=r"^mandate-[0-9a-f]{32}$")]
Signature=Annotated[str,StringConstraints(pattern=r"^[0-9a-f]{128}$")]
Approver=Annotated[str,StringConstraints(pattern=r"^[a-z][a-z0-9-]{2,39}$")]
RoleArn=Annotated[str,StringConstraints(pattern=r"^arn:aws:iam::[0-9]{12}:role/[A-Za-z0-9_+=,.@/-]{1,256}$")]
Profile=Annotated[str,StringConstraints(pattern=r"^[A-Za-z0-9_.@+=,-]{1,80}$")]
MAX_PLAN_AGE=900
MAX_SNAPSHOT_AGE=120
MAX_MANDATE_TTL=300
MAX_LIVE_AGE=120

class ApprovalTrust(Contract):
    schema_version: Literal["HEPH-GATE16-TRUST-1"]
    target: ApprovedTarget
    catalog_pin: CatalogPin
    release_sha256: Digest
    host_sha256: Digest
    policy_bundle_sha256: Digest
    evidence_chain_id: ChainId
    evidence_key_sha256: Digest
    approval_key_sha256: Digest
    journal_id: ChainId
    approver_id: Approver
    reviewer_role_arn: RoleArn
    reviewer_profile: Profile
    @model_validator(mode="after")
    def separated(self):
        if self.approval_key_sha256==self.evidence_key_sha256:
            raise ValueError("evidence and approval keys must differ")
        if self.journal_id==self.evidence_chain_id:
            raise ValueError("approval and evidence chains must differ")
        prefix=f"arn:aws:iam::{self.target.scope.account_id}:role/"
        name=self.reviewer_role_arn[len(prefix):]
        if (not self.reviewer_role_arn.startswith(prefix) or
            not re.fullmatch(r"(?:[A-Za-z0-9_+=,.@-]+/)*[A-Za-z0-9_+=,.@-]+",name) or
            name.lower().startswith("heph/dev/") or name.rsplit("/",1)[-1].lower().startswith("heph-dev-") or
            self.reviewer_profile.lower()=="default"):
            raise ValueError("independent approved reviewer required")
        if self.target.ami_owner_id!="099720109477":
            raise ValueError("approved Canonical owner required")
        return self

class ReviewMetadata(Contract):
    artifact: PlanArtifact = Field(alias="artifact.json")
    summary: PlanSummary = Field(alias="summary.json")
    receipt: PlannerReceipt = Field(alias="receipt.json")
    selection: ModuleSelection = Field(alias="module-selection.json")
    manifest: RenderManifest = Field(alias="config-manifest.json")

class ReviewSnapshot(Contract):
    schema_version: Literal["HEPH-GATE16-REVIEW-1"] = Field(alias="schema")
    captured_at: Timestamp
    evidence_sha256: Digest
    metadata: ReviewMetadata
    host_sha256: Digest
    release_sha256: Digest
    settings_sha256: Digest
    thread_id: ThreadId
    approval_granted: Literal[False]
    deployment_authorized: Literal[False]

class PlanBinding(Contract):
    scope: Scope
    thread_id: ThreadId
    plan_id: PlanId
    request_id: RequestId
    trace_id: TraceId
    created_at: Timestamp
    plan_sha256: Digest
    config_sha256: Digest
    receipt_sha256: Digest
    policy_receipt_sha256: Digest
    policy_bundle_sha256: Digest
    selection_sha256: Digest
    state_identity_sha256: Digest
    release_sha256: Digest
    host_sha256: Digest
    settings_sha256: Digest
    evidence_sha256: Digest
    evidence_head_sha256: Digest
    evidence_sequence: Annotated[int,Field(ge=1,le=10000)]
    review_content_sha256: Digest

class Mandate(Contract):
    schema_version: Literal["HEPH-GATE16-MANDATE-1"]
    mandate_id: MandateId
    trust_sha256: Digest
    approver_id: Approver
    key_sha256: Digest
    binding: PlanBinding
    review_snapshot_sha256: Digest
    review_captured_at: Timestamp
    issued_at: Timestamp
    expires_at: Timestamp
    decision: Literal["APPROVE","DENY"]
    purpose: Literal["PLAN_HANDOFF_ONLY"]
    deployment_authorized: Literal[False]
    @model_validator(mode="after")
    def clocks(self):
        plan,review,issue,end=map(parse_time,(self.binding.created_at,self.review_captured_at,self.issued_at,self.expires_at))
        if not (plan<=review<=issue<end and (issue-review).total_seconds()<=MAX_SNAPSHOT_AGE
                and (end-issue).total_seconds()<=MAX_MANDATE_TTL and (end-plan).total_seconds()<=MAX_PLAN_AGE):
            raise ValueError("mandate time bounds")
        return self

class SignedMandate(Contract):
    payload: Mandate
    signature_hex: Signature

class Revocation(Contract):
    schema_version: Literal["HEPH-GATE16-REVOKE-1"]
    mandate_id: MandateId
    mandate_sha256: Digest
    trust_sha256: Digest
    approver_id: Approver
    key_sha256: Digest
    revoked_at: Timestamp
    reason: Literal["WITHDRAWN","DRIFT","INCIDENT"]

class SignedRevocation(Contract):
    payload: Revocation
    signature_hex: Signature

class LiveCheck(Contract):
    checked_at: Timestamp
    started_at: Timestamp
    state_identity_sha256: Digest
    inventory_sha256: Digest
    principal_sha256: Digest
    scope: Scope
    outcome: Literal["READ_ONLY_VERIFIED"]
    @model_validator(mode="after")
    def times(self):
        if not 0<=(parse_time(self.checked_at)-parse_time(self.started_at)).total_seconds()<=MAX_LIVE_AGE:
            raise ValueError("live check time bounds")
        return self

class Handoff(Contract):
    schema_version: Literal["HEPH-GATE16-HANDOFF-1"]
    mandate_id: MandateId
    mandate_sha256: Digest
    binding: PlanBinding
    consumed_at: Timestamp
    fresh_review_snapshot_sha256: Digest
    fresh_review_captured_at: Timestamp
    live: LiveCheck
    approval_granted: Literal[True]
    handoff_consumed: Literal[True]
    deployment_authorized: Literal[False]
    apply_permitted: Literal[False]
    @model_validator(mode="after")
    def times(self):
        now,review,check=map(parse_time,(self.consumed_at,self.fresh_review_captured_at,self.live.checked_at))
        if not (review<=parse_time(self.live.started_at)<=check<=now and
                (now-review).total_seconds()<=MAX_SNAPSHOT_AGE and
                (now-check).total_seconds()<=MAX_LIVE_AGE):
            raise ValueError("handoff timing")
        return self

class JournalEvent(Contract):
    schema_version: Literal["HEPH-GATE16-JOURNAL-1"]
    journal_id: ChainId
    trust_sha256: Digest
    sequence: Annotated[int,Field(ge=1,le=10000)]
    previous_sha256: Digest
    recorded_at: Timestamp
    event: Literal["REGISTERED","REVOKED","CONSUMED"]
    mandate: SignedMandate | None
    revocation: SignedRevocation | None
    handoff: Handoff | None
    @model_validator(mode="after")
    def shape(self):
        if (self.mandate is not None,self.revocation is not None,self.handoff is not None)!={
            "REGISTERED":(True,False,False),"REVOKED":(False,True,False),"CONSUMED":(False,False,True)}[self.event]:
            raise ValueError("event shape")
        return self
