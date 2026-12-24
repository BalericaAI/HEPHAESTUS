#!/usr/bin/python3
"""Operator admission into a dedicated, non-delegated systemd service cgroup."""
import os
import re
import subprocess
import sys
R="/opt/heph/runtime"
SIMPLE={"identity","heartbeat","discover","reason","catalog","render","plan","workflow-start","gate11-check","gate12-check","gate13-check"}
THREAD={"workflow-status","workflow-resume"}
def valid(a):
    return (len(a)==1 and a[0] in SIMPLE or len(a)==3 and a[0] in THREAD and a[1]=="--thread" and re.fullmatch(r"wf-[a-f0-9]{32}",a[2]) is not None)
def main():
    if os.geteuid()!=0 or not valid(sys.argv[1:]):
        print("GATE13_BLOCKED: operator or arguments",file=sys.stderr);return 2
    # Static non-delegated unit prevents overlapping workloads. All descendants,
    # including separately session-leading Terraform children, stay in its cgroup.
    return subprocess.run(["/usr/bin/systemd-run","--unit=heph-gate13-run","--wait","--pipe","--collect","--quiet",
        "--property=Type=exec","--property=KillMode=control-group","--property=Delegate=no",
        "--property=NoNewPrivileges=yes","--property=RuntimeMaxSec=14min","--property=TimeoutStopSec=8s",
        "--property=SendSIGKILL=yes","--property=LimitCORE=0","--property=UMask=0077",
        "/usr/bin/python3","-I","-B",R+"/security/agentsh/launch.py",*sys.argv[1:]],
        env={"PATH":"/usr/bin:/bin","LANG":"C.UTF-8"}).returncode
if __name__=="__main__":sys.exit(main())
