#!/usr/bin/env python3
"""Build a Gate 07 release using the previous reviewed hash-locked builder."""
import argparse
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.operations.build_gate06_release import build

FILES=("schemas/reasoning.py","core/reasoning_input.py","core/reasoning_flow.py",
       "integrations/bedrock/reasoning_client.py","agents/intent_agent.py","agents/architecture_agent.py",
       "scripts/validation/gate07_runtime_check.py")
if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--target-file",type=Path,required=True)
    try:
        if '"reason"' not in (ROOT/"heph.py").read_text():raise ValueError("Gate 07 CLI patch missing")
        build(ap.parse_args().target_file,gate="gate07",additional_files=FILES)
    except Exception as exc:
        print("BUILD FAILED: "+type(exc).__name__,file=sys.stderr);sys.exit(1)
