#!/usr/bin/env python3
"""Live positive reasoning smoke test on the private host; two billable calls."""
import json
import signal
import sys
from core.settings import load
from core.reasoning_flow import run_reason
REQUEST=b"Create one private Ubuntu 24.04 EC2 instance named heph-demo using t3.micro with 30 GiB encrypted EBS, IMDSv2 required, and monitoring enabled."

def main():
    def expired(signum,frame):raise TimeoutError("reasoning deadline")
    signal.signal(signal.SIGALRM,expired);signal.alarm(180)
    try:
        report,rc=run_reason(load(),REQUEST)
        print(json.dumps(report,indent=2))
        if (rc or report["status"]!="DESIGN_PROPOSED"
            or report["stages"]!=["INTENT_VALIDATED","DISCOVERED","DESIGN_PROPOSED"]
            or report["model_budget"]["attempted_calls"]!=2
            or not report["model_budget"]["usage_complete"]
            or report["deployment_authorized"] or report["approval_granted"] or report["plan_created"]):
            print("GATE07_LIVE_REASONING_FAIL");return 1
        print("GATE07_LIVE_REASONING_PASS; human review remains required");return 0
    except Exception as exc:
        print("GATE07_LIVE_REASONING_FAIL: "+type(exc).__name__,file=sys.stderr);return 1
    finally:signal.alarm(0)
if __name__=="__main__":sys.exit(main())
