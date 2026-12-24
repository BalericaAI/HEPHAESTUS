#!/usr/bin/env python3
"""Operator-only pinned upstream OPA Linux AMD64 binary download."""
import os
from pathlib import Path
import sys
import tempfile
import urllib.request
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from core.policy_gate import OPA_SHA,OPA_MAX
from core.planner_toolchain import file_sha
URL="https://github.com/open-policy-agent/opa/releases/download/v1.8.0/opa_linux_amd64_static"
def main():
    dest=ROOT/".heph/gate14/download/opa_linux_amd64_static"
    dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    try:
        if dest.exists():
            if file_sha(dest,OPA_MAX)!=OPA_SHA:raise ValueError("OPA hash")
        else:
            with tempfile.TemporaryDirectory(dir=dest.parent) as t:
                p=Path(t)/"opa";n=0
                with urllib.request.urlopen(URL,timeout=90) as resp,p.open("xb") as f:
                    while b:=resp.read(1024*1024):
                        n+=len(b)
                        if n>OPA_MAX:raise ValueError("OPA size")
                        f.write(b)
                if file_sha(p,OPA_MAX)!=OPA_SHA:raise ValueError("OPA hash")
                p.chmod(0o700);os.link(p,dest)
        print("OPA_SHA256="+OPA_SHA);print("OPA_FILE="+str(dest))
        return 0
    except Exception as exc:
        print("OPA FETCH BLOCKED: "+type(exc).__name__,file=sys.stderr);return 2
if __name__=="__main__":sys.exit(main())
