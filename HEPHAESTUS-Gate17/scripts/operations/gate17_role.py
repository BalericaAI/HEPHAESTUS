"""Generate a narrowly scoped, time-bound independent execution-role bundle.
No AWS mutation. Operator reviews and provisions outside the runtime.
"""
import re
from core.contract_io import digest
from security.gate15 import wire as w
from schemas.common import parse_time
from core.planner_session import STATE_KEY,LOCK_KEY,PREFIX
from core.settings import Settings

ROLE_NAME="heph-gate17-execution"
ROLE_PATH="/heph-gate17/"
ROLE_POLICY="heph-gate17-execution"
BOUNDARY_NAME="heph-gate17-execution-boundary"
def role_arn(account):return f"arn:aws:iam::{account}:role{ROLE_PATH}{ROLE_NAME}"
def boundary_arn(account):return f"arn:aws:iam::{account}:policy{ROLE_PATH}{BOUNDARY_NAME}"
def external_role(arn,account):
    prefix=f"arn:aws:iam::{account}:role/"
    w.need(arn.startswith(prefix) and re.fullmatch(r"(?:[A-Za-z0-9_+=,.@-]+/)*[A-Za-z0-9_+=,.@-]+",arn[len(prefix):]) is not None,"EXECUTOR_ROLE")
    name=arn[len(prefix):].lower()
    w.need(not name.startswith(("heph/dev/","heph-gate17/")) and not name.rsplit("/",1)[-1].startswith("heph-"),"EXECUTOR_ROLE")
def bundle(approval,executor,starts,expires):
    scope=approval.target.scope;account=scope.account_id;region=scope.region
    external_role(executor,account);w.need(executor!=approval.reviewer_role_arn,"REVIEWER_EXECUTOR_SEPARATION")
    w.need(0<(parse_time(expires)-parse_time(starts)).total_seconds()<=2700,"WINDOW_DURATION")
    target=approval.target
    ec2=f"arn:aws:ec2:{region}:{account}:"
    image=[f"arn:aws:ec2:{region}::image/{i}" for i in target.ami_ids]
    subnet=[ec2+"subnet/"+i for i in target.subnet_ids];sg=[ec2+"security-group/"+i for i in target.security_group_ids]
    instance=ec2+"instance/*";volume=ec2+"volume/*";eni=ec2+"network-interface/*"
    b=f"arn:aws:s3:::heph-dev-tfstate-{account}-{region}"
    state=b+"/"+STATE_KEY;lock=b+"/"+LOCK_KEY
    local={"StringEquals":{"aws:RequestedRegion":region}}
    s3={"StringEquals":{"aws:RequestedRegion":region,"s3:ResourceAccount":account}}
    def allow(sid,actions,resource="*",cond=None):
        ret={"Sid":sid,"Effect":"Allow","Action":actions,"Resource":resource}
        if cond:ret["Condition"]=cond
        return ret
    def deny(sid,actions,resource="*",cond=None):
        ret=allow(sid,actions,resource,cond);ret["Effect"]="Deny";return ret
    def outside(sid,actions,resources):
        return {"Sid":sid,"Effect":"Deny","Action":actions,"NotResource":resources}
    def doc(s):return {"Version":"2012-10-17","Statement":s}
    # Explicit resource-scoped permissions. Terraform provider incompatibility
    # must block rather than lead to broadening. IAM doesn't enforce count or binary.
    run="ec2:RunInstances"
    read="ec2:Describe*"
    allowed=[
        allow("Identity","sts:GetCallerIdentity"),
        allow("ReadInventory",read,"*",local),
        allow("ApprovedImages",run,image,local),
        allow("ApprovedSubnetsAndGroups",run,subnet+sg,local),
        allow("PrivateENI",run,eni,{"StringEquals":{"aws:RequestedRegion":region,"ec2:Subnet":subnet},"Bool":{"ec2:AssociatePublicIpAddress":"false"}}),
        allow("BoundedInstance",run,instance,{"StringEquals":{"aws:RequestedRegion":region,"ec2:InstanceType":["t3.micro","t3.small","t3.medium"],"ec2:MetadataHttpTokens":"required","aws:RequestTag/Project":"HEPHAESTUS","aws:RequestTag/Environment":"dev","aws:RequestTag/ManagedBy":"Terraform","aws:RequestTag/Module":"aws.ec2.private"},"NumericEquals":{"ec2:MetadataHttpPutResponseHopLimit":"1"},"StringLike":{"aws:RequestTag/Name":"heph-*"}}),
        allow("EncryptedVolume",run,volume,{"StringEquals":{"aws:RequestedRegion":region,"ec2:VolumeType":"gp3"},"Bool":{"ec2:Encrypted":"true"},"NumericGreaterThanEquals":{"ec2:VolumeSize":"20"},"NumericLessThanEquals":{"ec2:VolumeSize":"50"}}),
        allow("LaunchTags","ec2:CreateTags",[instance,volume],{"StringEquals":{"aws:RequestedRegion":region,"ec2:CreateAction":"RunInstances"},"ForAllValues:StringEquals":{"aws:TagKeys":["Name","Project","Environment","ManagedBy","Module"]}}),
        allow("StateBucket",["s3:GetBucketLocation","s3:GetBucketVersioning"],b,s3),
        allow("StateList","s3:ListBucket",b,{"StringEquals":{**s3["StringEquals"],"s3:prefix":[STATE_KEY,LOCK_KEY,PREFIX+"/"]}}),
        allow("StateAndLock",["s3:GetObject","s3:PutObject"],[state,lock],s3),
        allow("ReleaseLockOnly","s3:DeleteObject",lock,s3)]
    actions=sorted({a for st in allowed for a in ([st["Action"]] if isinstance(st["Action"],str) else st["Action"])})
    cloud=[a for a in actions if a!="sts:GetCallerIdentity"]
    fence=[
        {"Sid":"DenyUnlisted","Effect":"Deny","NotAction":actions,"Resource":"*"},
        {"Sid":"OutsideRegion","Effect":"Deny","NotAction":"sts:GetCallerIdentity","Resource":"*","Condition":{"StringNotEquals":{"aws:RequestedRegion":region}}},
        {"Sid":"WindowNotOpen","Effect":"Deny","NotAction":"sts:GetCallerIdentity","Resource":"*","Condition":{"DateLessThan":{"aws:CurrentTime":starts}}},
        {"Sid":"WindowClosed","Effect":"Deny","NotAction":"sts:GetCallerIdentity","Resource":"*","Condition":{"DateGreaterThanEquals":{"aws:CurrentTime":expires}}},
        outside("NoOtherLaunchResource",run,image+subnet+sg+[instance,volume,eni]),
        outside("NoOtherTaggedResource","ec2:CreateTags",[instance,volume]),
        deny("NoRetag","ec2:CreateTags","*",{"StringNotEquals":{"ec2:CreateAction":"RunInstances"}}),
        outside("NoOtherBucket",["s3:GetBucketLocation","s3:GetBucketVersioning","s3:ListBucket"],b),
        outside("NoOtherState",["s3:GetObject","s3:PutObject"],[state,lock]),
        outside("NoStateDelete","s3:DeleteObject",lock),
        deny("NoOtherOwner",[a for a in cloud if a.startswith("s3:")],"*",{"StringNotEquals":{"s3:ResourceAccount":account}}),
        deny("NoOtherPrefix","s3:ListBucket",b,{"StringNotEquals":{"s3:prefix":[STATE_KEY,LOCK_KEY,PREFIX+"/"]}})]
    # EC2 RunInstances and CreateTags are identity-authorized, with the
    # conditional Allow statements intersected by this boundary. S3 has
    # resource policies, so retain explicit object/key/owner denials.
    for entry in allowed+fence:entry.pop("Sid",None)
    result={"trust":doc([{"Sid":"IndependentExecutorOnly","Effect":"Allow","Principal":{"AWS":executor},
        "Action":"sts:AssumeRole","Condition":{"DateGreaterThanEquals":{"aws:CurrentTime":starts},"DateLessThan":{"aws:CurrentTime":expires}}}]),
        "grants":doc(allowed),"boundary":doc(allowed+fence)}
    # Managed policy quota counts non-whitespace. Fail rather than trim constraints.
    for k,v in result.items():w.need(len(w.canon(v))<=(6144 if k=="boundary" else 10240 if k=="grants" else 2048),"IAM_POLICY_QUOTA")
    return result

def bundle_pin(value):return w.sha(w.canon(value))
def check_trust(trust,approval):
    w.eq(trust.approval_trust_sha256,digest(approval));w.eq(trust.toolchain_release_sha256,approval.release_sha256)
    w.need(trust.execution_journal_id not in {approval.journal_id,approval.evidence_chain_id},"CHAIN_SEPARATION")
    w.need(trust.executor_profile not in ("default",approval.reviewer_profile),"PROFILE_SEPARATION")
    b=bundle(approval,trust.executor_role_arn,trust.window_starts_at,trust.window_expires_at)
    w.eq(bundle_pin(b),trust.role_bundle_sha256);return b
