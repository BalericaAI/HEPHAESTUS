#!/usr/bin/env python3
"""Human-only synthetic render into an exclusive ignored fixture directory."""
import argparse
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from agents.terraform_agent import render
from core.catalog import MODULE,LOCK,TF_FILES
from core.contract_io import canonical_bytes
from scripts.operations.catalog_revision import reviewed_catalog
from scripts.validation.gate05_demo import build_fixture,NOW

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--catalog-revision",required=True)
    a=p.parse_args()
    try:
        catalog=reviewed_catalog(ROOT,a.catalog_revision)
        target,_,states=build_fixture()
        s=states[2]
        result=render(s.request,s.inventory,s.desired_state,target=target,catalog=catalog,now=NOW)
        work=ROOT/".heph/gate08/fixture"
        work.mkdir(mode=0o700,parents=True,exist_ok=False)
        def write(name,data):
            f=work/name;f.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            with f.open("xb") as out:out.write(data)
            f.chmod(0o600)
        for k,v in result.files:write("config/"+k,v)
        write("render-manifest.json",canonical_bytes(result.manifest)+b"\n")
        write("module-selection.json",canonical_bytes(result.selection)+b"\n")
        for f in TF_FILES:write("module-test/"+f,catalog.bytes_for(MODULE+f))
        write("module-test/"+LOCK,catalog.bytes_for(LOCK))
        write("module-test/tests/reference.tftest.hcl",catalog.bytes_for(MODULE+"tests/reference.tftest.hcl"))
        print("SYNTHETIC_FIXTURE_ONLY: "+str(work.relative_to(ROOT)))
        print("CONFIG_SHA256="+result.config_sha256)
        return 0
    except Exception as exc:
        print("FIXTURE STOPPED: "+type(exc).__name__+"; do not overwrite an existing fixture",file=sys.stderr);return 1
if __name__=="__main__":sys.exit(main())
