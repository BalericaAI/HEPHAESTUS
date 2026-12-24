"""Gate 04 EC2 credential path and bounded clients."""
import os
import boto3
from botocore.config import Config
from core.identity import assert_role_session, assert_region

def session(settings):
    forbidden = ("AWS_ACCESS_KEY_ID","AWS_SECRET_ACCESS_KEY","AWS_SESSION_TOKEN","AWS_SECURITY_TOKEN",
                 "AWS_WEB_IDENTITY_TOKEN_FILE","AWS_ROLE_ARN","AWS_PROFILE","AWS_DEFAULT_PROFILE",
                 "AWS_CONTAINER_CREDENTIALS_RELATIVE_URI","AWS_CONTAINER_CREDENTIALS_FULL_URI",
                 "AWS_CA_BUNDLE","AWS_EC2_METADATA_SERVICE_ENDPOINT","AWS_EC2_METADATA_SERVICE_ENDPOINT_MODE",
                 "HTTP_PROXY","HTTPS_PROXY","ALL_PROXY","http_proxy","https_proxy","all_proxy")
    if any(k in os.environ for k in forbidden) or any(k.startswith("AWS_ENDPOINT_URL") for k in os.environ):
        raise ValueError("Unexpected credential source, endpoint or proxy override")
    os.environ.update(AWS_CONFIG_FILE="/dev/null", AWS_SHARED_CREDENTIALS_FILE="/dev/null",
                      AWS_IGNORE_CONFIGURED_ENDPOINT_URLS="true", AWS_EC2_METADATA_DISABLED="false",
                      AWS_STS_REGIONAL_ENDPOINTS="regional")
    s = boto3.Session(region_name=settings.region)
    creds = s.get_credentials()
    if creds is None or creds.method != "iam-role":
        raise ValueError("Expected EC2 instance-profile credentials")
    who = client(s,"sts",settings).get_caller_identity()
    assert_role_session(who, settings.account, settings.role("runtime"))
    return s

def client(session, service, settings):
    c = session.client(service, region_name=settings.region,
                       config=Config(connect_timeout=5, read_timeout=45,
                                     retries={"total_max_attempts":1, "mode":"standard"}))
    assert_region(c.meta.region_name, settings.region)
    return c
