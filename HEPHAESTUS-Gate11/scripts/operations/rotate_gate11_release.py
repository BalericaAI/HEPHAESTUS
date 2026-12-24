#!/usr/bin/env python3
"""Verify exact provider, catalog and AgentSH binary pins before rotation."""
import hashlib
from pathlib import Path
import sys
import tarfile
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from scripts.operations import rotate_gate06_release as base
from scripts.operations.rotate_gate09_release import inspect_release as prior
from scripts.operations.agentsh_release import BINARIES,MAX
def inspect_release(release):
    sha,target=prior(release)
    found=set();required={"bin/"+n:d for n,d in BINARIES.items()}
    with tarfile.open(release,"r:gz") as tar:
        for m in tar:
            if m.name not in required:continue
            if m.name in found or not m.isfile() or not 0<m.size<=MAX:raise ValueError("AgentSH binary member")
            with tar.extractfile(m) as f:
                if hashlib.file_digest(f,"sha256").hexdigest()!=required[m.name]:raise ValueError("AgentSH binary pin")
            found.add(m.name)
    if found!=required.keys():raise ValueError("Missing AgentSH binary")
    return sha,target
if __name__=="__main__":sys.exit(base.main(work=ROOT/".heph/gate11",inspector=inspect_release))
