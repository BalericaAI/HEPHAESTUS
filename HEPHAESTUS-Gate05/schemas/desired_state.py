"""Proposal and bound desired state are deliberately distinct."""
from typing import Literal
from schemas.common import (Correlated, Envelope, InventoryId, Digest, Text,
                            VpcId, SubnetId, GroupId, AmiId)
from schemas.request import PrivateEC2Parameters

class EC2Design(Envelope):
    module_id: Literal["aws.ec2.private"]
    vpc_id: VpcId
    subnet_id: SubnetId
    security_group_id: GroupId
    ami_id: AmiId
    rationale: Text

class DesiredState(Correlated):
    inventory_id: InventoryId
    inventory_sha256: Digest
    request_sha256: Digest
    design: EC2Design
    parameters: PrivateEC2Parameters
