#!/usr/bin/env python3
"""Operator workstation only; fixed HTTPS HashiCorp source, exact approved ZIP hash."""
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import urllib.request
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from core.planner_toolchain import PROVIDER_NAME,PROVIDER_SHA,PROVIDER_MAX,check_provider
from core.catalog import LOCK
URL="https://releases.hashicorp.com/terraform-provider-aws/6.66.0/"+PROVIDER_NAME
def main():
    try:
        dest=ROOT/".heph/gate09/provider";dest.mkdir(parents=True,exist_ok=True)
        p=dest/PROVIDER_NAME
        lock=(ROOT/"infra/terraform/catalog"/LOCK).read_bytes()
        if p.exists() or p.is_symlink():
            check_provider(p,lock);print("VERIFIED_EXISTING_PROVIDER="+str(p));return 0
        with tempfile.TemporaryDirectory(dir=dest) as t:
            tmp=Path(t)/PROVIDER_NAME;h=hashlib.sha256();n=0
            with urllib.request.urlopen(URL,timeout=90) as r,tmp.open("xb") as f:
                if r.geturl()!=URL:raise ValueError("unexpected redirect")
                while b:=r.read(1024*1024):
                    n+=len(b)
                    if n>PROVIDER_MAX:raise ValueError("provider too large")
                    h.update(b);f.write(b)
            if h.hexdigest()!=PROVIDER_SHA:raise ValueError("provider digest")
            check_provider(tmp,lock);tmp.chmod(0o600)
            os.link(tmp,p) # exclusive destination, no silent replacement
        print("VERIFIED_PROVIDER="+str(p));return 0
    except Exception as exc:
        print("PROVIDER FETCH STOPPED: "+type(exc).__name__,file=sys.stderr);return 1
if __name__=="__main__":sys.exit(main())
