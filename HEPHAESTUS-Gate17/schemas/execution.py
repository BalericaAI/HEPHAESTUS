"""Gate17 contracts: separate explicit execution decision and durable attempt."""
from typing import Literal,Annotated
from pydantic import Field,StringConstraints,model_validator
from schemas.common import Contract,Digest,Timestamp,parse_time
from schemas.approval import ChainId,MandateId,Signature,PlanBinding,Profile,RoleArn
from schemas.common import AccountId
MAX_TICKET_AGE=180

class ExecutionTrust(Contract):
    schema_version: Literal["HEPH-GATE17-TRUST-1"]
    approval_trust_sha256: Digest
    execution_journal_id: ChainId
    executor_role_arn: RoleArn
    executor_profile: Profile
    window_starts_at: Timestamp
    window_expires_at: Timestamp
    # Independently verified role policy bundle, including time-bound trust.
    role_bundle_sha256: Digest
    toolchain_release_sha256: Digest
    deployment_role_name: Literal["heph-gate17-execution"]
    @model_validator(mode="after")
    def window(self):
        if not 0<(parse_time(self.window_expires_at)-parse_time(self.window_starts_at)).total_seconds()<=2700:
            raise ValueError("change window duration")
        return self

class ExecutionTicket(Contract):
    schema_version: Literal["HEPH-GATE17-TICKET-1"]
    execution_id: Annotated[str,StringConstraints(pattern=r"^exec-[0-9a-f]{32}$")]
    execution_trust_sha256: Digest
    approval_trust_sha256: Digest
    execution_journal_id: ChainId
    prior_execution_head: Digest
    authority_head: Digest
    mandate_id: MandateId
    mandate_sha256: Digest
    handoff_sha256: Digest
    binding: PlanBinding
    review_snapshot_sha256: Digest
    issued_at: Timestamp
    expires_at: Timestamp
    purpose: Literal["APPLY_EXACT_SAVED_PLAN_ONCE"]
    change_window_confirmed: Literal[True]
    @model_validator(mode="after")
    def dates(self):
        t,e=map(parse_time,(self.issued_at,self.expires_at))
        if not 0<(e-t).total_seconds()<=MAX_TICKET_AGE:raise ValueError("ticket TTL")
        return self

class SignedExecution(Contract):
    payload: ExecutionTicket
    signature_hex: Signature

class Cancellation(Contract):
    schema_version: Literal["HEPH-GATE17-CANCEL-1"]
    ticket_sha256: Digest
    execution_id: Annotated[str,StringConstraints(pattern=r"^exec-[0-9a-f]{32}$")]
    trust_sha256: Digest
    cancelled_at: Timestamp
    reason: Literal["WITHDRAWN","DRIFT","INCIDENT"]
class SignedCancellation(Contract):
    payload: Cancellation
    signature_hex: Signature

class ApplyResult(Contract):
    status: Literal["APPLIED_VERIFIED","ABORTED_BEFORE_APPLY","APPLY_UNCERTAIN"]
    finished_at: Timestamp
    apply_invoked: bool
    state_sha256: Digest | None
    instance_sha256: Digest | None
    @model_validator(mode="after")
    def coherent(self):
        if self.status=="APPLIED_VERIFIED":
            if not self.apply_invoked or self.state_sha256 is None or self.instance_sha256 is None:raise ValueError("verification absent")
        elif self.state_sha256 is not None or self.instance_sha256 is not None or self.apply_invoked!=(self.status=="APPLY_UNCERTAIN"):
            raise ValueError("inconsistent result")
        return self

class ExecutionEvent(Contract):
    schema_version: Literal["HEPH-GATE17-JOURNAL-1"]
    journal_id: ChainId
    trust_sha256: Digest
    sequence: Annotated[int,Field(ge=1,le=10000)]
    previous_sha256: Digest
    recorded_at: Timestamp
    event: Literal["ATTEMPTED","CANCELLED","RESULT"]
    ticket: SignedExecution
    cancellation: SignedCancellation | None
    result: ApplyResult | None
    @model_validator(mode="after")
    def coherent(self):
        if (self.cancellation is not None)!=(self.event=="CANCELLED") or (self.result is not None)!=(self.event=="RESULT"):raise ValueError("event shape")
        return self
