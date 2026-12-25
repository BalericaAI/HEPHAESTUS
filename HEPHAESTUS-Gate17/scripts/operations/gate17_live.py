"""Independent live AWS preflight, short-lived executor credentials, postconditions."""
import os,hashlib
from pathlib import Path
from datetime import timedelta
from dataclasses import asdict
import boto3
from botocore.config import Config
from core.identity import assert_role_session
from core.planner_session import bucket,STATE_KEY,assert_no_lock,read_empty_state,validate_empty_state
from core.settings import Settings
from core.plan_validation import decode
from schemas.common import parse_time
from scripts.operations import gate16_live as g16,gate17_role as role,gate16_authority as a
from security.gate15 import wire as w

def client(session,service,region):
    endpoint="https://iam.amazonaws.com" if service=="iam" else f"https://{service}.{region}.amazonaws.com"
    cfg=Config(connect_timeout=3,read_timeout=5,retries={"total_max_attempts":1,"mode":"standard"},
        ignore_configured_endpoint_urls=True,use_fips_endpoint=False,use_dualstack_endpoint=False)
    return session.client(service,region_name=region,endpoint_url=endpoint,config=cfg)

def environment_ok():
    w.need(not Path("/etc/heph/settings.json").exists(),"NOT_RUNTIME")
    w.need(not any(k in os.environ for k in g16.BLOCKED | {"HTTP_PROXY","HTTPS_PROXY","ALL_PROXY","http_proxy","https_proxy","all_proxy"}) and not any(k.startswith("AWS_ENDPOINT_URL") for k in os.environ),
           "AWS_OVERRIDE")
    w.need(os.environ.get("AWS_EC2_METADATA_DISABLED","").lower()=="true","DISABLE_METADATA")

def open_profile(profile,arn,scope):
    s=boto3.Session(profile_name=profile,region_name=scope.region)
    sts=client(s,"sts",scope.region)
    assert_role_session(sts.get_caller_identity(),scope.account_id,arn)
    return s,sts

def verify_role(iam,approval,trust):
    b=role.check_trust(trust,approval);account=approval.target.scope.account_id
    name=role.ROLE_NAME;boundary=role.boundary_arn(account)
    r=iam.get_role(RoleName=name)["Role"]
    w.eq(r["Arn"],role.role_arn(account));w.eq(r["Path"],role.ROLE_PATH)
    w.eq(r["MaxSessionDuration"],3600);w.eq(r["AssumeRolePolicyDocument"],b["trust"])
    w.eq(r["PermissionsBoundary"]["PermissionsBoundaryArn"],boundary)
    w.eq(r["PermissionsBoundary"]["PermissionsBoundaryType"],"Policy")
    for method,key,expected in ((iam.list_role_policies,"PolicyNames",[role.ROLE_POLICY]),
        (iam.list_attached_role_policies,"AttachedPolicies",[]),(iam.list_instance_profiles_for_role,"InstanceProfiles",[])):
        response=method(RoleName=name);w.need(response["IsTruncated"] is False,"IAM_PAGINATION");w.eq(response[key],expected)
    w.eq(iam.get_role_policy(RoleName=name,PolicyName=role.ROLE_POLICY)["PolicyDocument"],b["grants"])
    p=iam.get_policy(PolicyArn=boundary)["Policy"];w.eq(p["Arn"],boundary)
    v=iam.get_policy_version(PolicyArn=boundary,VersionId=p["DefaultVersionId"])["PolicyVersion"]
    w.eq(v["IsDefaultVersion"],True);w.eq(v["Document"],b["boundary"])

def read_state(s3,settings,limit=1024*1024):
    r=s3.get_object(Bucket=bucket(settings),Key=STATE_KEY,ExpectedBucketOwner=settings.account)
    try:
        w.need(type(r["ContentLength"]) is int and 0<r["ContentLength"]<=limit,"STATE_SIZE")
        raw=r["Body"].read(limit+1)
    finally:r["Body"].close()
    w.eq(len(raw),r["ContentLength"])
    w.eq(r["ServerSideEncryption"],"AES256")
    w.need(isinstance(r["VersionId"],str) and r["VersionId"] not in ("","null") and bool(r["ETag"]),"STATE_VERSION")
    return raw,{"version_id":r["VersionId"],"etag":r["ETag"],"sha256":w.sha(raw)}

def expected_tags(review):
    q=review.metadata.selection.parameters.requested
    return {"Name":q.name,"Project":"HEPHAESTUS","Environment":"dev","ManagedBy":"Terraform","Module":"aws.ec2.private"}

def tags(obj):
    pairs=obj["Tags"];d={t["Key"]:t["Value"] for t in pairs};w.eq(len(d),len(pairs));return d

def postcheck(s3,ec2,settings,review,binding,lineage,*,previous_version=None):
    """Read exact new state and independent live resources; no rollback."""
    w.eq(s3.get_bucket_versioning(Bucket=bucket(settings),ExpectedBucketOwner=settings.account)["Status"],"Enabled")
    assert_no_lock(s3,settings)
    raw,fp=read_state(s3,settings);w.need(previous_version is None or fp["version_id"]!=previous_version,"STATE_VERSION_NOT_ADVANCED");w.need(w.sha(w.canon(fp))!=binding.state_identity_sha256,"STATE_NOT_ADVANCED")
    d=decode(raw);w.eq(d["version"],4);w.eq(d["terraform_version"],"1.14.8");w.eq(d["lineage"],lineage)
    w.need(type(d["serial"]) is int and d["serial"]>0,"STATE_SERIAL");w.eq(d["outputs"],{})
    resources=d["resources"];w.eq(len(resources),1);r=resources[0]
    for k,v in {"module":"module.workload","mode":"managed","type":"aws_instance","name":"this",
                "provider":'provider["registry.terraform.io/hashicorp/aws"]'}.items():w.eq(r[k],v)
    w.eq(len(r["instances"]),1);ri=r["instances"][0]
    w.need("deposed" not in ri and "index_key" not in ri and ri.get("status") in (None,""),"STATE_INSTANCE_STATUS")
    attr=ri["attributes"];iid=attr["id"];w.match(iid,r"i-(?:[0-9a-f]{8}|[0-9a-f]{17})")
    p=review.metadata.selection.parameters;q=p.requested;t=expected_tags(review)
    for k,v in {"ami":p.ami_id,"instance_type":q.instance_type,"subnet_id":p.subnet_id,
        "vpc_security_group_ids":[p.security_group_id],"associate_public_ip_address":False,
        "monitoring":True,"source_dest_check":True,"tags":t}.items():w.eq(attr[k],v)
    w.need(not attr.get("public_ip") and not attr.get("iam_instance_profile") and not attr.get("key_name"),"STATE_PUBLIC_OR_PROFILE")
    response=ec2.describe_instances(Filters=[{"Name":"vpc-id","Values":[p.vpc_id]},
        {"Name":"instance-state-name","Values":["pending","running","stopping","stopped","shutting-down"]}])
    w.need(not response.get("NextToken"),"POSTCHECK_PAGINATION")
    reservations=response["Reservations"];instances=[(r["OwnerId"],i) for r in reservations for i in r["Instances"]]
    w.eq(len(instances),1);owner,inst=instances[0];w.eq(owner,settings.account)
    expected={"InstanceId":iid,"ImageId":p.ami_id,"InstanceType":q.instance_type,"VpcId":p.vpc_id,
        "SubnetId":p.subnet_id,"SourceDestCheck":True}
    for k,v in expected.items():w.eq(inst[k],v)
    w.eq(inst["State"]["Name"],"running");w.eq(inst["Monitoring"]["State"],"enabled")
    w.eq([g["GroupId"] for g in inst["SecurityGroups"]],[p.security_group_id]);w.eq(tags(inst),t)
    w.need(not inst.get("PublicIpAddress") and not inst.get("PublicDnsName") and not inst.get("IamInstanceProfile") and not inst.get("KeyName"),"INSTANCE_PUBLIC_OR_PROFILE")
    mo=inst["MetadataOptions"]
    for k,v in {"State":"applied","HttpTokens":"required","HttpEndpoint":"enabled","HttpPutResponseHopLimit":1,
        "HttpProtocolIpv6":"disabled","InstanceMetadataTags":"disabled"}.items():w.eq(mo[k],v)
    enis=inst["NetworkInterfaces"];w.eq(len(enis),1);ni=enis[0]
    w.eq(ni["SubnetId"],p.subnet_id);w.eq(ni["VpcId"],p.vpc_id)
    w.eq([g["GroupId"] for g in ni["Groups"]],[p.security_group_id]);w.need(not ni.get("Association") and not ni.get("Ipv6Addresses"),"ENI_PUBLIC")
    for address in ni["PrivateIpAddresses"]:w.need(not address.get("Association"),"ENI_PUBLIC")
    groups=ec2.describe_security_groups(GroupIds=[p.security_group_id])["SecurityGroups"]
    w.eq(len(groups),1);g=groups[0]
    for k,v in {"GroupId":p.security_group_id,"VpcId":p.vpc_id,"OwnerId":settings.account,"IpPermissions":[],"IpPermissionsEgress":[]}.items():w.eq(g[k],v)
    bd=inst["BlockDeviceMappings"];w.eq(len(bd),1);w.eq(bd[0]["DeviceName"],inst["RootDeviceName"])
    e=bd[0]["Ebs"];w.eq(e["DeleteOnTermination"],True);vid=e["VolumeId"];w.match(vid,r"vol-(?:[0-9a-f]{8}|[0-9a-f]{17})")
    volumes=ec2.describe_volumes(VolumeIds=[vid])["Volumes"];w.eq(len(volumes),1);v=volumes[0]
    for k,val in {"VolumeId":vid,"Encrypted":True,"VolumeType":"gp3","Size":q.ebs_size_gb,"State":"in-use"}.items():w.eq(v[k],val)
    w.eq(tags(v),t);w.eq(len(v["Attachments"]),1);at=v["Attachments"][0]
    w.eq(at["InstanceId"],iid);w.eq(at["State"],"attached")
    # Read state again; compare exact version, bytes and lock absence.
    raw2,fp2=read_state(s3,settings);w.eq(fp,fp2);w.eq(raw,raw2);assert_no_lock(s3,settings)
    return w.sha(w.canon(fp)),w.sha(iid.encode())

class Live:
    def __init__(self,approval,trust,review,binding):
        self.approval=approval;self.trust=trust;self.review=review;self.binding=binding
        self.scope=approval.target.scope;self.settings=Settings(self.scope.account_id,self.scope.region,"executor",approval.release_sha256)
        self.clients=[];self.creds={}
    def cli(self,session,name):
        c=client(session,name,self.scope.region);self.clients.append(c);return c
    def prepare(self,lineage):
        environment_ok()
        reviewer,sts=open_profile(self.approval.reviewer_profile,self.approval.reviewer_role_arn,self.scope)
        self.clients.append(sts);self.rsts=sts;self.rs3=self.cli(reviewer,"s3");self.rec2=self.cli(reviewer,"ec2")
        self.exec,self.est=open_profile(self.trust.executor_profile,self.trust.executor_role_arn,self.scope)
        self.clients.append(self.est);self.iam=self.cli(self.exec,"iam")
        verify_role(self.iam,self.approval,self.trust)
        self.check_current(lineage)
    def check_current(self,lineage):
        g16.current_check(self.review,self.binding,self.approval,sts=self.rsts,ec2=self.rec2,s3=self.rs3)
        raw,fp=read_state(self.rs3,self.settings,65536);w.eq(validate_empty_state(raw)["lineage"],lineage)
        w.eq(w.sha(w.canon(fp)),self.binding.state_identity_sha256);self.before_version=fp["version_id"];assert_no_lock(self.rs3,self.settings)
    def assume(self,execution_id):
        verify_role(self.iam,self.approval,self.trust)
        # IAM absolute window is independent of the ticket launch deadline.
        w.need((parse_time(self.trust.window_expires_at)-a.clock()).total_seconds()>=660,"WINDOW_TOO_SHORT")
        response=self.est.assume_role(RoleArn=role.role_arn(self.scope.account_id),RoleSessionName=execution_id,DurationSeconds=900)
        self.creds=response["Credentials"];w.need((self.creds["Expiration"]-a.clock()).total_seconds()>=660,"SESSION_TOO_SHORT")
        s=boto3.Session(aws_access_key_id=self.creds["AccessKeyId"],aws_secret_access_key=self.creds["SecretAccessKey"],
            aws_session_token=self.creds["SessionToken"],region_name=self.scope.region)
        sts=self.cli(s,"sts");assert_role_session(sts.get_caller_identity(),self.scope.account_id,role.role_arn(self.scope.account_id))
        return self.creds
    def post(self,lineage):
        # Postcondition read uses independent reviewer, NOT mutating principal.
        return postcheck(self.rs3,self.rec2,self.settings,self.review,self.binding,lineage,previous_version=self.before_version)
    def close(self):
        self.creds.clear()
        for c in self.clients:c.close()
