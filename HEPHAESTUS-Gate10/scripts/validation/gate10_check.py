#!/usr/bin/env python3
"""Run Gate 10 offline checks with real LangGraph/SQLite and mocked external ports."""
import json
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
if __name__=="__main__":
    suite=unittest.TestLoader().discover(str(ROOT/"tests/unit"),pattern="test_gate10.py")
    r=unittest.TextTestRunner(verbosity=2).run(suite)
    if r.wasSuccessful() and r.testsRun:
        print(json.dumps({"status":"GATE10_OFFLINE_PASS","tests":r.testsRun,"real_langgraph":True,
                          "real_sqlite":True,"aws_called":False,"live_terraform_plan":False,"deployment_authorized":False}))
        sys.exit(0)
    sys.exit(1)
