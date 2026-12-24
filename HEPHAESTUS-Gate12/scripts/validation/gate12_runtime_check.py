#!/usr/bin/env python3
"""Human root acceptance; real guarded CLI separate processes; two billable calls."""
import json
import os
import subprocess
import sys
REQUEST=b"Create one private Ubuntu 24.04 EC2 instance named heph-demo using t3.micro with 30 GiB encrypted EBS, IMDSv2 required, and monitoring enabled."
def guarded(args,raw=None):
    p=subprocess.run(["/usr/local/bin/heph",*args],input=raw or b"",capture_output=True,timeout=690)
    if p.returncode:raise RuntimeError("Guarded command failed")
    r=json.loads(p.stdout)
    print(json.dumps(r),flush=True)
    return r
def main():
    if os.geteuid()!=0:return 2
    try:
        probe=guarded(["gate12-check"])
        if probe["status"]!="GATE12_PROBE_PASS":raise RuntimeError("Probe")
        first=guarded(["workflow-start"],REQUEST)
        if first["status"]!="PLAN_VALIDATED" or first["model_node_attempts"]!=2 or first["plan_node_attempts"]!=1:raise RuntimeError("Start")
        t=first["thread_id"]
        last=guarded(["workflow-resume","--thread",t])
        if last["status"]!="AWAITING_APPROVAL" or last["approval_granted"] or last["deployment_authorized"]:raise RuntimeError("Resume")
        if any(first[k]!=last[k] for k in ("thread_id","plan_id","request_id","trace_id","plan_sha256","receipt_sha256","config_sha256","model_node_attempts","plan_node_attempts")):raise RuntimeError("Mismatch")
        print("GATE12_LIVE_MEDIATION_PASS; scoped proxy/scan coverage, no apply")
        return 0
    except (RuntimeError,ValueError,KeyError,subprocess.SubprocessError):
        print("GATE12_LIVE_ACCEPTANCE_BLOCKED",file=sys.stderr);return 2
if __name__=="__main__":sys.exit(main())
