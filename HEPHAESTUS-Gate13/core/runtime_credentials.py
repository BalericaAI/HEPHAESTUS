"""One per-invocation root-staged IMDS credential record; never an ambient provider."""
from datetime import datetime,timezone,timedelta
import json
import os
from pathlib import Path
import re
import stat
R=Path("/opt/heph/runtime")
CREDENTIAL=Path("/run/heph-gate13/runtime-credentials.json")
MAX=16384
class CredentialRejected(ValueError):pass
def active():
    return Path(__file__).resolve().parents[1]==R
def validate(obj,now=None):
    if not isinstance(obj,dict) or set(obj)!={"AccessKeyId","SecretAccessKey","Token","Expiration"}:
        raise CredentialRejected("CREDENTIAL_SHAPE")
    if not all(isinstance(v,str) for v in obj.values()):
        raise CredentialRejected("CREDENTIAL_SHAPE")
    if not re.fullmatch(r"ASIA[A-Z0-9]{16}",obj["AccessKeyId"]):raise CredentialRejected("CREDENTIAL_KEY")
    if not re.fullmatch(r"[A-Za-z0-9/+=]{40}",obj["SecretAccessKey"]):raise CredentialRejected("CREDENTIAL_KEY")
    if not 1<=len(obj["Token"])<=12000 or any(not 33<=ord(c)<=126 for c in obj["Token"]):
        raise CredentialRejected("CREDENTIAL_TOKEN")
    try:expiry=datetime.fromisoformat(obj["Expiration"].replace("Z","+00:00"))
    except ValueError:raise CredentialRejected("CREDENTIAL_EXPIRATION") from None
    now=now or datetime.now(timezone.utc)
    if expiry.tzinfo is None or expiry-now<timedelta(minutes=16) or expiry-now>timedelta(hours=24):
        raise CredentialRejected("CREDENTIAL_EXPIRATION")
    return obj
def read_runtime():
    s=CREDENTIAL.parent.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid!=0 or s.st_mode&0o027 or s.st_gid!=os.getegid():
        raise CredentialRejected("CREDENTIAL_DIRECTORY")
    fd=os.open(CREDENTIAL,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    with os.fdopen(fd,"rb") as f:
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=0 or stat.S_IMODE(s.st_mode)!=0o640 or s.st_gid!=os.getegid() or s.st_nlink!=1 or not 0<s.st_size<=MAX:
            raise CredentialRejected("CREDENTIAL_FILE")
        raw=f.read(MAX+1)
    if len(raw)>MAX:raise CredentialRejected("CREDENTIAL_LIMIT")
    return validate(json.loads(raw))
