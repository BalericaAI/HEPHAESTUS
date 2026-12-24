"""Only the sealed discovery role; no planner or deployment credential."""
from botocore.config import Config
import boto3
from core.identity import assert_region, assert_role_session
from core.session import session

def bounded_client(s, service, settings):
    c=s.client(service,region_name=settings.region,
        config=Config(connect_timeout=3,read_timeout=5,
            retries={"total_max_attempts":1,"mode":"standard"},
            use_fips_endpoint=False,use_dualstack_endpoint=False))
    assert_region(c.meta.region_name,settings.region)
    if c.meta.endpoint_url != f"https://{service}.{settings.region}.amazonaws.com":
        raise ValueError("unexpected regional endpoint")
    return c

def open_discovery(settings):
    runtime=session(settings)  # Gate 04 IMDS credentials + STS runtime identity proof
    sts=bounded_client(runtime,"sts",settings)
    creds=sts.assume_role(RoleArn=settings.role("discovery"),
                         RoleSessionName="heph-gate06-discovery",DurationSeconds=900)["Credentials"]
    scoped=boto3.Session(aws_access_key_id=creds["AccessKeyId"],
                         aws_secret_access_key=creds["SecretAccessKey"],
                         aws_session_token=creds["SessionToken"],region_name=settings.region)
    who=bounded_client(scoped,"sts",settings).get_caller_identity()
    assert_role_session(who,settings.account,settings.role("discovery"))
    return bounded_client(scoped,"ec2",settings)
