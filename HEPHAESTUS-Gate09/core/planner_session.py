"""Use only a verified 900-second planner session; enforce empty state."""
from dataclasses import dataclass
import json
import re
from uuid import UUID
import boto3
from botocore.config import Config
from core.identity import assert_region
from core.session import session
from core.discovery_session import bounded_client
from core.identity import assert_role_session
from core.contract_io import ContractRejected

STATE_KEY="dev/managed/ec2/terraform.tfstate"
LOCK_KEY=STATE_KEY+".tflock"
PREFIX="heph-no-workspaces"
MAX_STATE=65536

def bucket(settings):return f"heph-dev-tfstate-{settings.account}-{settings.region}"

def backend(settings):
    return {"bucket":bucket(settings),"key":STATE_KEY,"region":settings.region,
        "encrypt":True,"use_lockfile":True,"workspace_key_prefix":PREFIX,
        "allowed_account_ids":[settings.account]}

def open_planner(settings):
    runtime=session(settings)
    sts=bounded_client(runtime,"sts",settings)
    cred=sts.assume_role(RoleArn=settings.role("planner"),RoleSessionName="heph-gate09-plan",
                         DurationSeconds=900)["Credentials"]
    scoped=boto3.Session(aws_access_key_id=cred["AccessKeyId"],aws_secret_access_key=cred["SecretAccessKey"],
        aws_session_token=cred["SessionToken"],region_name=settings.region)
    who=bounded_client(scoped,"sts",settings).get_caller_identity()
    assert_role_session(who,settings.account,settings.role("planner"))
    # S3 SDK can use regional virtual hosted endpoints; use canonical regional URL.
    # bounded_client checks the client's regional base URL.
    s3=scoped.client("s3",region_name=settings.region,endpoint_url=f"https://s3.{settings.region}.amazonaws.com",
        config=Config(connect_timeout=3,read_timeout=5,retries={"total_max_attempts":1},
                      s3={"us_east_1_regional_endpoint":"regional"}))
    assert_region(s3.meta.region_name,settings.region)
    return cred,s3

def validate_empty_state(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_STATE:raise ContractRejected("STATE_SIZE")
    def pairs(items):
        d={}
        for k,v in items:
            if k in d:raise ContractRejected("STATE_FORMAT")
            d[k]=v
        return d
    try:d=json.loads(raw,object_pairs_hook=pairs)
    except (ValueError,RecursionError):raise ContractRejected("STATE_FORMAT") from None
    if (not isinstance(d,dict) or not set(d)<={"version","terraform_version","serial","lineage","outputs","resources","check_results"}
            or type(d.get("version")) is not int or d["version"]!=4 or d.get("terraform_version")!="1.14.8"
            or type(d.get("serial")) is not int or d["serial"]!=0 or d.get("outputs")!={}
            or d.get("resources")!=[] or d.get("check_results") is not None):
        raise ContractRejected("STATE_NOT_INITIAL_EMPTY")
    try:
        if str(UUID(d["lineage"]))!=d["lineage"]:raise ValueError
    except (ValueError,TypeError,KeyError,AttributeError):raise ContractRejected("STATE_LINEAGE") from None
    return d

@dataclass(frozen=True)
class StateFingerprint:
    version_id:str
    etag:str
    sha256:str

def read_empty_state(s3,settings):
    from hashlib import sha256
    r=s3.get_object(Bucket=bucket(settings),Key=STATE_KEY,ExpectedBucketOwner=settings.account)
    body=r["Body"]
    try:
        if type(r.get("ContentLength")) is not int or not 0<r["ContentLength"]<=MAX_STATE:
            raise ContractRejected("STATE_SIZE")
        raw=body.read(MAX_STATE+1)
    finally:body.close()
    if len(raw)!=r["ContentLength"]:raise ContractRejected("STATE_SIZE")
    if (r.get("ServerSideEncryption")!="AES256" or not isinstance(r.get("VersionId"),str)
        or r["VersionId"] in ("","null") or not isinstance(r.get("ETag"),str) or not r["ETag"]):
        raise ContractRejected("STATE_PROTECTION")
    validate_empty_state(raw)
    return StateFingerprint(r["VersionId"],r["ETag"],sha256(raw).hexdigest())

def assert_no_lock(s3,settings):
    r=s3.list_objects_v2(Bucket=bucket(settings),Prefix=LOCK_KEY,MaxKeys=1,ExpectedBucketOwner=settings.account)
    if r.get("IsTruncated") or r.get("Contents") or r.get("KeyCount")!=0:
        raise ContractRejected("STATE_LOCK_PRESENT")
