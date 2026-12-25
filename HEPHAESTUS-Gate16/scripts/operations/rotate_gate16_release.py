#!/usr/bin/env python3
"""Require exact Gate16 root review export, no authority private code in runtime."""
from pathlib import Path
import sys,tarfile
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from scripts.operations import rotate_gate06_release as base
from scripts.operations.rotate_gate15_release import inspect_release as prior
from scripts.operations.build_gate16_release import FILES

def inspect_release(release):
    sha,target=prior(release)
    seen=set()
    with tarfile.open(release,"r:gz") as tar:
        for m in tar:
            if m.name in {"scripts/operations/gate16_mandate.py","scripts/operations/gate16_authority.py",
                          "scripts/operations/gate16_live.py","schemas/approval.py"}:
                raise ValueError("Off-host authority source in runtime")
            if m.name not in FILES:continue
            if m.name in seen or not m.isfile() or not 0<m.size<=1024*1024:raise ValueError("Gate16 member")
            with tar.extractfile(m) as f:raw=f.read()
            if raw!=(ROOT/m.name).read_bytes():raise ValueError("Gate16 source differs")
            seen.add(m.name)
    if seen!=set(FILES):raise ValueError("Gate16 release incomplete")
    return sha,target
if __name__=="__main__":sys.exit(base.main(work=ROOT/".heph/gate16",inspector=inspect_release))
