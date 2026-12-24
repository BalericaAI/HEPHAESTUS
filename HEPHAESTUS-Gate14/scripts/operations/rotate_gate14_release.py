#!/usr/bin/env python3
"""Require prior pins, reviewed policy source, OPA binary and Checkov vendor."""
import hashlib
from pathlib import Path
import sys
import tarfile
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from scripts.operations import rotate_gate06_release as base
from scripts.operations.rotate_gate13_release import inspect_release as prior
from scripts.operations.build_gate14_release import FILES
from core.policy_gate import OPA_SHA,OPA_MAX
def inspect_release(release):
    sha,target=prior(release)
    vendor={"policy-vendor/checkov/main.py","policy-vendor/checkov-3.2.495.dist-info/METADATA"}
    expected=set(FILES)|{"bin/opa"}|vendor
    seen=set()
    with tarfile.open(release,"r:gz") as tar:
        for m in tar:
            if m.name not in expected:continue
            if m.name in seen or not m.isfile() or not 0<m.size<=(OPA_MAX if m.name=="bin/opa" else 2*1024*1024):
                raise ValueError("Gate14 member")
            with tar.extractfile(m) as f:raw=f.read()
            if m.name=="bin/opa":
                if hashlib.sha256(raw).hexdigest()!=OPA_SHA:raise ValueError("OPA pin")
            elif m.name in FILES:
                if raw!=(ROOT/m.name).read_bytes():raise ValueError("Policy source differs")
            elif m.name.endswith("/METADATA"):
                if b"Version: 3.2.495\n" not in raw:raise ValueError("Checkov version")
            seen.add(m.name)
    if seen!=expected:raise ValueError("Gate14 release incomplete")
    return sha,target
if __name__=="__main__":sys.exit(base.main(work=ROOT/".heph/gate14",inspector=inspect_release))
