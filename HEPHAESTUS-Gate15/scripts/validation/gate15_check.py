#!/usr/bin/env python3
"""Offline Gate15 evidence lab: real signatures and I/O, fixture cloud and plans."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/"tests/unit"))
from scripts.operations.gate15_ledger import OPENSSL

def main():
    try:
        version=subprocess.run([OPENSSL,"version"],capture_output=True,text=True,check=True,timeout=5).stdout.splitlines()[0]
        suite=unittest.defaultTestLoader.discover(str(ROOT/"tests/unit"),pattern="test_gate15.py")
        result=unittest.TextTestRunner(verbosity=2).run(suite)
        if not result.wasSuccessful() or not result.testsRun:return 2
        print(json.dumps({"status":"GATE15_OFFLINE_EVIDENCE_PASS","tests":result.testsRun,"openssl":version,
                          "actual_ed25519":True,"real_langgraph_fixture":True,"cloud_and_terraform_mocked":True,
                          "live_root_capture":False,"approval_granted":False,"deployment_authorized":False}))
        return 0
    except (OSError,subprocess.SubprocessError,IndexError):
        print("GATE15_CHECK_BLOCKED",file=sys.stderr);return 2
if __name__=="__main__":sys.exit(main())
