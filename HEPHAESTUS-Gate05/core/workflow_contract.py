"""Deterministic transition guard for future LangGraph nodes; no workflow engine."""
from datetime import datetime
from core.contract_io import ContractRejected
from core.request_boundary import (ApprovedTarget, CatalogPin, assert_inventory,
                                   assert_design, select_module, assert_create_only)
from schemas.common import parse_time, stamp
from schemas.workflow_state import WorkflowState

NEXT = {
    "INTENT_VALIDATED": {"NEEDS_DISCOVERY", "DISCOVERED", "REJECTED", "FAILED"},
    "NEEDS_DISCOVERY": {"DISCOVERED", "REJECTED", "FAILED"},
    "DISCOVERED": {"DESIGN_PROPOSED", "FAILED", "REJECTED"},
    "DESIGN_PROPOSED": {"MODULE_SELECTED", "FAILED", "REJECTED"},
    "MODULE_SELECTED": {"CONFIG_GENERATED", "FAILED", "REJECTED"},
    "CONFIG_GENERATED": {"PLAN_VALIDATED", "FAILED", "REJECTED"},
    "PLAN_VALIDATED": {"AWAITING_APPROVAL", "FAILED", "REJECTED"},
    "AWAITING_APPROVAL": set(), "FAILED": set(), "REJECTED": set(),
}
HISTORY = ("request","inventory","desired_state","module_selection","config_sha256","plan","summary")

def advance(previous: WorkflowState, candidate: WorkflowState, *,
            target: ApprovedTarget, pin: CatalogPin, now: datetime) -> WorkflowState:
    prev = WorkflowState.model_validate(previous, strict=True)
    nxt = WorkflowState.model_validate(candidate, strict=True)
    target = ApprovedTarget.model_validate(target)
    pin = CatalogPin.model_validate(pin)
    clock = parse_time(stamp(now))
    if nxt.status not in NEXT[prev.status]:
        raise ContractRejected("INVALID_TRANSITION")
    if nxt.scope != target.scope or prev.scope != target.scope:
        raise ContractRejected("SCOPE_MISMATCH")
    if parse_time(nxt.updated_at) != clock or parse_time(prev.updated_at) > clock:
        raise ContractRejected("TIME_MISMATCH")
    for field in HISTORY:
        old, new = getattr(prev,field),getattr(nxt,field)
        if field == "inventory" and prev.status == "NEEDS_DISCOVERY" and nxt.status == "DISCOVERED":
            continue
        if old is not None and old != new:
            raise ContractRejected("HISTORY_CHANGED")
        if nxt.status in {"REJECTED","FAILED"} and old != new:
            raise ContractRejected("HISTORY_CHANGED")
    if nxt.status in {"REJECTED","FAILED","NEEDS_DISCOVERY"}:
        return nxt
    if nxt.inventory:
        assert_inventory(nxt.request,nxt.inventory,target=target,now=now)
    if nxt.desired_state:
        assert_design(nxt.request,nxt.inventory,nxt.desired_state.design,target=target,now=now)
    if nxt.module_selection and nxt.module_selection != select_module(nxt.desired_state,pin=pin):
        raise ContractRejected("CATALOG_MISMATCH")
    if nxt.summary:
        assert_create_only(nxt.summary)
    return nxt
