#!/usr/bin/env python3
"""Require previous binary pins and every Gate 13 critical release member."""
from pathlib import Path
import sys
import tarfile
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from scripts.operations import rotate_gate06_release as base
from scripts.operations.rotate_gate12_release import inspect_release as prior
from scripts.operations.build_gate13_release import FILES
def inspect_release(release):
    sha,target=prior(release)
    seen=set()
    with tarfile.open(release,"r:gz") as tar:
        for m in tar:
            if m.name not in FILES:continue
            if m.name in seen or not m.isfile() or not 0<m.size<=1024*1024:raise ValueError("Gate13 member")
            seen.add(m.name)
    if seen!=set(FILES):raise ValueError("Gate13 release incomplete")
    return sha,target
if __name__=="__main__":sys.exit(base.main(work=ROOT/".heph/gate13",inspector=inspect_release))
