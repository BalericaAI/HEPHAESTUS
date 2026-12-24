#!/usr/bin/env python3
"""Run as heph on private host after Gate 04 regression checks."""
import json
import signal
import sys
from core.settings import load
from agents.discovery_agent import discover
EXPECTED={"vpc":1,"subnet":2,"route_table":2,"security_group":1,"ec2":0,"ebs":0,"ami":1}

def main():
    def expired(signum,frame):raise TimeoutError("diagnostic deadline")
    signal.signal(signal.SIGALRM,expired);signal.alarm(115)
    try:
        report,rc=discover(load())
        print(json.dumps(report,indent=2))
        if (rc or report["resource_counts"]!=EXPECTED or report["edge_count"]!=5
            or report["subnet_route_classes"]!={"PRIVATE":2,"PUBLIC":0,"UNKNOWN":0}
            or report["security_group_ingress_classes"]!={"NONE":1,"RESTRICTED":0,"PUBLIC":0,"UNKNOWN":0}):
            print("GATE06_LIVE_BASELINE_FAIL");return 1
        if any(x["status"]!=("SKIPPED_NO_INSTANCES" if k=="describe_volumes" else "COMPLETE")
               for k,x in report["coverage"].items()):
            return 1
        print("GATE06_LIVE_DISCOVERY_PASS; independent operator review required");return 0
    except Exception as exc:
        print("GATE06_LIVE_DISCOVERY_FAIL: "+type(exc).__name__,file=sys.stderr);return 1
    finally:signal.alarm(0)
if __name__=="__main__":sys.exit(main())
