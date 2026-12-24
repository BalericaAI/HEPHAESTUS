"""Read-only, bounded EC2 observation. No untrusted input selects SDK operations."""
from datetime import datetime, timezone
from ipaddress import ip_network
import time
from typing import NamedTuple
from botocore.exceptions import ClientError, ConnectTimeoutError, ReadTimeoutError, EndpointConnectionError
from pydantic import ValidationError
from core.correlation import new_id
from core.request_boundary import ApprovedTarget
from schemas.common import stamp, parse_time
from schemas.request import InfrastructureRequest
from schemas.inventory import (InventorySnapshot, DiscoveryError, Vpc, Subnet,
    SecurityGroup, Image, Instance, Volume, RouteTable, Edge)

# Limits are code-owned. No user/model override.
PAGE_SIZE = 100
PAGE_CAP = 12
CALL_CAP = 48
RECORD_CAP = 512
EDGE_CAP = 1536
DEADLINE_SECONDS = 90
CANONICAL_OWNER = "099720109477"
OPS = (
    "describe_vpcs", "describe_subnets", "describe_route_tables",
    "describe_security_groups", "describe_instances", "describe_volumes", "describe_images",
)
KEYS = dict(zip(OPS, ("Vpcs","Subnets","RouteTables","SecurityGroups",
                      "Reservations","Volumes","Images")))

class Abort(Exception):
    def __init__(self, op, code):
        self.op, self.code = op, code
        super().__init__(code)

class Result(NamedTuple):
    snapshot: InventorySnapshot
    coverage: dict
    calls: int
    eligible: bool

def fail_if(condition, op, code="UNEXPECTED"):
    if condition:
        raise Abort(op,code)

def error_code(exc):
    if isinstance(exc, ClientError):
        code=exc.response.get("Error",{}).get("Code","")
        if code in {"UnauthorizedOperation","AccessDenied","AccessDeniedException","AuthFailure",
                    "UnrecognizedClientException","ExpiredToken","ExpiredTokenException"}:
            return "ACCESS_DENIED"
        if code in {"RequestLimitExceeded","Throttling","ThrottlingException","TooManyRequestsException",
                    "RequestThrottled","RequestThrottledException","SlowDown"}:
            return "THROTTLED"
    if isinstance(exc,(TimeoutError,ConnectTimeoutError,ReadTimeoutError,EndpointConnectionError)):
        return "TIMEOUT"
    return "UNEXPECTED"

class Reader:
    def __init__(self, ec2, monotonic=time.monotonic):
        self.ec2=ec2
        self.monotonic=monotonic
        self.start=monotonic()
        self.calls=0
        self.coverage={op:{"status":"NOT_RUN","pages":0,"items":0} for op in OPS}

    def check_time(self, op):
        fail_if(self.monotonic()-self.start >= DEADLINE_SECONDS,op,"TIMEOUT")

    def pages(self, op, filters, **extra):
        # Only the fixed methods below are callable by this collector.
        fail_if(op not in OPS,op)
        status=self.coverage[op]
        status["status"]="IN_PROGRESS"
        token=None; seen=set(); items=[]
        while True:
            self.check_time(op)
            fail_if(status["pages"]>=PAGE_CAP or self.calls>=CALL_CAP,op,"PAGINATION_LIMIT")
            args={"Filters":filters,"MaxResults":PAGE_SIZE,**extra}
            if token is not None:args["NextToken"]=token
            self.calls+=1
            try:
                response=getattr(self.ec2,op)(**args)
            except Exception as exc:
                raise Abort(op,error_code(exc)) from None
            self.check_time(op)
            page=response.get(KEYS[op])
            fail_if(not isinstance(page,list),op)
            status["pages"]+=1
            status["items"]+=len(page)
            items.extend(page)
            fail_if(len(items)>RECORD_CAP,op,"PAGINATION_LIMIT")
            token=response.get("NextToken")
            if token is None or token=="":break
            fail_if(not isinstance(token,str) or len(token)>8192 or token in seen,op,"PAGINATION_LIMIT")
            seen.add(token)
        status["status"]="COMPLETE"
        return items

def filt(name, values):
    return {"Name":name,"Values":list(values)}

def unique(items,key,op):
    ids=[x[key] for x in items]
    fail_if(len(ids)!=len(set(ids)),op)
    return {x[key]:x for x in items}

def owned(rows,scope,op,*,vpc=None):
    for row in rows:
        fail_if(row.get("OwnerId")!=scope.account_id or
                (vpc is not None and row.get("VpcId")!=vpc),op)

def effective_routes(subnet,tables):
    """Explicit association wins; fallback to exactly one associated main table."""
    explicit=[]; main=[]
    for table in tables:
        for assoc in table["Associations"]:
            if assoc.get("SubnetId")==subnet:
                explicit.append((table,assoc))
            if assoc.get("Main") is True:
                main.append((table,assoc))
    selected=explicit or main
    if len(selected)!=1:return None
    table,assoc=selected[0]
    if assoc.get("AssociationState",{}).get("State")!="associated":return None
    return table

def route_class(table, primary_cidr):
    """Lab definition: PRIVATE only for active local-only routes, not general reachability."""
    if table is None or table.get("PropagatingVgws"):return "UNKNOWN"
    routes=table.get("Routes")
    if not isinstance(routes,list) or not routes:return "UNKNOWN"
    if any(r.get("State")=="active" and str(r.get("GatewayId","")).startswith("igw-") for r in routes):
        return "PUBLIC"
    local_primary=False
    for route in routes:
        if route.get("State")!="active" or route.get("GatewayId")!="local":
            return "UNKNOWN"
        # An unexpected alternate target or prefix-list destination is not local-only evidence.
        if any(route.get(k) for k in ("NatGatewayId","TransitGatewayId","NetworkInterfaceId",
             "InstanceId","VpcPeeringConnectionId","EgressOnlyInternetGatewayId","LocalGatewayId",
             "CarrierGatewayId","CoreNetworkArn","VpcEndpointId","DestinationPrefixListId")):
            return "UNKNOWN"
        destinations=[route[k] for k in ("DestinationCidrBlock","DestinationIpv6CidrBlock") if k in route]
        try:
            if len(destinations)!=1:return "UNKNOWN"
            cidr=ip_network(destinations[0],strict=True)
            if str(cidr)==primary_cidr:local_primary=True
        except (ValueError,TypeError):return "UNKNOWN"
    return "PRIVATE" if local_primary else "UNKNOWN"

def ingress_class(permissions):
    if not isinstance(permissions,list):return "UNKNOWN"
    if not permissions:return "NONE"
    unknown=False
    for rule in permissions:
        known=False
        for field,key,version in (("IpRanges","CidrIp",4),("Ipv6Ranges","CidrIpv6",6)):
            for item in rule.get(field,[]):
                try:
                    network=ip_network(item[key],strict=True)
                    if network.version!=version:unknown=True
                    elif network.prefixlen==0:return "PUBLIC"
                    else:known=True
                except (KeyError,TypeError,ValueError):unknown=True
        for g in rule.get("UserIdGroupPairs",[]):
            if g.get("GroupId"):known=True
            else:unknown=True
        if rule.get("PrefixListIds") or not known:unknown=True
    return "UNKNOWN" if unknown else "RESTRICTED"

def edges_for(records):
    edges=[]
    def edge(source,target,relation):
        edges.append(Edge(source=source,target=target,relation=relation))
    for r in records:
        if isinstance(r,(Subnet,SecurityGroup,RouteTable)):
            edge(r.resource_id,r.vpc_id,"IN_VPC")
        elif isinstance(r,Instance):
            edge(r.resource_id,r.subnet_id,"IN_SUBNET")
            for group in r.group_ids:edge(r.resource_id,group,"USES_SECURITY_GROUP")
        elif isinstance(r,Volume) and r.instance_id:
            edge(r.resource_id,r.instance_id,"ATTACHED_TO")
    return tuple(sorted(edges,key=lambda x:(x.source,x.relation,x.target)))

def collect(ec2, request: InfrastructureRequest, target: ApprovedTarget, *,
            now=lambda:datetime.now(timezone.utc), monotonic=time.monotonic):
    request=InfrastructureRequest.model_validate(request)
    target=ApprovedTarget.model_validate(target)
    if request.scope!=target.scope or target.ami_owner_id!=CANONICAL_OWNER:
        raise ValueError("trusted scope or AMI owner mismatch")
    if getattr(getattr(ec2,"meta",None),"region_name",None)!=target.scope.region:
        raise ValueError("unexpected EC2 region")
    captured=stamp(now())
    if parse_time(captured)<parse_time(request.received_at):
        raise ValueError("request clock mismatch")
    reader=Reader(ec2,monotonic); op=OPS[0]; records=[]; edges=(); errors=()
    vpc=target.workload_vpc_id; scope=target.scope
    def add(record):
        records.append(record)
        fail_if(len(records)>RECORD_CAP,op,"PAGINATION_LIMIT")
    try:
        rows=reader.pages(op,[filt("vpc-id",[vpc])])
        owned(rows,scope,op)
        fail_if(len(rows)!=1 or rows[0]["VpcId"]!=vpc or rows[0]["State"]!="available",op)
        # Extra defense for original Gate 02 target, never management 10.40/16.
        fail_if(rows[0]["CidrBlock"]!="10.50.0.0/16",op)
        primary=rows[0]["CidrBlock"]; add(Vpc(kind="vpc",resource_id=vpc))
        op="describe_subnets"
        rows=reader.pages(op,[filt("vpc-id",[vpc])])
        owned(rows,scope,op,vpc=vpc); subnets=unique(rows,"SubnetId",op)
        fail_if(not set(target.subnet_ids)<=set(subnets),op)
        op="describe_route_tables"
        tables=reader.pages(op,[filt("vpc-id",[vpc])])
        owned(tables,scope,op,vpc=vpc); unique(tables,"RouteTableId",op)
        for r in tables:add(RouteTable(kind="route_table",resource_id=r["RouteTableId"],vpc_id=vpc))
        for s in subnets.values():
            rc=route_class(effective_routes(s["SubnetId"],tables),primary)
            if (s.get("State")!="available" or s.get("AssignIpv6AddressOnCreation") is not False
                or s.get("Ipv6CidrBlockAssociationSet") or s.get("Ipv6Native") is True):
                rc="UNKNOWN"
            add(Subnet(kind="subnet",resource_id=s["SubnetId"],vpc_id=vpc,
                       az=s["AvailabilityZone"],route_class=rc,
                       map_public_ip_on_launch=s["MapPublicIpOnLaunch"]))
        op="describe_security_groups"
        rows=reader.pages(op,[filt("vpc-id",[vpc])])
        owned(rows,scope,op,vpc=vpc); groups=unique(rows,"GroupId",op)
        fail_if(not set(target.security_group_ids)<=set(groups),op)
        for g in groups.values():
            add(SecurityGroup(kind="security_group",resource_id=g["GroupId"],vpc_id=vpc,
                              ingress_class=ingress_class(g.get("IpPermissions"))))
        op="describe_instances"
        reservations=reader.pages(op,[filt("vpc-id",[vpc]),
            filt("instance-state-name",["pending","running","stopping","stopped","shutting-down"])])
        owned(reservations,scope,op)
        instances=unique([i for r in reservations for i in r["Instances"]],"InstanceId",op)
        fail_if(len(instances)>RECORD_CAP,op,"PAGINATION_LIMIT")
        # Mapping is checked against DescribeVolumes, not inferred from tags.
        expected={}
        for i in instances.values():
            iid=i["InstanceId"]
            fail_if(i["VpcId"]!=vpc or i["SubnetId"] not in subnets,op)
            fail_if(i["State"]["Name"] not in {"pending","running","stopping","stopped","shutting-down"},op)
            group_ids=tuple(sorted(g["GroupId"] for g in i["SecurityGroups"]))
            fail_if(not set(group_ids)<=set(groups),op)
            # Initial graph models a single subnet. Reject multi-interface instances rather
            # than silently misrepresenting their topology.
            interfaces=i["NetworkInterfaces"]
            fail_if(len(interfaces)!=1 or interfaces[0]["VpcId"]!=vpc or
                    interfaces[0]["SubnetId"]!=i["SubnetId"] or
                    sorted(g["GroupId"] for g in interfaces[0]["Groups"])!=list(group_ids),op)
            add(Instance(kind="ec2",resource_id=iid,subnet_id=i["SubnetId"],
                group_ids=group_ids,state=i["State"]["Name"]))
            for mapping in i["BlockDeviceMappings"]:
                vol=mapping["Ebs"]["VolumeId"]
                fail_if(vol in expected,op)
                expected[vol]=iid
        op="describe_volumes"
        volumes=[]
        ids=sorted(instances)
        # No unfiltered DescribeVolumes; unattached volumes cannot be attributed to VPC.
        if not ids:
            reader.coverage[op]["status"]="SKIPPED_NO_INSTANCES"
        for pos in range(0,len(ids),50):
            volumes.extend(reader.pages(op,[filt("attachment.instance-id",ids[pos:pos+50])]))
            fail_if(len(volumes)>RECORD_CAP,op,"PAGINATION_LIMIT")
        volume_map=unique(volumes,"VolumeId",op)
        fail_if(set(volume_map)!=set(expected),op)
        for vol in volumes:
            att=vol["Attachments"]
            fail_if(vol.get("MultiAttachEnabled") is True or len(att)!=1 or
                att[0].get("State")!="attached" or att[0].get("InstanceId")!=expected[vol["VolumeId"]],op)
            add(Volume(kind="ebs",resource_id=vol["VolumeId"],instance_id=att[0]["InstanceId"],
                       encrypted=vol["Encrypted"],size_gb=vol["Size"]))
        op="describe_images"
        images=reader.pages(op,[filt("image-id",target.ami_ids)],Owners=[target.ami_owner_id])
        image_map=unique(images,"ImageId",op)
        fail_if(set(image_map)!=set(target.ami_ids),op)
        for img in images:
            fail_if(img["OwnerId"]!=target.ami_owner_id,op)
            architecture=img["Architecture"] if img["Architecture"] in {"x86_64","arm64"} else "other"
            os_family="ubuntu-24.04" if (
                "ubuntu-noble-24.04-amd64-server-" in img.get("Name","") and
                img.get("RootDeviceType")=="ebs" and img.get("VirtualizationType")=="hvm") else "unknown"
            state=img["State"] if img["State"] in {"available","pending"} and img.get("ImageAllowed") is not False else "other"
            add(Image(kind="ami",resource_id=img["ImageId"],owner_id=img["OwnerId"],
                      architecture=architecture,operating_system=os_family,state=state))
        reader.check_time(op)
        records=tuple(sorted(records,key=lambda r:(r.kind,r.resource_id)))
        edges=edges_for(records)
        fail_if(len(edges)>EDGE_CAP,op,"PAGINATION_LIMIT")
        completed=stamp(now())
        fail_if((parse_time(completed)-parse_time(captured)).total_seconds()>120 or
                parse_time(completed)<parse_time(captured),op,"TIMEOUT")
        snap=InventorySnapshot(schema_version="1.0",request_id=request.request_id,trace_id=request.trace_id,
            scope=scope,inventory_id=new_id("inv"),captured_at=captured,completed_at=completed,
            completeness="COMPLETE",resources=records,edges=edges,errors=())
    except (Abort,ValidationError,KeyError,TypeError,ValueError,AttributeError,IndexError) as exc:
        if isinstance(exc,Abort):op,code=exc.op,exc.code
        else:code="UNEXPECTED"
        reader.coverage[op]["status"]="FAILED"
        errors=(DiscoveryError(operation=op,code=code),)
        completed=stamp(now())
        if parse_time(completed)<parse_time(captured):completed=captured
        # Preserve coverage diagnostics only. No partial resource observations
        # are eligible for downstream design.
        partial=any(x["status"]=="COMPLETE" for x in reader.coverage.values())
        snap=InventorySnapshot(schema_version="1.0",request_id=request.request_id,trace_id=request.trace_id,
            scope=scope,inventory_id=new_id("inv"),captured_at=captured,completed_at=completed,
            completeness="PARTIAL" if partial else "FAILED",resources=(),edges=(),errors=errors)
    eligible=False
    if snap.completeness=="COMPLETE":
        nodes={r.resource_id:r for r in snap.resources}
        eligible=any(nodes[k].route_class=="PRIVATE" and not nodes[k].map_public_ip_on_launch
                     for k in target.subnet_ids) and any(nodes[k].ingress_class=="NONE"
                     for k in target.security_group_ids) and any(nodes[k].state=="available" and
                     nodes[k].architecture=="x86_64" and nodes[k].operating_system=="ubuntu-24.04"
                     for k in target.ami_ids)
    return Result(snap,reader.coverage,reader.calls,eligible)
