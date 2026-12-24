#!/usr/bin/env python3
"""Offline Gate 07 test runner; no cloud credentials or network calls."""
import json
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
def main():
    suite=unittest.TestLoader().discover(str(ROOT/"tests/unit"),pattern="test_gate07.py")
    r=unittest.TextTestRunner(verbosity=2).run(suite)
    if not r.wasSuccessful() or not r.testsRun:return 1
    print(json.dumps({"status":"GATE07_OFFLINE_PASS","tests":r.testsRun,
        "aws_called":False,"deployment_authorized":False}))
    return 0
if __name__=="__main__":sys.exit(main())
