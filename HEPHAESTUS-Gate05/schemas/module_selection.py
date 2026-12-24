from typing import Literal
from schemas.common import Correlated, Contract, Commit, Digest, VpcId, SubnetId, GroupId, AmiId
from schemas.request import PrivateEC2Parameters

class EC2ModuleParameters(Contract):
    requested: PrivateEC2Parameters
    vpc_id: VpcId
    subnet_id: SubnetId
    security_group_id: GroupId
    ami_id: AmiId

class ModuleSelection(Correlated):
    module_id: Literal["aws.ec2.private"]
    module_version: Literal["0.1.0"]
    catalog_revision: Commit
    catalog_sha256: Digest
    module_sha256: Digest
    desired_state_sha256: Digest
    parameters: EC2ModuleParameters
