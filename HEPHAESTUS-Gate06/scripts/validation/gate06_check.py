#!/usr/bin/env python3
"""Offline contract/SDK test runner; does not contact AWS."""
import json
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
def main():
    suite=unittest.TestLoader().discover(str(ROOT/"tests/unit"),pattern="test_gate06.py")
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful() or result.testsRun==0:return 1
    print(json.dumps({"status":"GATE06_OFFLINE_PASS","tests":result.testsRun,
                      "aws_called":False,"deployment_authorized":False}))
    return 0
if __name__=="__main__":sys.exit(main())
