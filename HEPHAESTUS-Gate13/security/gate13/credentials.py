"""Root-only fixed IMDSv2 client. No general broker endpoint, no refresh in agent."""
import contextlib
import json
import os
import urllib.request
from core.runtime_credentials import CREDENTIAL,MAX,validate
IMDS="http://169.254.169.254"
class CredentialError(RuntimeError):pass
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise CredentialError("IMDS_REDIRECT")
OPENER=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
def fetch(path,method="GET",headers=None,limit=MAX):
    with OPENER.open(urllib.request.Request(IMDS+path,method=method,headers=headers or {}),timeout=5) as r:
        if r.status!=200:raise CredentialError("IMDS_STATUS")
        data=r.read(limit+1)
    if not 0<len(data)<=limit:raise CredentialError("IMDS_LIMIT")
    return data
def get():
    if os.geteuid()!=0:raise CredentialError("ROOT_REQUIRED")
    token=fetch("/latest/api/token","PUT",{"X-aws-ec2-metadata-token-ttl-seconds":"120"},4096).decode("ascii")
    if not token or any(not 33<=ord(c)<=126 for c in token):raise CredentialError("IMDS_TOKEN")
    headers={"X-aws-ec2-metadata-token":token}
    role=fetch("/latest/meta-data/iam/security-credentials/",headers=headers,limit=128).decode("ascii").strip()
    if role!="heph-dev-runtime":raise CredentialError("IMDS_ROLE")
    raw=json.loads(fetch("/latest/meta-data/iam/security-credentials/heph-dev-runtime",headers=headers))
    if raw.get("Code")!="Success":raise CredentialError("IMDS_CREDENTIALS")
    return validate({k:raw[k] for k in ("AccessKeyId","SecretAccessKey","Token","Expiration")})
@contextlib.contextmanager
def stage(gid,needed):
    # Stale data after abrupt root death cannot be silently reused.
    if CREDENTIAL.exists() or CREDENTIAL.is_symlink():raise CredentialError("STALE_CREDENTIAL_FILE")
    if not needed:
        yield
        return
    obj=get()
    raw=json.dumps(obj,separators=(",",":")).encode()
    if len(raw)>MAX:raise CredentialError("CREDENTIAL_LIMIT")
    fd=os.open(CREDENTIAL,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o640)
    try:
        with os.fdopen(fd,"wb") as f:
            os.fchown(f.fileno(),0,gid);os.fchmod(f.fileno(),0o640);f.write(raw)
        yield
    finally:
        CREDENTIAL.unlink()
