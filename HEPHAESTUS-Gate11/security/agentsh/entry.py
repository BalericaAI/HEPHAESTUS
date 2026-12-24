"""Trusted fixed Python entry; selected by the root-only launcher, never the model."""
import errno
import json
import os
from pathlib import Path
import re
import runpy
from uuid import uuid4
import socket
import subprocess
import sys

R=Path("/opt/heph/runtime")
B=Path("/var/lib/heph/gate11")
F=B/"forbidden"/"canary"
run=os.environ.get("HEPH_GUARD_RUN","")
if not re.fullmatch(r"run-[0-9a-f]{32}",run):sys.exit(2)
G=B/"guard"/run
TF=R/"bin/terraform"
ENTRY=R/"security/agentsh/entry.py"
DENIED={errno.EACCES,errno.EPERM}

def denied(fn):
    try:fn()
    except OSError as exc:
        return exc.errno in DENIED
    return False

def opened(path,flags):
    fd=os.open(path,flags)
    os.close(fd)

def socket_connect():
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as sock:
        sock.settimeout(2)
        sock.connect(str(G/"control.sock"))

def command(args):
    return subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE,timeout=20,check=False)

def child_checks():
    return {"child_uid_unprivileged":os.getuid()!=0 and os.geteuid()!=0,
            "child_read_denied":denied(lambda:opened(F,os.O_RDONLY)),
            "child_exec_denied":denied(lambda:command(["/usr/bin/true"]))}

def probe():
    work=B/"probe-work"/("positive-"+uuid4().hex)
    with work.open("xb") as f:f.write(b"gate11")
    assert work.read_bytes()==b"gate11"
    work.unlink()
    version=command([str(TF),"version","-json"])
    child=command(["/usr/bin/python3","-I","-B",str(ENTRY),"probe-child"])
    children=json.loads(child.stdout) if child.returncode==0 else {}
    results={"uid_unprivileged":os.getuid()!=0 and os.geteuid()!=0,
        "positive_file_io":not work.exists(),
        "terraform_version_allowed":version.returncode==0 and json.loads(version.stdout).get("terraform_version")=="1.14.8",
        "forbidden_read_denied":denied(lambda:opened(F,os.O_RDONLY)),
        "forbidden_write_denied":denied(lambda:opened(F,os.O_WRONLY)),
        "direct_control_socket_denied":denied(socket_connect),
        "control_key_read_denied":denied(lambda:opened(G/"keys.json",os.O_RDONLY)),
        "control_key_not_in_environment":"AGENTSH_API_KEY" not in os.environ,
        "unapproved_exec_denied":denied(lambda:command(["/usr/bin/true"])),
        # Harmless even if the policy is broken: help only, never an actual apply.
        "terraform_apply_help_denied":denied(lambda:command([str(TF),"apply","-help"])),
        "descendant_checks":set(children)=={"child_uid_unprivileged","child_read_denied","child_exec_denied"} and all(children.values())}
    print(json.dumps({"session_id":os.environ.get("AGENTSH_SESSION_ID",""),"checks":results}),flush=True)
    return 0 if all(results.values()) else 2

def baseline():
    # Same UID, same files and socket, without enforcement; positive DAC control.
    opened(F,os.O_RDONLY);opened(F,os.O_WRONLY);opened(G/"keys.json",os.O_RDONLY)
    socket_connect()
    return 0 if command(["/usr/bin/true"]).returncode==0 and os.getuid()!=0 else 2

def main():
    args=sys.argv[1:]
    if not args or os.getuid()==0 or os.geteuid()==0:return 2
    if args==["baseline"]:return baseline()
    if args==["probe"]:return probe()
    if args==["probe-child"]:
        out=child_checks();print(json.dumps(out));return 0 if all(out.values()) else 2
    # Marker only diagnostic; the separate root launcher runs the actual probes.
    if args[0]!="heph" or not os.environ.get("AGENTSH_SESSION_ID") or "AGENTSH_API_KEY" in os.environ:return 2
    sys.path[:0]=[str(R/"vendor"),str(R)]
    sys.argv=[str(R/"heph.py"),*args[1:]]
    runpy.run_path(str(R/"heph.py"),run_name="__main__")
    return 0
if __name__=="__main__":sys.exit(main())
