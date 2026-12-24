#!/usr/bin/env python3
"""Operator builds a fresh content-addressed Linux release; no AWS calls."""
import argparse
import hashlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from core.contract_io import canonical_bytes,parse_contract
from core.request_boundary import ApprovedTarget
from tools.aws.discovery import CANONICAL_OWNER
from scripts.operations.build_gate04_release import SHA,URL,FILES,digest

ADDITIONS=[
    "core/contract_io.py","core/correlation.py","core/request_boundary.py",
    "core/workflow_contract.py","core/discovery_session.py",
    "schemas/__init__.py","schemas/common.py","schemas/request.py","schemas/inventory.py",
    "schemas/desired_state.py","schemas/module_selection.py","schemas/plan.py",
    "schemas/evidence.py","schemas/workflow_state.py",
    "agents/discovery_agent.py","tools/aws/discovery.py",
    "runtime/gate05-requirements.lock","scripts/validation/gate06_runtime_check.py",
]
LOCKS=["runtime/requirements.lock","runtime/gate05-requirements.lock"]

def build(target_file):
    with target_file.open("rb") as f:raw=f.read(16385)
    if len(raw)>16384:raise ValueError("target too large")
    t=parse_contract(ApprovedTarget,raw)
    if t.ami_owner_id!=CANONICAL_OWNER:raise ValueError("wrong AMI owner")
    # Require the exact CLI patch to have been applied, or a reviewed equivalent.
    if '"discover"' not in (ROOT/"heph.py").read_text():raise ValueError("Gate 06 CLI patch missing")
    base=ROOT/".heph/gate06";base.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="heph6-") as d:
        tmp=Path(d);stage=tmp/"release";stage.mkdir()
        for name in FILES+ADDITIONS:
            src=ROOT/name; dest=stage/name
            if not src.is_file() or src.is_symlink():raise ValueError("source missing/unsafe")
            dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dest)
        config=stage/"config";config.mkdir()
        (config/"gate06.target.json").write_bytes(canonical_bytes(t))
        cmd=["uv","pip","install","--target",str(stage/"vendor"),"--python-platform","x86_64-manylinux2014",
             "--python-version","3.12","--require-hashes","--only-binary",":all:",
             "--index-url","https://pypi.org/simple"]
        for lock in LOCKS:cmd.extend(["-r",str(ROOT/lock)])
        subprocess.run(cmd,check=True)
        zipped=tmp/"terraform.zip"
        with urllib.request.urlopen(URL,timeout=60) as resp,zipped.open("wb") as out:shutil.copyfileobj(resp,out)
        if digest(zipped)!=SHA:raise ValueError("Terraform archive checksum mismatch")
        (stage/"bin").mkdir()
        with zipfile.ZipFile(zipped) as z,(stage/"bin/terraform").open("wb") as f:
            with z.open("terraform") as source:shutil.copyfileobj(source,f)
        (stage/"bin/terraform").chmod(0o755)
        archive=tmp/"release.tar.gz"
        with tarfile.open(archive,"w:gz") as tar:
            for p in sorted(stage.rglob("*")):
                if p.is_symlink():raise ValueError("symlink in release")
                if "__pycache__" in p.parts:continue
                tar.add(p,arcname=p.relative_to(stage),recursive=False)
        sha=digest(archive);dest=base/(sha+".tar.gz")
        if archive.stat().st_size>150*1024*1024:raise ValueError("archive too large")
        with dest.open("xb") as f,archive.open("rb") as source:shutil.copyfileobj(source,f)
        dest.chmod(0o600)
        print("RELEASE_SHA256="+sha);print("RELEASE_FILE="+str(dest))

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--target-file",type=Path,required=True)
    try:build(ap.parse_args().target_file)
    except Exception as e:
        print("BUILD FAILED: "+type(e).__name__,file=sys.stderr);sys.exit(1)
