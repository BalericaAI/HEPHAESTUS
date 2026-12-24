"""Correlated event metadata. Digests do not imply independently trusted evidence."""
from typing import Literal
from pydantic import model_validator
from schemas.common import Correlated, Digest, EventId, Timestamp, PlanId

class EvidenceEvent(Correlated):
    event_id: EventId
    occurred_at: Timestamp
    producer: Literal["request_handler", "discovery", "architecture", "catalog", "planner", "workflow"]
    event_type: Literal["intent_validated", "inventory_captured", "design_proposed",
                        "module_selected", "plan_validated", "awaiting_approval", "rejected", "failed"]
    outcome: Literal["SUCCESS", "FAILURE"]
    subject_sha256: Digest
    plan_id: PlanId | None
    integrity: Literal["LOCAL_UNVERIFIED"]

    @model_validator(mode="after")
    def coherent_event(self):
        producers = {
            "intent_validated": "request_handler", "inventory_captured": "discovery",
            "design_proposed": "architecture", "module_selected": "catalog",
            "plan_validated": "planner", "awaiting_approval": "workflow",
            "rejected": "workflow", "failed": "workflow",
        }
        if self.producer != producers[self.event_type]:
            raise ValueError("producer/event mismatch")
        # A partial inventory capture may report FAILURE, and remains unusable.
        if self.event_type in {"rejected", "failed"} and self.outcome != "FAILURE":
            raise ValueError("failure event cannot indicate success")
        if self.event_type not in {"inventory_captured", "rejected", "failed"} and self.outcome != "SUCCESS":
            raise ValueError("stage completion requires success")
        if self.event_type in {"plan_validated", "awaiting_approval"} and self.plan_id is None:
            raise ValueError("plan correlation required")
        if self.event_type in {"intent_validated", "inventory_captured", "design_proposed", "module_selected"} and self.plan_id is not None:
            raise ValueError("premature plan correlation")
        return self
