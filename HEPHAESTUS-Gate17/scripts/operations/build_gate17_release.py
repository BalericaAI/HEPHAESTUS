#!/usr/bin/env python3
"""Gate 17 root-only encrypted plan export release builder."""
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
from scripts.operations.build_gate09_release import FILES as GATE09
from scripts.operations.build_gate10_release import FILES as GATE10
from scripts.operations.agentsh_release import unpack
from scripts.operations.pipelock_release import unpack as unpack_pipelock
from scripts.operations.build_gate11_release import FILES as GATE11
from scripts.operations.build_gate12_release import FILES as GATE12
from scripts.operations.build_gate13_release import FILES as GATE13
from scripts.operations.build_gate14_release import FILES as GATE14
from scripts.operations.build_gate15_release import FILES as GATE15
from core.policy_gate import OPA_SHA,OPA_MAX
from core.planner_toolchain import file_sha
from scripts.operations.build_gate16_release import FILES as GATE16
FILES=("security/gate17/plan_export.py",)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--target-file",required=True,type=Path)
    p.add_argument("--catalog-revision",required=True)
    p.add_argument("--provider-zip",required=True,type=Path)
    p.add_argument("--agentsh-archive",required=True,type=Path)
    p.add_argument("--pipelock-archive",required=True,type=Path)
    p.add_argument("--opa",required=True,type=Path)
    a=p.parse_args()
    try:
        if '"workflow-start"' not in (ROOT/"heph.py").read_text():raise ValueError("CLI patch missing")
        catalog=reviewed_catalog(ROOT,a.catalog_revision)
        check_provider(a.provider_zip,catalog.bytes_for(LOCK))
        with a.provider_zip.open("rb") as f:provider=f.read(PROVIDER_MAX+1)
        if len(provider)>PROVIDER_MAX or hashlib.sha256(provider).hexdigest()!=PROVIDER_SHA:
            raise ValueError("provider changed")
        packed={PREFIX+k:v for k,v in catalog.files}
        packed["config/gate08.catalog-pin.json"]=canonical_bytes(catalog.pin)
        packed["config/gate09.terraform.rc"]=CLI_BYTES
        packed["provider-mirror/"+PROVIDER_REL]=provider
        packed.update(unpack(a.agentsh_archive))
        packed.update(unpack_pipelock(a.pipelock_archive))
        if file_sha(a.opa,OPA_MAX)!=OPA_SHA:raise ValueError("OPA pin mismatch")
        packed["bin/opa"]=a.opa.read_bytes()
        if hashlib.sha256(packed["bin/opa"]).hexdigest()!=OPA_SHA:raise ValueError("OPA changed")
        print("CATALOG_REVISION="+catalog.pin.revision,flush=True)
        print("PROVIDER_ZIP_SHA256="+PROVIDER_SHA,flush=True)
        build(a.target_file,gate="gate17",additional_files=GATE07+GATE08+GATE09+GATE10+GATE11+GATE12+GATE13+GATE14+GATE15+GATE16+FILES,generated_files=packed)
        return 0
    except Exception as exc:
        print("BUILD STOPPED: "+type(exc).__name__,file=sys.stderr);return 1
if __name__=="__main__":sys.exit(main())
