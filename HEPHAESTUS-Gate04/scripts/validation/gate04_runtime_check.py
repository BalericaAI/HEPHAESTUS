#!/usr/bin/env python3
"""Execute on the real private host as heph. All mutation tests are dry-run."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import json
import subprocess
import urllib.request
from urllib.error import HTTPError
import boto3
from botocore.exceptions import ClientError
from core.settings import load
from core.session import session, client
from core.identity import assert_role_session
from integrations.bedrock.client import heartbeat

def deny(call,codes):
    try:
        call()
    except ClientError as exc:
        code=exc.response.get("Error",{}).get("Code")
        if code in codes:
            return
        raise RuntimeError("Unexpected rejection code: "+str(code)) from None
    raise RuntimeError("Expected denial but saw success")

def assume(sts,settings,role):
    c=sts.assume_role(RoleArn=settings.role(role),RoleSessionName="heph-gate04-test",DurationSeconds=900)["Credentials"]
    s=boto3.Session(aws_access_key_id=c["AccessKeyId"],aws_secret_access_key=c["SecretAccessKey"],
                    aws_session_token=c["SessionToken"],region_name=settings.region)
    assert_role_session(client(s,"sts",settings).get_caller_identity(),settings.account,settings.role(role))
    return s

def check():
    cfg=load()
    if sys.version_info[:2]!=(3,12):
        raise RuntimeError("Python 3.12 required")
    version=subprocess.run(["/opt/heph/runtime/bin/terraform","version","-json"],check=True,capture_output=True,text=True,timeout=15)
    if json.loads(version.stdout)["terraform_version"]!="1.14.8":
        raise RuntimeError("Wrong Terraform version")
    try:
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open("http://169.254.169.254/latest/meta-data/instance-id",timeout=5)
    except HTTPError as exc:
        if exc.code!=401:raise RuntimeError("Unexpected IMDSv1 rejection")
    else:raise RuntimeError("IMDSv1 request unexpectedly succeeded")
    s=session(cfg); sts=client(s,"sts",cfg)
    print("[PASS] real EC2 runtime identity + tool versions")
    for key in ("deployment","verifier"):
        deny(lambda:sts.assume_role(RoleArn=cfg.role(key),RoleSessionName="heph-denied",DurationSeconds=900),{"AccessDenied","AccessDeniedException"})
    deny(lambda:client(s,"ec2",cfg).create_vpc(CidrBlock="192.0.2.0/24",DryRun=True),{"UnauthorizedOperation"})
    print("[PASS] runtime cannot assume deployment/verifier or create VPC")
    bucket=f"heph-dev-tfstate-{cfg.account}-{cfg.region}"
    for key in ("discovery","planner"):
        tool=assume(sts,cfg,key); ec2=client(tool,"ec2",cfg)
        vpcs=ec2.describe_vpcs(Filters=[{"Name":"tag:Name","Values":["heph-dev-management","heph-dev-workload"]}])["Vpcs"]
        if len(vpcs)!=2:
            raise RuntimeError("Expected Gate 02 VPCs")
        deny(lambda:ec2.create_vpc(CidrBlock="192.0.2.0/24",DryRun=True),{"UnauthorizedOperation"})
        deny(lambda:client(tool,"sts",cfg).assume_role(RoleArn=cfg.role("deployment"),RoleSessionName="heph-denied",DurationSeconds=900),{"AccessDenied","AccessDeniedException"})
        s3=client(tool,"s3",cfg)
        args={"Bucket":bucket,"ExpectedBucketOwner":cfg.account}
        if key=="planner":
            s3.head_object(**args,Key="dev/workload-foundation/terraform.tfstate")
            deny(lambda:s3.head_object(**args,Key="dev/identity/terraform.tfstate"),{"403","AccessDenied","Forbidden"})
        else:
            deny(lambda:s3.head_object(**args,Key="dev/workload-foundation/terraform.tfstate"),{"403","AccessDenied","Forbidden"})
        print(f"[PASS] live {key}: regional read, denied mutation/deployment, state isolation")
    result=heartbeat(client(s,"bedrock-runtime",cfg),cfg.model)
    print(json.dumps(result))
    print("GATE 04 HOST CHECK PASSED; independent operator verification still required")

if __name__=="__main__":
    try:
        check()
    except ClientError as exc:
        print("[FAIL] AWS "+exc.response.get("Error",{}).get("Code","Unknown"),file=sys.stderr);sys.exit(1)
    except Exception as exc:
        print("[FAIL] "+type(exc).__name__,file=sys.stderr);sys.exit(1)
