#!/usr/bin/env python3
"""Offline authority lab: native signatures, real journal, fixture cloud."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.operations.gate15_ledger import OPENSSL

def main():
    try:
        version=subprocess.run([OPENSSL,"version"],capture_output=True,text=True,check=True,timeout=5).stdout.splitlines()[0]
        suite=unittest.defaultTestLoader.discover(str(ROOT/"tests/unit"),pattern="test_gate16.py")
        result=unittest.TextTestRunner(verbosity=2).run(suite)
        if not result.wasSuccessful() or result.testsRun<60:return 2
        print(json.dumps({"status":"GATE16_OFFLINE_AUTHORITY_PASS","tests":result.testsRun,"openssl":version,
                          "actual_ed25519":True,"real_journal":True,"real_langgraph_fixture":True,
                          "aws_and_terraform_mocked":True,"live_aws_review":False,
                          "live_approval_granted":False,"deployment_authorized":False,"apply_permitted":False}))
        return 0
    except (OSError,subprocess.SubprocessError,IndexError):
        print("GATE16_CHECK_BLOCKED",file=sys.stderr);return 2
if __name__=="__main__":sys.exit(main())
