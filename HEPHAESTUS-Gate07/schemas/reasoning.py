"""Only model-facing wire decisions. No authority, IDs or tools."""
from typing import Annotated, Literal
from pydantic import StringConstraints, model_validator
from schemas.common import Envelope
from schemas.request import IntentProposal

class IntentDecision(Envelope):
    status: Literal["PROPOSED","CLARIFICATION_REQUIRED","UNSUPPORTED"]
    proposal: IntentProposal | None
    reason_code: Literal["MATCHED_REQUEST","AMBIGUOUS","OUT_OF_SCOPE"]

    @model_validator(mode="after")
    def coherent(self):
        expected={"PROPOSED":"MATCHED_REQUEST","CLARIFICATION_REQUIRED":"AMBIGUOUS",
                  "UNSUPPORTED":"OUT_OF_SCOPE"}
        if self.reason_code!=expected[self.status] or (self.proposal is not None)!=(self.status=="PROPOSED"):
            raise ValueError("decision inconsistent")
        return self

SubnetAlias=Annotated[str,StringConstraints(pattern=r"^subnet-[1-8]$")]
GroupAlias=Annotated[str,StringConstraints(pattern=r"^group-[1-8]$")]
ImageAlias=Annotated[str,StringConstraints(pattern=r"^image-[1-8]$")]

class ArchitectureChoice(Envelope):
    subnet_ref: SubnetAlias
    group_ref: GroupAlias
    image_ref: ImageAlias
    rationale_code: Literal["LOWEST_OBSERVED_INSTANCE_COUNT"]
