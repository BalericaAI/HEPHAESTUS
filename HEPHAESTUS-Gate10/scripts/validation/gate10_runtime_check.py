#!/usr/bin/env python3
"""Run status/start/resume in distinct CLI processes on the private runtime."""
import json
import subprocess
import sys
from scripts.validation.gate07_runtime_check import REQUEST

def invoke(cmd,thread=None,raw=None):
    argv=["/usr/local/bin/heph",cmd]+(["--thread",thread] if thread else [])
    p=subprocess.run(argv,input=raw or b"",stdout=subprocess.PIPE,stderr=None,timeout=485,check=False)
    r=json.loads(p.stdout)
    print(json.dumps(r),flush=True)
    if p.returncode:raise RuntimeError("workflow command failed")
    return r

def main():
    try:
        r=invoke("workflow-start",raw=REQUEST)
        thread=r["thread_id"]
        if (r["status"]!="PLAN_VALIDATED" or not r["resume_required"] or r["pending_node"]!="review"
            or r["model_node_attempts"]!=2 or r["plan_node_attempts"]!=1 or not r["model_usage"]["usage_complete"]
            or r["counts"]!={"create":1,"update":0,"delete":0,"replace":0,"read":0,"no_op":0}):
            raise RuntimeError("start failed")
        if invoke("workflow-status",thread)!=r:raise RuntimeError("checkpoint mismatch")
        a=invoke("workflow-resume",thread)
        if (a["status"]!="AWAITING_APPROVAL" or a["resume_required"] or a["pending_node"] is not None
            or a["model_node_attempts"]!=2 or a["plan_node_attempts"]!=1 or a["approval_granted"] or a["deployment_authorized"]
            or any(a[k]!=r[k] for k in ("thread_id","plan_id","plan_sha256","config_sha256","receipt_sha256","counts","model_usage"))):
            raise RuntimeError("resume failed")
        if invoke("workflow-resume",thread)!=a or invoke("workflow-status",thread)!=a:
            raise RuntimeError("terminal mismatch")
        print("GATE10_LIVE_EXECUTIVE_PASS; no authorization or workload apply")
        return 0
    except Exception as exc:
        print("GATE10_LIVE_EXECUTIVE_FAIL: "+type(exc).__name__,file=sys.stderr);return 1
if __name__=="__main__":sys.exit(main())
