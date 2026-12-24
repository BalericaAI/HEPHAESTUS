#!/usr/bin/env python3
"""Operator-only Gate 04 preflight, release authorization and live control-plane audit."""
import argparse,base64,hashlib,json,os,re,sys,tempfile
from pathlib import Path
from datetime import datetime,timezone
from gate02_check import AWS,GateError,require,settings,verify_bucket,verify_network,NETWORKS
import gate03_check as g3
from gate04_policy import artifact_bucket,artifact_key,profile_contract
import gate03_policy as p

ROOT=Path(__file__).resolve().parents[2]
DIR=ROOT/"infra/terraform/environments/dev/runtime"
CFG=DIR/"gate04.generated.json"
BACKEND=DIR/"backend.hcl"
KEY="dev/runtime/terraform.tfstate"
SERVICES={"ssm","ssmmessages","sts","ec2","bedrock-runtime","s3"}

def btext(aws):
    return g3.backend(aws).replace(p.STATE_KEY,KEY)
def rewrite(path,old,new):
    require(path.read_text()==old,"Config changed concurrently")
    with tempfile.NamedTemporaryFile(mode="w",dir=path.parent,prefix=path.name+".",delete=False) as f:
        f.write(new);tmp=Path(f.name)
    try:
        require(path.read_text()==old,"Config changed concurrently")
        os.replace(tmp,path)
    finally:
        if tmp.exists():tmp.unlink()
def filehash(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def find_management(aws):
    vpcs=aws.ec2("describe-vpcs","--filters","Name=tag:Name,Values=heph-dev-management")["Vpcs"]
    require(len(vpcs)==1,"Expected exact management VPC")
    v=vpcs[0];vid=v["VpcId"]
    require(v["OwnerId"]==aws.account and v["CidrBlock"]=="10.40.0.0/16","Management VPC mismatch")
    subnet=aws.ec2("describe-subnets","--filters",f"Name=vpc-id,Values={vid}")["Subnets"]
    require(len(subnet)==1 and subnet[0]["CidrBlock"]=="10.40.10.0/24" and subnet[0]["MapPublicIpOnLaunch"] is False,"Management subnet mismatch")
    sid=subnet[0]["SubnetId"]
    rt=aws.ec2("describe-route-tables","--filters",f"Name=association.subnet-id,Values={sid}")["RouteTables"]
    require(len(rt)==1 and rt[0]["VpcId"]==vid,"Management route table mismatch")
    return vid,sid,rt[0]["RouteTableId"]

def approved_model(aws,old,model,profile,regions):
    if profile:
        require(not model and regions,"Profile requires exact independently approved destination regions")
        r=aws.call("bedrock","get-inference-profile","--inference-profile-identifier",profile)
        require(r.get("type")=="SYSTEM_DEFINED" and r.get("status")=="ACTIVE" and r.get("inferenceProfileId")==profile,"Not an active system-defined profile")
        contract={"arn":r["inferenceProfileArn"],"models":sorted({x["modelArn"] for x in r["models"]}),"approved_regions":sorted(set(regions))}
        profile_contract(aws.account,aws.region,contract)
        return None,contract,profile
    model=model or old.get("model_id")
    require(model and not regions,"Select approved direct model or geographic profile with approved destinations")
    arn=p.model_arn(aws.account,aws.region,model)
    r=aws.call("bedrock","get-foundation-model","--model-identifier",model)["modelDetails"]
    require(r["modelArn"]==arn and "ON_DEMAND" in r.get("inferenceTypesSupported",[]),"Model not advertised for direct regional on-demand inference")
    return model,None,model

def prepare(aws,args):
    require(not CFG.exists() and not BACKEND.exists() and not CFG.is_symlink() and not BACKEND.is_symlink(),"Runtime config already exists; stop")
    old=g3.load_config(aws)
    require(not old["test_role_arn"] and not old.get("artifact_sha256"),"Gate 03 must be sealed and not previously extended")
    g3.verify_iam(aws,old);verify_bucket(aws)
    for name,spec in NETWORKS.items():verify_network(aws,name,spec)
    release=Path(args.release_file).resolve()
    require(release.is_file() and release.stat().st_size<=150*1024*1024,"Missing or oversized release")
    sha=filehash(release)
    require(release.name==sha+".tar.gz","Release filename does not match SHA-256")
    require(re.fullmatch("ami-[0-9a-f]+",args.ami_id),"Supply exact approved AMI")
    images=aws.ec2("describe-images","--image-ids",args.ami_id,"--owners","099720109477")["Images"]
    require(len(images)==1,"Approved Canonical AMI not found")
    img=images[0]
    require(img["Architecture"]=="x86_64" and img["State"]=="available" and img["RootDeviceType"]=="ebs"
            and "ubuntu-noble-24.04-amd64-server-" in img["Name"],"Expected approved Ubuntu 24.04 amd64 EBS AMI")
    model,profile,target=approved_model(aws,old,args.model_id,args.profile_id,args.approved_destination)
    updated=p.compile_config(old["account"],old["region"],old["profile"],old["reviewer_role_arn"],
                             model,artifact_sha256=sha,inference_profile=profile)
    vid,sid,rid=find_management(aws)
    az=aws.ec2("describe-subnets","--subnet-ids",sid)["Subnets"][0]["AvailabilityZone"]
    details=aws.ec2("describe-vpc-endpoint-services","--service-names",*[f"com.amazonaws.{aws.region}.{x}" for x in sorted(SERVICES)])["ServiceDetails"]
    require({x["ServiceName"].rsplit(".",1)[-1] for x in details}==SERVICES and all(x["ServiceName"].endswith(".s3") or az in x.get("AvailabilityZones",[]) for x in details),"Required interface endpoint unavailable in management AZ")
    cfg=dict(account=aws.account,region=aws.region,profile=aws.profile,vpc_id=vid,subnet_id=sid,
             route_table_id=rid,ami_id=args.ami_id,release_sha256=sha,model=target,launch=False)
    backup=g3.CONFIG.with_name("gate03.generated.json.gate04-before")
    require(not backup.exists(),"Identity backup exists; stop")
    g3.create_exclusive(backup,g3.CONFIG.read_text())
    g3.create_exclusive(CFG,g3.text(cfg));g3.create_exclusive(BACKEND,btext(aws))
    rewrite(g3.CONFIG,g3.CONFIG.read_text(),g3.text(updated))
    print("[PASS] Release digest, approved model, AMI and Gate 02/03 baseline verified")
    print("[INFO] Local identity contract extended; no AWS mutations. Review identity plan, stage runtime with launch=false.")

def config(aws):
    require(CFG.is_file() and BACKEND.is_file() and not CFG.is_symlink() and not BACKEND.is_symlink(),"Runtime configuration missing or unsafe")
    c=json.loads(CFG.read_text())
    require(c["account"]==aws.account and c["region"]==aws.region and c["profile"]==aws.profile,"Runtime account/region/profile mismatch")
    require(BACKEND.read_text()==btext(aws),"Runtime backend mismatch")
    metadata=DIR/".terraform/terraform.tfstate"
    if metadata.is_file():
        b=json.loads(metadata.read_text()).get("backend",{});q=b.get("config",{})
        require(b.get("type")=="s3" and q.get("bucket")==aws.bucket and q.get("key")==KEY and q.get("region")==aws.region and q.get("profile")==aws.profile and q.get("allowed_account_ids")==[aws.account] and q.get("encrypt") is True and q.get("use_lockfile") is True,"Active runtime backend differs")
    i=g3.load_config(aws)
    require(not i["test_role_arn"] and i.get("artifact_sha256")==c["release_sha256"],"Identity release digest mismatch")
    model=i.get("model_id") or i["inference_profile"]["arn"].rsplit("/",1)[-1]
    require(model==c["model"] and find_management(aws)==(c["vpc_id"],c["subnet_id"],c["route_table_id"]),"Model or management network config mismatch")
    return c,i

def release_check(aws,c):
    bucket=artifact_bucket(aws.account,aws.region)
    args=("--bucket",bucket,"--expected-bucket-owner",aws.account)
    s3=lambda op,*x:aws.call("s3api",op,*args,*x)
    block=s3("get-public-access-block")["PublicAccessBlockConfiguration"]
    require(all(block.get(k) is True for k in ("BlockPublicAcls","IgnorePublicAcls","BlockPublicPolicy","RestrictPublicBuckets")),"Release bucket public access controls incomplete")
    require(s3("get-bucket-versioning")["Status"]=="Enabled" and s3("get-bucket-policy-status")["PolicyStatus"]["IsPublic"] is False,"Release bucket version/public policy mismatch")
    require(s3("get-bucket-ownership-controls")["OwnershipControls"]["Rules"]==[{"ObjectOwnership":"BucketOwnerEnforced"}],"Release bucket ownership mismatch")
    enc=s3("get-bucket-encryption")["ServerSideEncryptionConfiguration"]["Rules"]
    require(len(enc)==1 and enc[0]["ApplyServerSideEncryptionByDefault"]["SSEAlgorithm"]=="AES256","Release bucket default encryption mismatch")
    arn="arn:aws:s3:::"+bucket
    expected={"Version":"2012-10-17","Statement":[
        {"Sid":"TLSOnly","Effect":"Deny","Principal":"*","Action":"s3:*","Resource":[arn,arn+"/*"],"Condition":{"Bool":{"aws:SecureTransport":"false"}}},
        {"Sid":"SameAccountOnly","Effect":"Deny","Principal":"*","Action":"s3:*","Resource":[arn,arn+"/*"],"Condition":{"StringNotEquals":{"aws:PrincipalAccount":aws.account}}}]}
    require(g3.normalized(s3("get-bucket-policy")["Policy"])==g3.normalized(expected),"Release bucket policy differs")
    h=s3("head-object","--key",artifact_key(c["release_sha256"]),"--checksum-mode","ENABLED")
    wanted=base64.b64encode(bytes.fromhex(c["release_sha256"])).decode()
    require(h.get("ChecksumSHA256")==wanted and h.get("ServerSideEncryption")=="AES256" and h.get("VersionId") not in (None,"","null") and 0<h.get("ContentLength",0)<=150*1024*1024,"Release checksum/version/encryption differs")
    print("[PASS] Separate release bucket controls and exact versioned object checksum")

def endpoint_policy(aws,c):
    role=lambda k:p.role_arn(aws.account,k)
    bucket="arn:aws:s3:::"+aws.bucket
    managed=bucket+"/"+p.MANAGED_STATE
    state=bucket+"/"+p.WORKLOAD_STATE
    rel="arn:aws:s3:::"+artifact_bucket(aws.account,aws.region)+"/"+artifact_key(c["release_sha256"])
    def stmt(sid,actions,resource,key):
        return {"Sid":sid,"Effect":"Allow","Principal":"*","Action":actions,"Resource":resource,"Condition":{"ArnEquals":{"aws:PrincipalArn":role(key)}}}
    return {"Version":"2012-10-17","Statement":[stmt("RuntimeRelease","s3:GetObject",rel,"runtime"),
        stmt("PlannerList",["s3:ListBucket","s3:GetBucketLocation"],bucket,"planner"),
        stmt("PlannerRead","s3:GetObject",[state,managed,managed+".tflock"],"planner"),
        stmt("PlannerLock",["s3:PutObject","s3:DeleteObject"],managed+".tflock","planner")]}

def network(aws,c,live):
    vid,sid,rid=c["vpc_id"],c["subnet_id"],c["route_table_id"];filters=("--filters",f"Name=vpc-id,Values={vid}")
    eps=aws.ec2("describe-vpc-endpoints",*filters)["VpcEndpoints"]
    by={e["ServiceName"].rsplit(".",1)[-1]:e for e in eps}
    require(len(eps)==6 and set(by)==SERVICES and all(e["State"]=="available" for e in eps),"Unexpected or unavailable endpoints")
    s3=by["s3"];require(s3["VpcEndpointType"]=="Gateway" and s3["RouteTableIds"]==[rid],"S3 route association mismatch")
    require(g3.normalized(s3["PolicyDocument"])==g3.normalized(endpoint_policy(aws,c)),"S3 endpoint policy mismatch")
    sg=aws.ec2("describe-security-groups",*filters)["SecurityGroups"]
    groups={x["GroupName"]:x for x in sg}
    require(len(sg)==3 and set(groups)=={"default","heph-dev-runtime","heph-dev-endpoints"},"Unexpected security groups")
    runtime=groups["heph-dev-runtime"];endpoint=groups["heph-dev-endpoints"];default=groups["default"]
    require(default["IpPermissions"]==[] and default["IpPermissionsEgress"]==[] and runtime["IpPermissions"]==[] and endpoint["IpPermissionsEgress"]==[],"Unexpected SG ingress/egress")
    rts=aws.ec2("describe-route-tables",*filters)["RouteTables"]
    require(len(rts)==2,"Unexpected management route tables")
    prefix=None
    for table in rts:
        routes=table["Routes"]
        require(not table.get("PropagatingVgws") and all(x["State"]=="active" for x in routes),"Inactive/propagated route")
        local=[x for x in routes if x.get("GatewayId")=="local" and x.get("DestinationCidrBlock")=="10.40.0.0/16"]
        require(len(local)==1,"Missing expected local route")
        if table["RouteTableId"]==rid:
            require(len(routes)==2 and any(a.get("SubnetId")==sid for a in table["Associations"]),"Unexpected management private routes")
            other=[x for x in routes if x not in local][0]
            require(other.get("GatewayId")==s3["VpcEndpointId"] and other.get("DestinationPrefixListId"),"Expected S3 prefix-list route only")
            prefix=other["DestinationPrefixListId"]
        else:require(len(routes)==1 and any(a.get("Main") for a in table["Associations"]),"Unexpected main route")
    def targets(rules):
        out=[]
        for r in rules:
            require(r.get("IpProtocol")=="tcp" and r.get("FromPort")==443 and r.get("ToPort")==443
                    and not r.get("IpRanges") and not r.get("Ipv6Ranges"),"Unexpected SG protocol or CIDR rule")
            out += [("sg",x["GroupId"]) for x in r.get("UserIdGroupPairs",[])]
            out += [("prefix",x["PrefixListId"]) for x in r.get("PrefixListIds",[])]
        return sorted(out)
    require(targets(endpoint["IpPermissions"])==[("sg",runtime["GroupId"])]
            and targets(runtime["IpPermissionsEgress"])==sorted([("sg",endpoint["GroupId"]),("prefix",prefix)]),
            "Endpoint/runtime TLS SG rules differ")
    eni_ids=set()
    for name in SERVICES-{"s3"}:
        e=by[name]
        require(e["VpcEndpointType"]=="Interface" and e["PrivateDnsEnabled"] is True and e["SubnetIds"]==[sid] and [x["GroupId"] for x in e["Groups"]]==[endpoint["GroupId"]],"Interface endpoint scope mismatch")
        eni_ids.update(e["NetworkInterfaceIds"])
    require(not aws.ec2("describe-internet-gateways","--filters",f"Name=attachment.vpc-id,Values={vid}")["InternetGateways"],"Internet gateway found")
    require(not [n for n in aws.ec2("describe-nat-gateways","--filter",f"Name=vpc-id,Values={vid}")["NatGateways"] if n["State"] not in ("deleted","failed")],"NAT found")
    for side in ("requester","accepter"):
        require(not [n for n in aws.ec2("describe-vpc-peering-connections","--filters",f"Name={side}-vpc-info.vpc-id,Values={vid}")["VpcPeeringConnections"] if n["Status"]["Code"] not in ("deleted","rejected","failed","expired")],"Peering found")
    for attr,key in (("enableDnsSupport","EnableDnsSupport"),("enableDnsHostnames","EnableDnsHostnames")):
        require(aws.ec2("describe-vpc-attribute","--vpc-id",vid,"--attribute",attr)[key]["Value"] is True,"VPC DNS disabled")
    require(not [v for v in aws.ec2("describe-vpn-gateways","--filters",f"Name=attachment.vpc-id,Values={vid}")["VpnGateways"] if any(a.get("VpcId")==vid and a.get("State")!="detached" for a in v.get("VpcAttachments",[]))],"VPN gateway attached")
    require(not [v for v in aws.ec2("describe-transit-gateway-vpc-attachments",*filters)["TransitGatewayVpcAttachments"] if v.get("State") not in ("deleted","failed","rejected")],"Transit gateway attached")
    instances=aws.ec2("describe-instances",*filters,"Name=instance-state-name,Values=pending,running,stopping,stopped")["Reservations"]
    nodes=[i for r in instances for i in r["Instances"]]
    require(len(nodes)==(1 if live else 0),"Unexpected management instance count")
    if live:
        i=nodes[0];iid=i["InstanceId"];m=i["MetadataOptions"]
        require(i["State"]["Name"]=="running" and i["ImageId"]==c["ami_id"] and i["InstanceType"]=="t3.large" and i["SubnetId"]==sid and not i.get("PublicIpAddress") and not i.get("KeyName") and [x["GroupId"] for x in i["SecurityGroups"]]==[runtime["GroupId"]],"Runtime instance placement/config mismatch")
        require(i["IamInstanceProfile"]["Arn"]==f"arn:aws:iam::{aws.account}:instance-profile/heph/dev/heph-dev-runtime","Instance profile mismatch")
        require(m["HttpTokens"]=="required" and m["HttpEndpoint"]=="enabled" and m["HttpPutResponseHopLimit"]==1 and m["HttpProtocolIpv6"]=="disabled" and m["State"]=="applied","IMDSv2 controls mismatch")
        eni_ids.update(x["NetworkInterfaceId"] for x in i["NetworkInterfaces"])
        volumes=aws.ec2("describe-volumes","--filters",f"Name=attachment.instance-id,Values={iid}")["Volumes"]
        require(len(volumes)==1 and volumes[0]["Encrypted"] is True and volumes[0]["VolumeType"]=="gp3" and volumes[0]["Size"]==30,"Runtime EBS baseline mismatch")
        info=aws.call("ssm","describe-instance-information","--filters",f"Key=InstanceIds,Values={iid}")["InstanceInformationList"]
        require(len(info)==1 and info[0]["PingStatus"]=="Online" and info[0]["PlatformName"]=="Ubuntu","Runtime not online in Systems Manager")
        require(tuple(map(int,info[0]["AgentVersion"].split(".")))>=(3,3,40,0),"SSM Agent version too old")
        print("[PASS] Runtime instance, profile, IMDSv2, EBS and SSM Online")
    require({n["NetworkInterfaceId"] for n in aws.ec2("describe-network-interfaces",*filters)["NetworkInterfaces"]}==eni_ids,"Unexpected management ENIs")
    verify_network(aws,"workload-foundation",NETWORKS["workload-foundation"])
    print("[PASS] Exact management endpoints/routes/TLS rules; workload VPC remains isolated")

def main():
    ap=argparse.ArgumentParser(description=__doc__);a=ap.add_mutually_exclusive_group()
    a.add_argument("--prepare",action="store_true");a.add_argument("--enable-launch",action="store_true")
    a.add_argument("--config-check",action="store_true")
    ap.add_argument("--release-file");ap.add_argument("--ami-id");ap.add_argument("--model-id");ap.add_argument("--profile-id");ap.add_argument("--approved-destination",action="append",default=[])
    args=ap.parse_args()
    try:
        aws=AWS(*settings());g3.live_identity(aws)
        if args.prepare:
            require(args.release_file and args.ami_id,"--prepare requires --release-file and --ami-id")
            prepare(aws,args)
        else:
            c,i=config(aws)
            if args.config_check:print("[PASS] runtime config, identity contract and backend match")
            else:
                g3.verify_iam(aws,i);release_check(aws,c)
                if args.enable_launch:
                    require(c["launch"] is False,"Launch already enabled")
                    network(aws,c,False)
                    old=CFG.read_text();c["launch"]=True;rewrite(CFG,old,g3.text(c));print("[PASS] Launch enabled locally; review and apply exact instance plan")
                else:
                    require(c["launch"] is True,"Runtime launch not enabled")
                    network(aws,c,True)
                    print("GATE 04 CONTROL-PLANE CHECK PASSED; run host check through SSM and review evidence")
        return 0
    except (GateError,ValueError,OSError,KeyError,TypeError) as e:
        print("[FAIL] "+(str(e) if isinstance(e,(GateError,ValueError)) else type(e).__name__),file=sys.stderr);return 1
if __name__=="__main__":sys.exit(main())
