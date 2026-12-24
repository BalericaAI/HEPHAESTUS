#!/usr/bin/env python3
"""Extends the Gate 11 rotation inspector with exact Pipelock binary pin."""
import hashlib
from pathlib import Path
import sys
import tarfile
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from scripts.operations import rotate_gate06_release as base
from scripts.operations.rotate_gate11_release import inspect_release as prior
from scripts.operations.pipelock_release import BINARY_SHA,MAX
def inspect_release(release):
    sha,target=prior(release)
    seen=False
    with tarfile.open(release,"r:gz") as tar:
        for m in tar:
            if m.name!="bin/pipelock":continue
            if seen or not m.isfile() or not 0<m.size<=MAX:raise ValueError("Pipelock member")
            with tar.extractfile(m) as f:
                if hashlib.file_digest(f,"sha256").hexdigest()!=BINARY_SHA:raise ValueError("Pipelock pin")
            seen=True
    if not seen:raise ValueError("Missing Pipelock")
    return sha,target
if __name__=="__main__":sys.exit(base.main(work=ROOT/".heph/gate12",inspector=inspect_release))
