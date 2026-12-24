"""Trusted binding functions. No network clients, shell, Terraform or LLM calls."""
from datetime import datetime
from typing import Annotated
from pydantic import Field, model_validator
from core.correlation import new_id
from core.contract_io import ContractRejected, digest, parse_contract
from schemas.common import (Contract, Scope, VpcId, SubnetId, GroupId, AmiId,
                            Commit, Digest, AccountId, stamp, parse_time)
from schemas.request import IntentProposal, InfrastructureRequest
from schemas.inventory import InventorySnapshot, Vpc, Subnet, SecurityGroup, Image
from schemas.desired_state import EC2Design, DesiredState
from schemas.module_selection import ModuleSelection, EC2ModuleParameters
from schemas.plan import PlanSummary

class ApprovedTarget(Contract):
    """Trusted operator input; never deserialize this from an agent response."""
    scope: Scope
    workload_vpc_id: VpcId
    subnet_ids: Annotated[tuple[SubnetId, ...], Field(min_length=1, max_length=8)]
    security_group_ids: Annotated[tuple[GroupId, ...], Field(min_length=1, max_length=8)]
    ami_ids: Annotated[tuple[AmiId, ...], Field(min_length=1, max_length=8)]
    ami_owner_id: AccountId

    @model_validator(mode="after")
    def unique(self):
        if any(len(items) != len(set(items)) for items in
               (self.subnet_ids, self.security_group_ids, self.ami_ids)):
            raise ValueError("duplicate approved reference")
        return self

class CatalogPin(Contract):
    """Synthetic pin until the actual reviewed catalog exists in Gate 08."""
    revision: Commit
    catalog_sha256: Digest
    module_sha256: Digest

def bind_request(raw: bytes, *, trusted_scope: Scope, authenticated_requester: str,
                 now: datetime) -> InfrastructureRequest:
    proposal = parse_contract(IntentProposal, raw)
    return InfrastructureRequest(schema_version="1.0", request_id=new_id("req"),
        trace_id=new_id("trace"), scope=trusted_scope, requester_ref=authenticated_requester,
        received_at=stamp(now), resource_type=proposal.resource_type,
        parameters=proposal.parameters)

def assert_correlation(request, other):
    if (other.request_id, other.trace_id, other.scope) != (
        request.request_id, request.trace_id, request.scope):
        raise ContractRejected("CORRELATION_MISMATCH")

def assert_inventory(request: InfrastructureRequest, inventory: InventorySnapshot,
                     *, now: datetime, target: ApprovedTarget):
    request = InfrastructureRequest.model_validate(request)
    inventory = InventorySnapshot.model_validate(inventory)
    target = ApprovedTarget.model_validate(target)
    if request.scope != target.scope:
        raise ContractRejected("SCOPE_MISMATCH")
    assert_correlation(request, inventory)
    if inventory.completeness != "COMPLETE":
        raise ContractRejected("NEEDS_DISCOVERY")
    clock = parse_time(stamp(now))
    start, end = parse_time(inventory.captured_at), parse_time(inventory.completed_at)
    if (start < parse_time(request.received_at) or end > clock or
        (clock-start).total_seconds() > 300 or (end-start).total_seconds() > 120):
        raise ContractRejected("NEEDS_DISCOVERY")

def assert_design(request, inventory, design, *, target, now):
    design = EC2Design.model_validate(design)
    assert_inventory(request, inventory, target=target, now=now)
    if (design.vpc_id != target.workload_vpc_id or
        design.subnet_id not in target.subnet_ids or
        design.security_group_id not in target.security_group_ids or
        design.ami_id not in target.ami_ids):
        raise ContractRejected("UNAPPROVED_REFERENCE")
    nodes = {r.resource_id: r for r in inventory.resources}
    vpc, subnet, sg, ami = (nodes.get(r) for r in
        (design.vpc_id, design.subnet_id, design.security_group_id, design.ami_id))
    if not (isinstance(vpc, Vpc) and isinstance(subnet, Subnet) and
            isinstance(sg, SecurityGroup) and isinstance(ami, Image)):
        raise ContractRejected("UNKNOWN_REFERENCE")
    if (subnet.vpc_id != design.vpc_id or sg.vpc_id != design.vpc_id or
        subnet.route_class != "PRIVATE" or subnet.map_public_ip_on_launch or
        sg.ingress_class != "NONE" or ami.state != "available" or
        ami.architecture != "x86_64" or ami.operating_system != request.parameters.operating_system or
        ami.owner_id != target.ami_owner_id):
        raise ContractRejected("UNSAFE_REFERENCE")

def bind_design(raw: bytes, *, request: InfrastructureRequest, inventory: InventorySnapshot,
                target: ApprovedTarget, now: datetime) -> DesiredState:
    proposal = parse_contract(EC2Design, raw)
    assert_design(request, inventory, proposal, target=target, now=now)
    return DesiredState(schema_version="1.0", request_id=request.request_id,
        trace_id=request.trace_id, scope=request.scope, inventory_id=inventory.inventory_id,
        inventory_sha256=digest(inventory), request_sha256=digest(request),
        design=proposal, parameters=request.parameters)

def select_module(desired: DesiredState, *, pin: CatalogPin) -> ModuleSelection:
    """Pure deterministic construction; no path/URL lookup or source verification."""
    desired = DesiredState.model_validate(desired)
    pin = CatalogPin.model_validate(pin)
    d = desired.design
    return ModuleSelection(schema_version="1.0", request_id=desired.request_id,
        trace_id=desired.trace_id, scope=desired.scope, module_id=d.module_id,
        module_version="0.1.0", catalog_revision=pin.revision,
        catalog_sha256=pin.catalog_sha256, module_sha256=pin.module_sha256,
        desired_state_sha256=digest(desired), parameters=EC2ModuleParameters(
        requested=desired.parameters, vpc_id=d.vpc_id, subnet_id=d.subnet_id,
        security_group_id=d.security_group_id, ami_id=d.ami_id))

def assert_create_only(summary: PlanSummary):
    # Gate 05 reference fixture is exactly one new private EC2; other summaries
    # can be represented but are not accepted by this initial workflow.
    if len(summary.changes) != 1 or summary.changes[0].resource_type != "aws_instance" or summary.changes[0].action != "create":
        raise ContractRejected("UNSUPPORTED_PLAN")
