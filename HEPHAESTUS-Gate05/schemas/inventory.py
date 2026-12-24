"""Small, normalized inventory graph. Raw AWS responses and tags stay out."""
from typing import Annotated, Literal
from pydantic import Field, model_validator
from schemas.common import (Contract, Correlated, VpcId, SubnetId, GroupId,
    AmiId, InstanceId, VolumeId, RouteTableId, ResourceId, InventoryId,
    Reference, Timestamp, parse_time)

class Vpc(Contract):
    kind: Literal["vpc"]
    resource_id: VpcId

class Subnet(Contract):
    kind: Literal["subnet"]
    resource_id: SubnetId
    vpc_id: VpcId
    az: Reference
    route_class: Literal["PRIVATE", "PUBLIC", "UNKNOWN"]
    map_public_ip_on_launch: bool

class SecurityGroup(Contract):
    kind: Literal["security_group"]
    resource_id: GroupId
    vpc_id: VpcId
    ingress_class: Literal["NONE", "RESTRICTED", "PUBLIC", "UNKNOWN"]

class Image(Contract):
    kind: Literal["ami"]
    resource_id: AmiId
    owner_id: Annotated[str, Field(pattern=r"^[0-9]{12}$")]
    architecture: Literal["x86_64", "arm64", "other"]
    operating_system: Literal["ubuntu-24.04", "other", "unknown"]
    state: Literal["available", "pending", "other"]

class Instance(Contract):
    kind: Literal["ec2"]
    resource_id: InstanceId
    subnet_id: SubnetId
    group_ids: Annotated[tuple[GroupId, ...], Field(min_length=1, max_length=16)]
    state: Literal["pending", "running", "stopping", "stopped", "shutting-down", "terminated", "unknown"]

class Volume(Contract):
    kind: Literal["ebs"]
    resource_id: VolumeId
    instance_id: InstanceId | None
    encrypted: bool
    size_gb: Annotated[int, Field(ge=1, le=65536)]

class RouteTable(Contract):
    kind: Literal["route_table"]
    resource_id: RouteTableId
    vpc_id: VpcId

Record = Annotated[Vpc | Subnet | SecurityGroup | Image | Instance | Volume | RouteTable,
                   Field(discriminator="kind")]

class Edge(Contract):
    source: ResourceId
    target: ResourceId
    relation: Literal["IN_VPC", "IN_SUBNET", "USES_SECURITY_GROUP", "ATTACHED_TO"]

class DiscoveryError(Contract):
    operation: Literal["describe_vpcs", "describe_subnets", "describe_security_groups",
                       "describe_images", "describe_instances", "describe_volumes",
                       "describe_route_tables"]
    code: Literal["ACCESS_DENIED", "THROTTLED", "TIMEOUT", "PAGINATION_LIMIT", "UNEXPECTED"]

class InventorySnapshot(Correlated):
    inventory_id: InventoryId
    captured_at: Timestamp
    completed_at: Timestamp
    completeness: Literal["COMPLETE", "PARTIAL", "FAILED"]
    resources: Annotated[tuple[Record, ...], Field(max_length=512)]
    edges: Annotated[tuple[Edge, ...], Field(max_length=1536)]
    errors: Annotated[tuple[DiscoveryError, ...], Field(max_length=32)]

    @model_validator(mode="after")
    def graph(self):
        if parse_time(self.completed_at) < parse_time(self.captured_at):
            raise ValueError("inverted capture interval")
        if (self.completeness == "COMPLETE") != (not self.errors):
            raise ValueError("completeness and error disagreement")
        if self.completeness == "FAILED" and (self.resources or self.edges):
            raise ValueError("failed inventory must not contain usable records")
        nodes = {r.resource_id: r for r in self.resources}
        if len(nodes) != len(self.resources):
            raise ValueError("duplicate resource")
        expected = set()
        def add(src, target, relation, kind):
            if target not in nodes:
                if self.completeness == "COMPLETE":
                    raise ValueError("unresolved resource reference")
                return
            if nodes[target].kind != kind:
                raise ValueError("incorrect reference kind")
            expected.add((src, target, relation))
        for r in self.resources:
            if isinstance(r, (Subnet, SecurityGroup, RouteTable)):
                add(r.resource_id, r.vpc_id, "IN_VPC", "vpc")
            elif isinstance(r, Instance):
                add(r.resource_id, r.subnet_id, "IN_SUBNET", "subnet")
                if len(set(r.group_ids)) != len(r.group_ids):
                    raise ValueError("duplicate group ID")
                for sg in r.group_ids:
                    add(r.resource_id, sg, "USES_SECURITY_GROUP", "security_group")
                    if r.subnet_id in nodes and sg in nodes:
                        if nodes[r.subnet_id].vpc_id != nodes[sg].vpc_id:
                            raise ValueError("instance group/subnet VPC mismatch")
            elif isinstance(r, Volume) and r.instance_id is not None:
                add(r.resource_id, r.instance_id, "ATTACHED_TO", "ec2")
        actual = {(e.source,e.target,e.relation) for e in self.edges}
        if len(actual) != len(self.edges) or actual != expected:
            raise ValueError("duplicate, missing or invalid relationship")
        return self
