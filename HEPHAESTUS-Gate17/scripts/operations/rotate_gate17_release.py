#!/usr/bin/env python3
"""Require exact Gate17 encrypted plan export, no authority private code in runtime."""
from pathlib import Path
import sys,tarfile
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from scripts.operations import rotate_gate06_release as base
from scripts.operations.rotate_gate16_release import inspect_release as prior
from scripts.operations.build_gate17_release import FILES

def inspect_release(release):
    sha,target=prior(release)
    seen=set()
    with tarfile.open(release,"r:gz") as tar:
        for m in tar:
            if m.name in {"scripts/operations/gate17_execute.py","scripts/operations/gate17_authority.py",
                          "scripts/operations/gate17_live.py","scripts/operations/gate17_toolchain.py",
                          "scripts/operations/gate17_role.py","scripts/operations/install_gate17_toolchain.py","schemas/execution.py"}:
                raise ValueError("Off-host authority source in runtime")
            if m.name not in FILES:continue
            if m.name in seen or not m.isfile() or not 0<m.size<=1024*1024:raise ValueError("Gate17 member")
            with tar.extractfile(m) as f:raw=f.read()
            if raw!=(ROOT/m.name).read_bytes():raise ValueError("Gate17 source differs")
            seen.add(m.name)
    if seen!=set(FILES):raise ValueError("Gate17 release incomplete")
    return sha,target
if __name__=="__main__":sys.exit(base.main(work=ROOT/".heph/gate17",inspector=inspect_release))
