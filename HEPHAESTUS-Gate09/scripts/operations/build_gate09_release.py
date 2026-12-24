#!/usr/bin/env python3
"""Human-only verified provider distribution and content-addressed release."""
import argparse
import hashlib
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from core.contract_io import canonical_bytes
from core.planner_toolchain import PROVIDER_NAME,PROVIDER_REL,PROVIDER_SHA,PROVIDER_MAX,CLI_BYTES,check_provider,RELEASE_MAX
from core.catalog import LOCK
from scripts.operations.catalog_revision import reviewed_catalog,PREFIX
from scripts.operations.build_gate06_release import build
from scripts.operations.build_gate07_release import FILES as GATE07
from scripts.operations.build_gate08_release import FILES as GATE08
FILES=("core/planner_toolchain.py","core/planner_session.py","core/plan_validation.py",
       "core/planning_flow.py","agents/validation_agent.py","schemas/planner.py",
       "scripts/validation/gate09_runtime_check.py")
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--target-file",required=True,type=Path)
    p.add_argument("--catalog-revision",required=True)
    p.add_argument("--provider-zip",required=True,type=Path)
    a=p.parse_args()
    try:
        if '"plan"' not in (ROOT/"heph.py").read_text():raise ValueError("CLI patch missing")
        catalog=reviewed_catalog(ROOT,a.catalog_revision)
        check_provider(a.provider_zip,catalog.bytes_for(LOCK))
        with a.provider_zip.open("rb") as f:provider=f.read(PROVIDER_MAX+1)
        if len(provider)>PROVIDER_MAX or hashlib.sha256(provider).hexdigest()!=PROVIDER_SHA:
            raise ValueError("provider changed")
        packed={PREFIX+k:v for k,v in catalog.files}
        packed["config/gate08.catalog-pin.json"]=canonical_bytes(catalog.pin)
        packed["config/gate09.terraform.rc"]=CLI_BYTES
        packed["provider-mirror/"+PROVIDER_REL]=provider
        print("CATALOG_REVISION="+catalog.pin.revision,flush=True)
        print("PROVIDER_ZIP_SHA256="+PROVIDER_SHA,flush=True)
        build(a.target_file,gate="gate09",additional_files=GATE07+GATE08+FILES,generated_files=packed)
        return 0
    except Exception as exc:
        print("BUILD STOPPED: "+type(exc).__name__,file=sys.stderr);return 1
if __name__=="__main__":sys.exit(main())
