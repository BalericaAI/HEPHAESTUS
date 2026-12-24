#!/usr/bin/env python3
"""Verify the packed provider and reviewed catalog before human release rotation."""
import hashlib
from pathlib import Path
import sys
import tarfile
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from scripts.operations import rotate_gate06_release as base
from scripts.operations.rotate_gate08_release import inspect_release as catalog_inspect
from core.planner_toolchain import PROVIDER_REL,PROVIDER_SHA,PROVIDER_MAX,CLI_BYTES

def inspect_release(release):
    sha,target=catalog_inspect(release)
    provider="provider-mirror/"+PROVIDER_REL
    cli="config/gate09.terraform.rc"
    seen=set()
    with tarfile.open(release,"r:gz") as tar:
        for m in tar:
            if m.name in {provider,cli}:
                if m.name in seen or not m.isfile() or not 0<m.size<=PROVIDER_MAX:raise ValueError("provider member")
                seen.add(m.name)
                with tar.extractfile(m) as f:
                    if m.name==cli:
                        if m.size!=len(CLI_BYTES) or f.read()!=CLI_BYTES:raise ValueError("CLI config")
                    elif hashlib.file_digest(f,"sha256").hexdigest()!=PROVIDER_SHA:raise ValueError("provider digest")
            elif m.name.startswith("provider-mirror/") and not m.isdir():raise ValueError("extra provider")
    if seen!={provider,cli}:raise ValueError("missing provider")
    return sha,target

if __name__=="__main__":sys.exit(base.main(work=ROOT/".heph/gate09",inspector=inspect_release))
