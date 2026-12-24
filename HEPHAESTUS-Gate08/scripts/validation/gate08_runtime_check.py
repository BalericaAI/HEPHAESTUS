#!/usr/bin/env python3
"""Two billable calls, live read-only discovery; no Terraform executable invoked."""
import json
import signal
import sys
from core.settings import load
from core.catalog_flow import run_render,catalog_report
from scripts.validation.gate07_runtime_check import REQUEST

def main():
    def expired(signum,frame):raise TimeoutError("runtime reasoning deadline")
    signal.signal(signal.SIGALRM,expired);signal.alarm(180)
    try:
        print(json.dumps(catalog_report()))
        report,rc=run_render(load(),REQUEST)
        print(json.dumps(report,indent=2))
        if (rc or report["status"]!="CONFIG_GENERATED"
                or report["stages"]!=["INTENT_VALIDATED","DISCOVERED","DESIGN_PROPOSED","MODULE_SELECTED","CONFIG_GENERATED"]
                or report["file_count"]!=6 or report["model_budget"]["attempted_calls"]!=2
                or not report["model_budget"]["usage_complete"]
                or any(report[x] for x in ("backend_bound","deployment_authorized","approval_granted","plan_created","terraform_executed"))):
            print("GATE08_LIVE_RENDER_FAIL");return 1
        print("GATE08_LIVE_RENDER_PASS; unbound configuration only")
        return 0
    except Exception as exc:
        print("GATE08_LIVE_RENDER_FAIL: "+type(exc).__name__,file=sys.stderr);return 1
    finally:signal.alarm(0)
if __name__=="__main__":sys.exit(main())
