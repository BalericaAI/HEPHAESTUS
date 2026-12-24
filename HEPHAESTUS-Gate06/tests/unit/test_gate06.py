"""Offline only: synthetic SDK responses and real Botocore Stubber shape checks."""
import copy
import json
import tempfile
import unittest
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch,MagicMock
import boto3
from botocore.stub import Stubber
from botocore.exceptions import ClientError, ReadTimeoutError
from core.contract_io import canonical_bytes,parse_contract,digest
from core.request_boundary import ApprovedTarget,bind_request,assert_inventory
from schemas.common import Scope
from schemas.inventory import InventorySnapshot
from agents.discovery_agent import FIXED_INTENT,load_target
from tools.aws import discovery as d
from scripts.operations.rotate_gate06_release import rotation_config
import gate03_policy as policy

A="111111111111"; R="us-east-1"; V="vpc-"+"1"*17
S1="subnet-"+"2"*17; S2="subnet-"+"3"*17; G="sg-"+"4"*17; AMI="ami-"+"5"*17
RT1="rtb-"+"6"*17; RT2="rtb-"+"7"*17; I="i-"+"8"*17; VOL="vol-"+"9"*17
NOW=datetime(2026,12,23,12,0,tzinfo=timezone.utc)
CIDR="10.50.0.0/16"
BASE_ROUTE={"DestinationCidrBlock":CIDR,"GatewayId":"local","State":"active"}

def ctx():
    target=ApprovedTarget(scope=Scope(account_id=A,region=R,environment="dev"),workload_vpc_id=V,
        subnet_ids=(S1,S2),security_group_ids=(G,),ami_ids=(AMI,),ami_owner_id=d.CANONICAL_OWNER)
    req=bind_request(FIXED_INTENT,trusted_scope=target.scope,authenticated_requester="heph-dev-runtime",now=NOW)
    return req,target

def baseline(with_instance=False):
    vpc={"VpcId":V,"OwnerId":A,"State":"available","CidrBlock":CIDR,
        "Tags":[{"Key":"comment","Value":"UNTRUSTED_TAG_DO_NOT_FORWARD"}]}
    sub=lambda sid,az: {"SubnetId":sid,"VpcId":V,"OwnerId":A,"State":"available","AvailabilityZone":az,
        "MapPublicIpOnLaunch":False,"AssignIpv6AddressOnCreation":False}
    rt=lambda rid,assoc: {"RouteTableId":rid,"VpcId":V,"OwnerId":A,
        "Associations":assoc,"Routes":[copy.deepcopy(BASE_ROUTE)]}
    tables=[rt(RT1,[{"Main":True,"AssociationState":{"State":"associated"}}]),
            rt(RT2,[{"Main":False,"SubnetId":s,"AssociationState":{"State":"associated"}} for s in (S1,S2)])]
    sg={"GroupId":G,"VpcId":V,"OwnerId":A,"IpPermissions":[]}
    img={"ImageId":AMI,"OwnerId":d.CANONICAL_OWNER,"State":"available","Architecture":"x86_64",
         "Name":"ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-20261201",
         "RootDeviceType":"ebs","VirtualizationType":"hvm"}
    res={op:[{d.KEYS[op]:[]} ] for op in d.OPS}
    for op,rows in [("describe_vpcs",[vpc]),("describe_subnets",[sub(S1,R+"a"),sub(S2,R+"b")]),
        ("describe_route_tables",tables),("describe_security_groups",[sg]),("describe_images",[img])]:
        res[op]=[{d.KEYS[op]:rows}]
    if with_instance:
        instance={"InstanceId":I,"VpcId":V,"SubnetId":S1,"State":{"Name":"running","Code":16},
           "SecurityGroups":[{"GroupId":G}],
           "NetworkInterfaces":[{"VpcId":V,"SubnetId":S1,"Groups":[{"GroupId":G}]}],
           "BlockDeviceMappings":[{"Ebs":{"VolumeId":VOL}}]}
        res["describe_instances"]=[{"Reservations":[{"OwnerId":A,"Instances":[instance]}]}]
        res["describe_volumes"]=[{"Volumes":[{"VolumeId":VOL,"Encrypted":True,"Size":30,
            "MultiAttachEnabled":False,"Attachments":[{"InstanceId":I,"State":"attached"}]}]}]
    return res

class Fake:
    def __init__(self,data):
        self.data=copy.deepcopy(data);self.meta=SimpleNamespace(region_name=R)
        self.calls=[]
    def __getattr__(self,op):
        if op not in d.OPS:raise AssertionError("unexpected API")
        def call(**kwargs):
            self.calls.append((op,kwargs))
            val=self.data[op].pop(0)
            if isinstance(val,Exception):raise val
            return val
        return call

def run(data,**kwargs):
    req,t=ctx()
    ec2=Fake(data)
    result=d.collect(ec2,req,t,now=lambda:NOW,**kwargs)
    return result,ec2

class DiscoveryTests(unittest.TestCase):
    def test_baseline_with_real_stubber(self):
        req,t=ctx();data=baseline()
        ec2=boto3.client("ec2",region_name=R,aws_access_key_id="SYNTHETIC",
                          aws_secret_access_key="SYNTHETIC",aws_session_token="SYNTHETIC")
        with Stubber(ec2) as stub:
            for op in d.OPS:
                if op=="describe_volumes":continue
                filters=[d.filt("vpc-id",[V])]
                kw={"MaxResults":100}
                if op=="describe_instances":
                    filters.append(d.filt("instance-state-name",["pending","running","stopping","stopped","shutting-down"]))
                if op=="describe_images":
                    filters=[d.filt("image-id",[AMI])];kw["Owners"]=[d.CANONICAL_OWNER]
                stub.add_response(op,data[op][0],{"Filters":filters,**kw})
            result=d.collect(ec2,req,t,now=lambda:NOW);stub.assert_no_pending_responses()
        self.assertEqual(result.snapshot.completeness,"COMPLETE")
        self.assertEqual(len(result.snapshot.resources),7);self.assertEqual(len(result.snapshot.edges),5)
        self.assertEqual(result.calls,6);self.assertTrue(result.eligible)
        self.assertEqual(result.coverage["describe_volumes"]["status"],"SKIPPED_NO_INSTANCES")
        assert_inventory(req,result.snapshot,now=NOW,target=t)
        self.assertEqual(parse_contract(InventorySnapshot,canonical_bytes(result.snapshot)),result.snapshot)
        self.assertNotIn(b"UNTRUSTED_TAG",canonical_bytes(result.snapshot))

    def test_populated_vpc_with_stubber(self):
        req,t=ctx();data=baseline(True)
        ec2=boto3.client("ec2",region_name=R,aws_access_key_id="SYNTHETIC",
                         aws_secret_access_key="SYNTHETIC")
        with Stubber(ec2) as stub:
            for op in d.OPS:
                filters=[d.filt("vpc-id",[V])];kw={"MaxResults":100}
                if op=="describe_instances":
                    filters.append(d.filt("instance-state-name",["pending","running","stopping","stopped","shutting-down"]))
                elif op=="describe_volumes":filters=[d.filt("attachment.instance-id",[I])]
                elif op=="describe_images":filters=[d.filt("image-id",[AMI])];kw["Owners"]=[d.CANONICAL_OWNER]
                stub.add_response(op,data[op][0],{"Filters":filters,**kw})
            result=d.collect(ec2,req,t,now=lambda:NOW);stub.assert_no_pending_responses()
        self.assertEqual(result.snapshot.completeness,"COMPLETE")
        self.assertEqual(len(result.snapshot.resources),9)
        self.assertEqual(len(result.snapshot.edges),8)
        self.assertEqual(result.calls,7)
        self.assertTrue(result.eligible)

    def test_pagination(self):
        data=baseline();s=data["describe_subnets"][0]["Subnets"]
        data["describe_subnets"]=[{"Subnets":s[:1],"NextToken":"page-2"},{"Subnets":s[1:]}]
        res,ec2=run(data)
        self.assertEqual(res.snapshot.completeness,"COMPLETE")
        self.assertEqual(res.coverage["describe_subnets"]["pages"],2)
        self.assertEqual([k["NextToken"] for op,k in ec2.calls if op=="describe_subnets" and "NextToken" in k],["page-2"])

    def test_access_denied_after_success(self):
        data=baseline()
        data["describe_security_groups"]=[ClientError({"Error":{"Code":"UnauthorizedOperation","Message":"DO NOT LOG"}},"DescribeSecurityGroups")]
        result,ec2=run(data)
        self.assertEqual(result.snapshot.completeness,"PARTIAL")
        self.assertEqual(result.snapshot.errors[0].code,"ACCESS_DENIED")
        self.assertFalse(result.snapshot.resources);self.assertFalse(result.eligible)
        self.assertNotIn(b"DO NOT LOG",canonical_bytes(result.snapshot))
        self.assertEqual(result.coverage["describe_instances"]["status"],"NOT_RUN")

    def test_first_operation_failure(self):
        data=baseline();data["describe_vpcs"]=[ClientError({"Error":{"Code":"AccessDenied"}},"DescribeVpcs")]
        res,_=run(data)
        self.assertEqual(res.snapshot.completeness,"FAILED");self.assertEqual(res.calls,1)

    def test_throttle_not_empty(self):
        data=baseline();data["describe_instances"]=[ClientError({"Error":{"Code":"RequestLimitExceeded"}},"DescribeInstances")]
        res,_=run(data)
        self.assertEqual(res.snapshot.errors[0].code,"THROTTLED")
        self.assertNotEqual(res.snapshot.completeness,"COMPLETE")

    def test_timeout(self):
        data=baseline();data["describe_route_tables"]=[ReadTimeoutError(endpoint_url="https://example.invalid")]
        res,_=run(data);self.assertEqual(res.snapshot.errors[0].code,"TIMEOUT")

    def test_loop_token(self):
        data=baseline();data["describe_vpcs"]=[{"Vpcs":[],"NextToken":"same"},{"Vpcs":[],"NextToken":"same"}]
        res,_=run(data);self.assertEqual(res.snapshot.errors[0].code,"PAGINATION_LIMIT")

    def test_page_limit(self):
        data=baseline();data["describe_vpcs"]=[{"Vpcs":[],"NextToken":"next"}]
        with patch.object(d,"PAGE_CAP",1):
            res,_=run(data)
        self.assertEqual(res.calls,1);self.assertEqual(res.snapshot.errors[0].code,"PAGINATION_LIMIT")

    def test_total_call_cap(self):
        with patch.object(d,"CALL_CAP",2):
            res,_=run(baseline())
        self.assertEqual(res.calls,2);self.assertEqual(res.snapshot.errors[0].code,"PAGINATION_LIMIT")

    def test_record_cap(self):
        with patch.object(d,"RECORD_CAP",3):
            res,_=run(baseline())
        self.assertEqual(res.snapshot.errors[0].code,"PAGINATION_LIMIT")
        self.assertFalse(res.snapshot.resources)

    def test_deadline_before_call(self):
        times=iter([0,91])
        res,_=run(baseline(),monotonic=lambda:next(times))
        self.assertEqual(res.calls,0);self.assertEqual(res.snapshot.errors[0].code,"TIMEOUT")

    def test_wrong_owner(self):
        data=baseline();data["describe_subnets"][0]["Subnets"][0]["OwnerId"]="999999999999"
        res,_=run(data);self.assertEqual(res.snapshot.completeness,"PARTIAL")

    def test_wrong_vpc(self):
        data=baseline();data["describe_security_groups"][0]["SecurityGroups"][0]["VpcId"]="vpc-"+"0"*17
        res,_=run(data);self.assertFalse(res.snapshot.resources)

    def test_management_cidr_refused(self):
        data=baseline();data["describe_vpcs"][0]["Vpcs"][0]["CidrBlock"]="10.40.0.0/16"
        res,_=run(data);self.assertEqual(res.snapshot.completeness,"FAILED")

    def test_missing_subnet(self):
        data=baseline();data["describe_subnets"][0]["Subnets"].pop()
        res,_=run(data);self.assertFalse(res.eligible)

    def test_duplicate_resource(self):
        data=baseline();s=data["describe_subnets"][0]["Subnets"];s.append(s[0])
        res,_=run(data);self.assertEqual(res.snapshot.completeness,"PARTIAL")

    def test_unapproved_image(self):
        data=baseline();data["describe_images"][0]["Images"][0]["ImageId"]="ami-"+"0"*17
        res,_=run(data);self.assertFalse(res.snapshot.resources)

    def test_ineligible_image_owner(self):
        data=baseline();data["describe_images"][0]["Images"][0]["OwnerId"]="999999999999"
        res,_=run(data);self.assertFalse(res.eligible)

    def test_unrecognized_ami_name(self):
        data=baseline();data["describe_images"][0]["Images"][0]["Name"]="not-ubuntu"
        res,_=run(data);self.assertEqual(res.snapshot.completeness,"COMPLETE");self.assertFalse(res.eligible)

    def test_public_route(self):
        data=baseline();data["describe_route_tables"][0]["RouteTables"][1]["Routes"].append(
            {"DestinationCidrBlock":"0.0.0.0/0","GatewayId":"igw-123","State":"active"})
        res,_=run(data)
        self.assertEqual(res.snapshot.completeness,"COMPLETE");self.assertFalse(res.eligible)
        self.assertEqual({s.route_class for s in res.snapshot.resources if s.kind=="subnet"},{"PUBLIC"})

    def test_nat_route_unknown(self):
        self.assertEqual(d.route_class({"Routes":[BASE_ROUTE,{"DestinationCidrBlock":"0.0.0.0/0",
            "NatGatewayId":"nat-123","State":"active"}]},CIDR),"UNKNOWN")

    def test_main_route_fallback(self):
        data=baseline();data["describe_route_tables"][0]["RouteTables"][1]["Associations"]=[]
        res,_=run(data);self.assertTrue(res.eligible)

    def test_ambiguous_route(self):
        data=baseline();tables=data["describe_route_tables"][0]["RouteTables"]
        tables[0]["Associations"].extend(tables[1]["Associations"])
        res,_=run(data);self.assertFalse(res.eligible)

    def test_sg_class(self):
        for rules,expected in [(None,"UNKNOWN"),([],"NONE"),
          ([{"IpRanges":[{"CidrIp":"0.0.0.0/0"}]}],"PUBLIC"),
          ([{"Ipv6Ranges":[{"CidrIpv6":"::/0"}]}],"PUBLIC"),
          ([{"IpRanges":[{"CidrIp":"10.0.0.0/8"}]}],"RESTRICTED"),
          ([{"PrefixListIds":[{"PrefixListId":"pl-abc"}]}],"UNKNOWN")]:
            with self.subTest(expected=expected):self.assertEqual(d.ingress_class(rules),expected)

    def test_ingress_nonempty_disallows_candidate(self):
        data=baseline();data["describe_security_groups"][0]["SecurityGroups"][0]["IpPermissions"]=[
            {"IpRanges":[{"CidrIp":"0.0.0.0/0"}]}]
        res,_=run(data);self.assertEqual(res.snapshot.completeness,"COMPLETE");self.assertFalse(res.eligible)

    def test_public_assignment(self):
        data=baseline()
        for s in data["describe_subnets"][0]["Subnets"]:s["MapPublicIpOnLaunch"]=True
        res,_=run(data);self.assertFalse(res.eligible)

    def test_ipv6_unknown(self):
        data=baseline()
        for s in data["describe_subnets"][0]["Subnets"]:s["AssignIpv6AddressOnCreation"]=True
        res,_=run(data);self.assertFalse(res.eligible)

    def test_multiattach_refused(self):
        data=baseline(True);data["describe_volumes"][0]["Volumes"][0]["MultiAttachEnabled"]=True
        res,_=run(data);self.assertEqual(res.snapshot.completeness,"PARTIAL")

    def test_missing_volume_not_empty(self):
        data=baseline(True);data["describe_volumes"][0]["Volumes"]=[]
        res,_=run(data);self.assertFalse(res.eligible)

    def test_multiple_enis_refused(self):
        data=baseline(True)
        eni=data["describe_instances"][0]["Reservations"][0]["Instances"][0]["NetworkInterfaces"]
        eni.append(eni[0])
        res,_=run(data);self.assertFalse(res.snapshot.resources)

    def test_wrong_region_before_calls(self):
        req,t=ctx();ec2=Fake(baseline());ec2.meta.region_name="us-west-2"
        with self.assertRaises(ValueError):d.collect(ec2,req,t,now=lambda:NOW)
        self.assertFalse(ec2.calls)

    def test_target_file_protection(self):
        _,t=ctx();cfg=SimpleNamespace(account=A,region=R)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"target.json";p.write_bytes(canonical_bytes(t));p.chmod(0o600)
            self.assertEqual(load_target(cfg,p,require_root=False),t)
            p.chmod(0o666)
            with self.assertRaises(ValueError):load_target(cfg,p,require_root=False)

    def test_rotation_only_digest_and_runtime_policies(self):
        old=policy.compile_config(A,R,"heph-dev",f"arn:aws:iam::{A}:role/review","synthetic.model",
                                  artifact_sha256="a"*64)
        # rotate script imports same source from gate03 module search path
        new=rotation_config(old,"b"*64)
        self.assertEqual(new["artifact_sha256"],"b"*64)
        for name in ("discovery","planner","verifier","deployment"):
            self.assertEqual(old["policies"][name],new["policies"][name])
        self.assertEqual(old["policies"]["runtime"]["trust"],new["policies"]["runtime"]["trust"])
        self.assertNotEqual(old["policies"]["runtime"]["boundary"],new["policies"]["runtime"]["boundary"])

    def test_exact_discovery_identity_and_duration(self):
        from core import discovery_session as ds
        from core.settings import Settings
        settings=Settings(A,R,"synthetic.model","a"*64)
        sts=MagicMock(); scoped_sts=MagicMock(); ec2=object(); runtime=object(); scoped=object()
        sts.assume_role.return_value={"Credentials":{"AccessKeyId":"FAKE","SecretAccessKey":"FAKE","SessionToken":"FAKE"}}
        scoped_sts.get_caller_identity.return_value={"Account":A,
            "Arn":f"arn:aws:sts::{A}:assumed-role/heph-dev-discovery/heph-gate06-discovery"}
        with patch.object(ds,"session",return_value=runtime),patch.object(ds.boto3,"Session",return_value=scoped), \
             patch.object(ds,"bounded_client",side_effect=[sts,scoped_sts,ec2]) as bc:
            self.assertIs(ds.open_discovery(settings),ec2)
            sts.assume_role.assert_called_once_with(RoleArn=settings.role("discovery"),
                RoleSessionName="heph-gate06-discovery",DurationSeconds=900)
            self.assertEqual(bc.call_args_list[-1].args,(scoped,"ec2",settings))

    def test_wrong_discovery_identity_stops_before_ec2(self):
        from core import discovery_session as ds
        from core.settings import Settings
        settings=Settings(A,R,"synthetic.model","a"*64)
        sts=MagicMock(); scoped_sts=MagicMock()
        sts.assume_role.return_value={"Credentials":{"AccessKeyId":"FAKE","SecretAccessKey":"FAKE","SessionToken":"FAKE"}}
        scoped_sts.get_caller_identity.return_value={"Account":A,
            "Arn":f"arn:aws:sts::{A}:assumed-role/heph-dev-planner/wrong"}
        with patch.object(ds,"session"),patch.object(ds.boto3,"Session"), \
             patch.object(ds,"bounded_client",side_effect=[sts,scoped_sts]) as bc:
            with self.assertRaises(ValueError):ds.open_discovery(settings)
            self.assertEqual(bc.call_count,2)

    def test_rotation_geographic_profile_unchanged(self):
        profile={"arn":f"arn:aws:bedrock:{R}:{A}:inference-profile/us.synthetic.model",
                 "models":[f"arn:aws:bedrock:{x}::foundation-model/synthetic.model" for x in ("us-east-1","us-west-2")],
                 "approved_regions":["us-east-1","us-west-2"]}
        old=policy.compile_config(A,R,"heph-dev",f"arn:aws:iam::{A}:role/review",
                                  artifact_sha256="a"*64,inference_profile=profile)
        new=rotation_config(old,"b"*64)
        self.assertEqual(old["inference_profile"],new["inference_profile"])

    def test_propagated_route_unknown(self):
        self.assertEqual(d.route_class({"Routes":[BASE_ROUTE],"PropagatingVgws":[{"GatewayId":"vgw-1"}]},CIDR),"UNKNOWN")

    def test_discovery_summary_does_not_expose_resource_ids(self):
        from agents import discovery_agent as agent
        req,t=ctx()
        with patch.object(agent,"load_target",return_value=t),patch.object(agent,"open_discovery",return_value=Fake(baseline())):
            report,rc=agent.discover(SimpleNamespace())
            self.assertEqual(rc,0)
            self.assertEqual(report["subnet_route_classes"],{"PRIVATE":2,"PUBLIC":0,"UNKNOWN":0})
            self.assertEqual(report["resource_counts"]["ec2"],0)
            self.assertNotIn(V,json.dumps(report))
            self.assertFalse(report["deployment_authorized"])
