#!/usr/bin/env python3
"""Pack the exact reviewed Git catalog bytes and pin into the Gate 08 release."""
import argparse
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from core.contract_io import canonical_bytes
from scripts.operations.catalog_revision import reviewed_catalog,PREFIX
from scripts.operations.build_gate06_release import build
from scripts.operations.build_gate07_release import FILES as GATE07_FILES
FILES=("schemas/catalog.py","core/catalog.py","core/catalog_flow.py","agents/terraform_agent.py",
       "scripts/validation/gate08_runtime_check.py")
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--target-file",required=True,type=Path)
    ap.add_argument("--catalog-revision",required=True,help="Full independently reviewed Git commit SHA")
    a=ap.parse_args()
    try:
        if '"render"' not in (ROOT/"heph.py").read_text():raise ValueError("CLI patch missing")
        catalog=reviewed_catalog(ROOT,a.catalog_revision)
        packed={PREFIX+k:v for k,v in catalog.files}
        packed["config/gate08.catalog-pin.json"]=canonical_bytes(catalog.pin)
        print("CATALOG_REVISION="+catalog.pin.revision,flush=True)
        print("CATALOG_SHA256="+catalog.pin.catalog_sha256,flush=True)
        print("MODULE_SHA256="+catalog.pin.module_sha256,flush=True)
        build(a.target_file,gate="gate08",additional_files=GATE07_FILES+FILES,generated_files=packed)
        return 0
    except Exception as exc:
        print("BUILD STOPPED: "+type(exc).__name__,file=sys.stderr);return 1
if __name__=="__main__":sys.exit(main())
