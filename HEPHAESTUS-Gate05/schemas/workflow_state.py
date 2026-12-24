"""Epic I state only. AWAITING_APPROVAL is terminal, not an approval."""
from typing import Literal
from pydantic import model_validator
from core.contract_io import ContractRejected, digest
from schemas.common import Correlated, Digest, Timestamp, parse_time
from schemas.request import InfrastructureRequest
from schemas.inventory import InventorySnapshot
from schemas.desired_state import DesiredState
from schemas.module_selection import ModuleSelection
from schemas.plan import PlanArtifact, PlanSummary

Stage = Literal["INTENT_VALIDATED", "NEEDS_DISCOVERY", "DISCOVERED",
                "DESIGN_PROPOSED", "MODULE_SELECTED", "CONFIG_GENERATED",
                "PLAN_VALIDATED", "AWAITING_APPROVAL", "REJECTED", "FAILED"]
Failure = Literal["DISCOVERY_INCOMPLETE", "INVALID_INTENT", "UNSAFE_DESIGN",
                  "INVALID_CONFIG", "INVALID_PLAN", "STALE_INVENTORY", "INTERNAL"]

class WorkflowState(Correlated):
    updated_at: Timestamp
    status: Stage
    request: InfrastructureRequest
    inventory: InventorySnapshot | None = None
    desired_state: DesiredState | None = None
    module_selection: ModuleSelection | None = None
    config_sha256: Digest | None = None
    plan: PlanArtifact | None = None
    summary: PlanSummary | None = None
    failure_code: Failure | None = None

    @model_validator(mode="after")
    def coherent(self):
        items = (self.inventory, self.desired_state, self.module_selection,
                 self.config_sha256, self.plan)
        present = tuple(x is not None for x in items)
        counts = {"INTENT_VALIDATED":0,"DISCOVERED":1,"DESIGN_PROPOSED":2,
                  "MODULE_SELECTED":3,"CONFIG_GENERATED":4,"PLAN_VALIDATED":5,
                  "AWAITING_APPROVAL":5}
        if self.status in counts:
            if present != tuple(i < counts[self.status] for i in range(5)):
                raise ValueError("missing or premature stage data")
            if self.failure_code is not None:
                raise ValueError("unexpected failure code")
        elif self.status == "NEEDS_DISCOVERY":
            if any(present[1:]) or self.failure_code not in {"DISCOVERY_INCOMPLETE","STALE_INVENTORY"}:
                raise ValueError("invalid discovery retry state")
        else:
            if self.failure_code is None or present != tuple(i < present.count(True) for i in range(5)):
                raise ValueError("terminal failure requires contiguous history")
        if (self.plan is None) != (self.summary is None):
            raise ValueError("plan and summary must coexist")
        if parse_time(self.updated_at) < parse_time(self.request.received_at):
            raise ValueError("inverted workflow time")
        for obj in (self.request,self.inventory,self.desired_state,self.module_selection,self.plan,self.summary):
            if obj is not None and (obj.scope,obj.request_id,obj.trace_id) != (self.scope,self.request_id,self.trace_id):
                raise ValueError("correlation mismatch")
        inv, desired, selection, plan, summary = self.inventory,self.desired_state,self.module_selection,self.plan,self.summary
        if inv and (parse_time(inv.captured_at) < parse_time(self.request.received_at) or
                    parse_time(inv.completed_at) > parse_time(self.updated_at)):
            raise ValueError("inventory time mismatch")
        if inv and self.status not in {"NEEDS_DISCOVERY","FAILED","REJECTED"} and inv.completeness != "COMPLETE":
            raise ValueError("incomplete inventory")
        if desired and (not inv or desired.inventory_id != inv.inventory_id or
             desired.inventory_sha256 != digest(inv) or desired.request_sha256 != digest(self.request) or
             desired.parameters != self.request.parameters):
            raise ValueError("desired state mismatch")
        if selection:
            if not desired or selection.desired_state_sha256 != digest(desired):
                raise ValueError("module selection mismatch")
            d,p = desired.design,selection.parameters
            if (p.requested,p.vpc_id,p.subnet_id,p.security_group_id,p.ami_id) != (
                desired.parameters,d.vpc_id,d.subnet_id,d.security_group_id,d.ami_id):
                raise ValueError("changed selected parameters")
        if plan and (not selection or not summary or
           plan.module_selection_sha256 != digest(selection) or plan.config_sha256 != self.config_sha256 or
           plan.summary_sha256 != digest(summary) or plan.plan_id != summary.plan_id or
           parse_time(plan.created_at) < parse_time(inv.completed_at) or
           parse_time(plan.created_at) > parse_time(self.updated_at)):
            raise ValueError("plan mismatch")
        return self
