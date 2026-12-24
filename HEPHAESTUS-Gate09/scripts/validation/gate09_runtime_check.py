#!/usr/bin/env python3
"""Live plan-only acceptance. Two billable model calls; no workload mutation."""
import json
import signal
import sys
from core.settings import load
from core.planning_flow import run_plan
from scripts.validation.gate07_runtime_check import REQUEST

def main():
    def timeout(signum,frame):raise TimeoutError("deadline")
    signal.signal(signal.SIGALRM,timeout);signal.alarm(480)
    try:
        r,rc=run_plan(load(),REQUEST);print(json.dumps(r,indent=2))
        if (rc or r["status"]!="PLAN_VALIDATED" or
            r["stages"]!=["INTENT_VALIDATED","DISCOVERED","DESIGN_PROPOSED","MODULE_SELECTED","CONFIG_GENERATED","PLAN_VALIDATED"] or
            r["model_budget"]["attempted_calls"]!=2 or not r["model_budget"]["usage_complete"]
            or r["counts"]!={"create":1,"update":0,"delete":0,"replace":0,"read":0,"no_op":0}
            or not all(r[k] for k in ("backend_bound","terraform_executed","plan_created","state_unchanged"))
            or r["deployment_authorized"] or r["approval_granted"]):
            print("GATE09_LIVE_PLAN_FAIL");return 1
        print("GATE09_LIVE_PLAN_PASS; local unverified plan, no approval or apply");return 0
    except Exception as exc:
        print("GATE09_LIVE_PLAN_FAIL: "+type(exc).__name__,file=sys.stderr);return 1
    finally:signal.alarm(0)
if __name__=="__main__":sys.exit(main())
