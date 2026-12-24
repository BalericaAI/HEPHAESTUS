#!/usr/bin/env python3
"""Offline Gate 08 tests; no AWS, Bedrock or Terraform subprocesses."""
import json
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
def main():
    suite=unittest.TestLoader().discover(str(ROOT/"tests/unit"),pattern="test_gate08.py")
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful() or not result.testsRun:return 1
    print(json.dumps({"status":"GATE08_OFFLINE_PASS","tests":result.testsRun,
        "aws_called":False,"terraform_executed":False,"deployment_authorized":False}))
    return 0
if __name__=="__main__":sys.exit(main())
