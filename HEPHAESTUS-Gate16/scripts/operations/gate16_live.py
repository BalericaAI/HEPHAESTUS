"""Independent management-plane read-only check. Never called on HEPH.

No credentials or commands supplied by the candidate. Only bounded STS,
EC2 describes, and S3 read/list requests; no assume-role or writes.
"""
from dataclasses import asdict
from datetime import datetime,timezone
import hashlib
import os
import time
import boto3
from botocore.config import Config
from core.identity import assert_role_session
from core.settings import Settings
from core.planner_session import read_empty_state,assert_no_lock,bucket
from core.request_boundary import assert_design
from core.contract_io import digest
from schemas.common import stamp
from schemas.request import InfrastructureRequest
from schemas.desired_state import EC2Design
from schemas.approval import LiveCheck,MAX_LIVE_AGE
from tools.aws.discovery import collect
from security.gate15 import wire as w

BLOCKED={"AWS_ACCESS_KEY_ID","AWS_SECRET_ACCESS_KEY","AWS_SESSION_TOKEN","AWS_SECURITY_TOKEN",
         "AWS_WEB_IDENTITY_TOKEN_FILE","AWS_ROLE_ARN","AWS_CONTAINER_CREDENTIALS_RELATIVE_URI",
         "AWS_CONTAINER_CREDENTIALS_FULL_URI","AWS_CONTAINER_AUTHORIZATION_TOKEN",
         "AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE","AWS_CONFIG_FILE","AWS_SHARED_CREDENTIALS_FILE",
         "AWS_CA_BUNDLE","AWS_DEFAULT_PROFILE","AWS_REGION","AWS_DEFAULT_REGION"}

def now():return datetime.now(timezone.utc)

def current_check(review,binding,trust,*,sts,ec2,s3,clock=now,monotonic=time.monotonic):
    start=clock();start_mono=monotonic();scope=trust.target.scope
    settings=Settings(scope.account_id,scope.region,"review-only",trust.release_sha256)
    for service,client in (("sts",sts),("ec2",ec2),("s3",s3)):
        w.eq(client.meta.region_name,scope.region)
        w.eq(client.meta.endpoint_url,f"https://{service}.{scope.region}.amazonaws.com")
    arn=assert_role_session(sts.get_caller_identity(),scope.account_id,trust.reviewer_role_arn)
    w.eq(s3.get_bucket_versioning(Bucket=bucket(settings),ExpectedBucketOwner=scope.account_id).get("Status"),"Enabled")
    assert_no_lock(s3,settings);before=read_empty_state(s3,settings)
    w.eq(w.sha(w.canon(asdict(before))),binding.state_identity_sha256)
    sel=review.metadata.selection
    req=InfrastructureRequest(schema_version="1.0",request_id=sel.request_id,trace_id=sel.trace_id,scope=sel.scope,
        requester_ref="independent-gate16-review",received_at=binding.created_at,resource_type="ec2",parameters=sel.parameters.requested)
    design=EC2Design(schema_version="1.0",module_id="aws.ec2.private",vpc_id=sel.parameters.vpc_id,
        subnet_id=sel.parameters.subnet_id,security_group_id=sel.parameters.security_group_id,ami_id=sel.parameters.ami_id,
        rationale="Independent read-only target verification")
    r=collect(ec2,req,trust.target,now=clock,monotonic=monotonic)
    w.need(r.eligible and r.snapshot.completeness=="COMPLETE","INDEPENDENT_INVENTORY_INCOMPLETE")
    assert_design(req,r.snapshot,design,target=trust.target,now=clock())
    # Initial create-only lab assumes an empty workload VPC. No untracked EC2.
    w.need(not any(x.kind in ("ec2","ebs") for x in r.snapshot.resources),"WORKLOAD_NOT_EMPTY")
    groups=ec2.describe_security_groups(GroupIds=[sel.parameters.security_group_id])["SecurityGroups"]
    w.need(len(groups)==1,"SECURITY_GROUP_CHANGED");g=groups[0]
    for k,v in (("GroupId",sel.parameters.security_group_id),("OwnerId",scope.account_id),
                ("VpcId",sel.parameters.vpc_id),("IpPermissions",[]),("IpPermissionsEgress",[])):
        w.eq(g.get(k),v)
    assert_no_lock(s3,settings);after=read_empty_state(s3,settings);assert_no_lock(s3,settings)
    w.eq(asdict(before),asdict(after))
    finish=clock();w.need(monotonic()-start_mono<=MAX_LIVE_AGE,"LIVE_CHECK_TIMEOUT")
    return LiveCheck(started_at=stamp(start),checked_at=stamp(finish),state_identity_sha256=binding.state_identity_sha256,
        inventory_sha256=digest(r.snapshot),principal_sha256=hashlib.sha256(arn.encode()).hexdigest(),
        scope=scope,outcome="READ_ONLY_VERIFIED")

def live_check(review,binding,trust):
    # Trust file supplies exact approved profile, role, account, region. Reject
    # ambient credentials and endpoint/config overrides. Human's local AWS
    # profile/config and trust store remain part of management-plane TCB.
    w.need(not any(k in os.environ for k in BLOCKED) and not any(k.startswith("AWS_ENDPOINT_URL") for k in os.environ),
           "AWS_OVERRIDE")
    w.eq(os.environ.get("AWS_PROFILE"),trust.reviewer_profile)
    w.need(os.environ.get("AWS_EC2_METADATA_DISABLED","").lower()=="true","DISABLE_METADATA")
    scope=trust.target.scope
    s=boto3.Session(profile_name=trust.reviewer_profile,region_name=scope.region)
    cfg=Config(connect_timeout=3,read_timeout=5,retries={"total_max_attempts":1,"mode":"standard"},
               use_fips_endpoint=False,use_dualstack_endpoint=False,ignore_configured_endpoint_urls=True)
    clients={service:s.client(service,region_name=scope.region,
        endpoint_url=f"https://{service}.{scope.region}.amazonaws.com",config=cfg) for service in ("sts","ec2","s3")}
    try:return current_check(review,binding,trust,**clients)
    finally:
        for client in clients.values():client.close()
