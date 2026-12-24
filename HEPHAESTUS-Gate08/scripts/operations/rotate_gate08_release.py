#!/usr/bin/env python3
"""Reuse the reviewed human-only rotation; verify catalog inside archive before rotate."""
import argparse
from pathlib import Path
import sys
import tarfile
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from core.catalog import PATHS,verify_files
from core.contract_io import parse_contract
from core.request_boundary import CatalogPin
from scripts.operations.catalog_revision import PREFIX
from scripts.operations import rotate_gate06_release as previous

def inspect_release(release):
    sha,target=previous.inspect_release(release)
    names={PREFIX+x for x in PATHS}|{"config/gate08.catalog-pin.json"}
    found={}
    with tarfile.open(release,"r:gz") as tar:
        for m in tar:
            if m.name in names:
                if m.name in found or not m.isfile() or not 1<=m.size<=65536:
                    raise ValueError("invalid catalog archive member")
                found[m.name]=tar.extractfile(m).read(65537)
            elif m.name.startswith(PREFIX) and not m.isdir():
                raise ValueError("unexpected catalog archive member")
    if set(found)!=names:raise ValueError("missing catalog archive member")
    pin=parse_contract(CatalogPin,found.pop("config/gate08.catalog-pin.json"))
    verify_files({k[len(PREFIX):]:v for k,v in found.items()},pin)
    return sha,target

if __name__=="__main__":
    # Pass a dedicated validator; no global monkey patching.
    sys.exit(previous.main(work=ROOT/".heph/gate08",inspector=inspect_release))
