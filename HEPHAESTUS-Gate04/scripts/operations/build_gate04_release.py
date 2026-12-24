#!/usr/bin/env python3
"""Trusted operator build: verified wheels and pinned Linux Terraform archive."""
from pathlib import Path
import hashlib
import shutil
import subprocess
import tempfile
import tarfile
import zipfile
import urllib.request
import os
import sys

ROOT=Path(__file__).resolve().parents[2]
SHA="56a5d12f47cbc1c6bedb8f5426ae7d5df984d1929572c24b56f4c82e9f9bf709"
URL="https://releases.hashicorp.com/terraform/1.14.8/terraform_1.14.8_linux_amd64.zip"
FILES=["heph.py","core/identity.py","core/settings.py","core/session.py","core/errors.py",
       "integrations/bedrock/client.py","scripts/validation/gate04_runtime_check.py",
       "pyproject.toml","runtime/requirements.lock"]

def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def build():
    # Workstation must use approved package registry and verified uv installation.
    base=ROOT/".heph/gate04"
    base.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="heph4-") as d:
        temp=Path(d); stage=temp/"release"; stage.mkdir()
        for name in FILES:
            p=stage/name;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,p)
        subprocess.run(["uv","pip","install","--target",str(stage/"vendor"),"--python-platform","x86_64-manylinux2014",
                        "--python-version","3.12","--require-hashes","--only-binary",":all:",
                        "--index-url","https://pypi.org/simple","-r",str(ROOT/"runtime/requirements.lock")],check=True)
        zipped=temp/"tf.zip"
        with urllib.request.urlopen(URL,timeout=60) as r,zipped.open("wb") as f:
            shutil.copyfileobj(r,f)
        if digest(zipped)!=SHA:raise RuntimeError("Terraform archive checksum mismatch")
        (stage/"bin").mkdir()
        with zipfile.ZipFile(zipped) as z,(stage/"bin/terraform").open("wb") as f:
            with z.open("terraform") as src:shutil.copyfileobj(src,f)
        (stage/"bin/terraform").chmod(0o755)
        archive=temp/"release.tar.gz"
        with tarfile.open(archive,"w:gz") as tar:
            for p in sorted(stage.rglob("*")):
                if p.is_symlink():raise RuntimeError("Symlink in release")
                if "__pycache__" in p.parts:continue
                tar.add(p,arcname=p.relative_to(stage),recursive=False)
        sha=digest(archive);dest=base/f"{sha}.tar.gz"
        if archive.stat().st_size>150*1024*1024:raise RuntimeError("Release exceeds 150 MiB")
        if dest.exists():raise RuntimeError("Release already exists; verify existing digest")
        shutil.copyfile(archive,dest);dest.chmod(0o600)
        print("RELEASE_SHA256="+sha);print("RELEASE_FILE="+str(dest))
if __name__=="__main__":
    try:build()
    except Exception as exc:
        print("Build failed: "+type(exc).__name__,file=sys.stderr);sys.exit(1)
