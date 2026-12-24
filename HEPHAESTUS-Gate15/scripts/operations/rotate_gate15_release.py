#!/usr/bin/env python3
"""Require prior pins and exact reviewed root capture/control-path source."""
from pathlib import Path
import sys
import tarfile
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from scripts.operations import rotate_gate06_release as base
from scripts.operations.rotate_gate14_release import inspect_release as prior
from scripts.operations.build_gate15_release import FILES

def inspect_release(release):
    sha,target=prior(release)
    expected=set(FILES)|{"security/agentsh/launch.py","core/executive.py","heph.py"}
    # No signing code, keys or ledger in the runtime release.
    seen=set()
    with tarfile.open(release,"r:gz") as tar:
        for m in tar:
            if m.name=="scripts/operations/gate15_ledger.py":raise ValueError("Custodian code in agent runtime")
            if m.name not in expected:continue
            if m.name in seen or not m.isfile() or not 0<m.size<=1024*1024:raise ValueError("Gate15 member")
            with tar.extractfile(m) as f:raw=f.read()
            if raw!=(ROOT/m.name).read_bytes():raise ValueError("Gate15 source differs")
            seen.add(m.name)
    if seen!=expected:raise ValueError("Gate15 release incomplete")
    return sha,target
if __name__=="__main__":sys.exit(base.main(work=ROOT/".heph/gate15",inspector=inspect_release))
