"""The untrusted intent proposal cannot choose identity or target scope."""
from typing import Annotated, Literal
from pydantic import Field, model_validator
from schemas.common import Contract, Correlated, Envelope, Name, Reference, Timestamp

class PrivateEC2Parameters(Contract):
    name: Name
    instance_type: Literal["t3.micro", "t3.small", "t3.medium"]
    operating_system: Literal["ubuntu-24.04"]
    subnet_type: Literal["private"]
    public_ip: Annotated[bool, Field(json_schema_extra={"const": False})]
    ebs_encrypted: Annotated[bool, Field(json_schema_extra={"const": True})]
    ebs_size_gb: Annotated[int, Field(ge=20, le=50)]
    imds_tokens: Literal["required"]
    monitoring: Annotated[bool, Field(json_schema_extra={"const": True})]

    @model_validator(mode="after")
    def safe_defaults(self):
        if self.public_ip or not self.ebs_encrypted or not self.monitoring:
            raise ValueError("private, encrypted and monitoring required")
        return self

class IntentProposal(Envelope):
    resource_type: Literal["ec2"]
    parameters: PrivateEC2Parameters

class InfrastructureRequest(Correlated):
    requester_ref: Reference
    received_at: Timestamp
    resource_type: Literal["ec2"]
    parameters: PrivateEC2Parameters
