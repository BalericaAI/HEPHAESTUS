"""Strict local checkpoint payload. No credentials, prompts from models or approval."""
from typing import Annotated, Literal
from pydantic import Field, StringConstraints, model_validator
from schemas.common import Contract, Digest
from schemas.workflow_state import WorkflowState
from schemas.planner import PlannerReceipt

ThreadId = Annotated[str, StringConstraints(pattern=r"^wf-[0-9a-f]{32}$")]
Node = Literal["intent","discovery","architecture","select","generate","plan","review"]
STAGES=("INTENT_VALIDATED","DISCOVERED","DESIGN_PROPOSED","MODULE_SELECTED",
        "CONFIG_GENERATED","PLAN_VALIDATED","AWAITING_APPROVAL")
TERMINAL={"NEEDS_DISCOVERY","REJECTED","FAILED","AWAITING_APPROVAL"}
class Usage(Contract):
    input_tokens: Annotated[int, Field(ge=0)]
    output_tokens: Annotated[int, Field(gt=0,le=384)]

class Executive(Contract):
    version: Literal["1.0"]="1.0"
    thread_id: ThreadId
    release_sha256: Digest
    target_sha256: Digest
    catalog_pin_sha256: Digest
    input_text: Annotated[str, StringConstraints(max_length=1024)] | None=None
    workflow: WorkflowState | None=None
    pre_intent_stop: Literal["REJECTED","FAILED"] | None=None
    completed: tuple[Node,...]=()
    intent_usage: Usage | None=None
    architecture_usage: Usage | None=None
    receipt: PlannerReceipt | None=None
    @model_validator(mode="after")
    def coherent(self):
        nodes=("intent","discovery","architecture","select","generate","plan","review")
        if self.completed!=nodes[:len(self.completed)]:
            raise ValueError("noncontiguous nodes")
        w=self.workflow
        if w is None:
            if self.completed or self.intent_usage or self.architecture_usage or self.receipt:
                raise ValueError("premature state")
            if (self.input_text is None)==(self.pre_intent_stop is None):
                raise ValueError("invalid initial state")
        else:
            if self.input_text is not None or self.pre_intent_stop is not None or not self.intent_usage:
                raise ValueError("invalid bound state")
            if w.status in STAGES and self.completed!=nodes[:STAGES.index(w.status)+1]:
                raise ValueError("stage mismatch")
            if not self.completed or ("architecture" in self.completed)!=(self.architecture_usage is not None):
                raise ValueError("usage mismatch")
            if self.architecture_usage and self.architecture_usage.output_tokens>256:
                raise ValueError("architecture budget")
            if (w.plan is not None)!=(self.receipt is not None):
                raise ValueError("receipt mismatch")
            if self.receipt:
                from core.contract_io import digest
                r=self.receipt
                if (r.plan_id,r.scope,r.request_id,r.trace_id,r.created_at,r.artifact_sha256,
                    r.bound_config_sha256,r.catalog_revision,r.release_sha256)!=(
                    w.plan.plan_id,w.scope,w.request_id,w.trace_id,w.plan.created_at,digest(w.plan),
                    w.config_sha256,w.plan.source_commit,self.release_sha256):
                    raise ValueError("receipt binding")
        return self
