"""Root-controlled runtime settings; no model-supplied paths or endpoints."""
from dataclasses import dataclass
from pathlib import Path
import json
import re
import stat

@dataclass(frozen=True)
class Settings:
    account: str
    region: str
    model: str
    release_sha256: str

    def role(self, key):
        if key not in {"runtime", "planner", "discovery", "verifier", "deployment"}:
            raise ValueError("Unapproved role")
        return f"arn:aws:iam::{self.account}:role/heph/dev/heph-dev-{key}"

def load(path=Path("/etc/heph/settings.json"), *, require_root=True):
    st = path.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_mode & 0o022 or (require_root and st.st_uid != 0):
        raise ValueError("Settings must be a protected regular file")
    c = json.loads(path.read_text())
    if set(c) != {"account","region","model","release_sha256"}:
        raise ValueError("Unexpected settings keys")
    for key, pattern in (("account",r"[0-9]{12}"), ("region",r"[a-z]{2}-[a-z]+-[0-9]+"),
                         ("release_sha256",r"[0-9a-f]{64}"), ("model",r"[A-Za-z0-9][A-Za-z0-9.:-]{0,199}")):
        if not isinstance(c[key],str) or not re.fullmatch(pattern,c[key]):
            raise ValueError("Invalid trusted settings: " + key)
    if c["account"] == "000000000000" or c["region"].startswith("cn-"):
        raise ValueError("Invalid sandbox")
    return Settings(**c)
