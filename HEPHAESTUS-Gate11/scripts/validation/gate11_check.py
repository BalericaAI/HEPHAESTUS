#!/usr/bin/env python3
"""Actual upstream compiler validation + offline launch tests. No live cloud."""
import argparse
import json
from pathlib import Path
import sys
import subprocess
import unittest
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from scripts.operations.agentsh_release import BINARIES
from core.planner_toolchain import file_sha
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--agentsh-dir",type=Path,required=True);a=ap.parse_args()
    binary=(a.agentsh_dir/"agentsh").resolve()
    for name,sha in BINARIES.items():
        if file_sha(a.agentsh_dir/name,80*1024*1024)!=sha:raise ValueError("Pin mismatch")
    for argv in (["config","--path",str(ROOT/"security/agentsh/server.yaml"),"validate"],["policy","validate",str(ROOT/"security/agentsh/policies/heph-gate11.yaml")]):
        subprocess.run([str(binary),*argv],timeout=20,check=True)
    suite=unittest.TestLoader().discover(str(ROOT/"tests/unit"),pattern="test_gate11.py")
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():return 2
    print(json.dumps({"status":"GATE11_OFFLINE_PASS","tests":result.testsRun,"actual_agentsh_compiler":True,
                      "live_kernel_enforcement":False,"deployment_authorized":False}))
    return 0
if __name__=="__main__":sys.exit(main())
