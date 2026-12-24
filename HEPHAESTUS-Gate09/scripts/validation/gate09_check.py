#!/usr/bin/env python3
"""Offline Gate 09 tests; no AWS calls or real Terraform provider plans."""
import json
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
if __name__=="__main__":
    suite=unittest.TestLoader().discover(str(ROOT/"tests/unit"),pattern="test_gate09.py")
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if result.wasSuccessful() and result.testsRun:
        print(json.dumps({"status":"GATE09_OFFLINE_PASS","tests":result.testsRun,
            "aws_called":False,"live_terraform_plan":False,"deployment_authorized":False}))
        sys.exit(0)
    sys.exit(1)
