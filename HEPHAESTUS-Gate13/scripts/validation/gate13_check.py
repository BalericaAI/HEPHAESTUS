#!/usr/bin/env python3
"""Offline structural regression, not kernel acceptance; never install host rules."""
import argparse,json,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from security.gate13.firewall import render
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--render-fixture",type=Path,help="Write review-only nft text using dummy UIDs")
    a=p.parse_args()
    if a.render_fixture:
        with a.render_fixture.open("x") as f:f.write(render(1101,1102))
    suite=unittest.TestLoader().discover(str(ROOT/"tests/unit"),pattern="test_gate13.py")
    r=unittest.TextTestRunner(verbosity=2).run(suite)
    if not r.wasSuccessful():return 2
    print(json.dumps({"status":"GATE13_OFFLINE_PASS","tests":r.testsRun,"live_kernel":False,"live_aws":False,"deployment_authorized":False}))
    return 0
if __name__=="__main__":sys.exit(main())
