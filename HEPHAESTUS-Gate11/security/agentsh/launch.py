#!/usr/bin/python3
"""Root-owned operator admission and lifecycle; only unprivileged children execute."""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import secrets
import shutil
import signal
import socket
import stat
import subprocess
import sys
import time
from uuid import uuid4

R=Path("/opt/heph/runtime")
B=Path("/var/lib/heph/gate11")
G=B/"guard"
LOG=Path("/var/log/heph/gate11")
A=R/"bin/agentsh"
W=R/"bin/agentsh-unixwrap"
C=R/"security/agentsh/server.yaml"
P=R/"security/agentsh/policies/heph-gate11.yaml"
E=R/"security/agentsh/entry.py"
PIN={A:"5a0670659c0ce2c73efcc5727e92c1961b21306f97603e880a949820aeec3db8",
     W:"2bf6422ea11a73abb67ac9144fb0aadc6d6b71990e82b4bf4475e6d1b4fe003f"}
BASE=["/usr/bin/python3","-I","-B",str(E)]
SIMPLE={"identity","heartbeat","discover","reason","catalog","render","plan","workflow-start"}
THREAD={"workflow-status","workflow-resume"}
MAX_AUDIT=32*1024*1024
PROBE_KEYS={"uid_unprivileged","positive_file_io","terraform_version_allowed","forbidden_read_denied",
            "forbidden_write_denied","direct_control_socket_denied","control_key_read_denied",
            "control_key_not_in_environment","unapproved_exec_denied","terraform_apply_help_denied","descendant_checks"}

class Stop(RuntimeError):pass

def valid_args(args):
    # No arbitrary argv, paths, shells, policy names, raw CLI overrides or detail dumps.
    return (len(args)==1 and args[0] in SIMPLE|{"gate11-check"} or
        len(args)==3 and args[0] in THREAD and args[1]=="--thread" and
        re.fullmatch(r"wf-[a-f0-9]{32}",args[2]) is not None)

def capable(report):
    c=report.get("capabilities",{})
    # Strict Landlock baseline plus actual seccomp user-notify support. No shim fallback.
    return (report.get("platform")=="linux" and c.get("landlock") is True
            and c.get("seccomp_user_notify") is True and c.get("capabilities_drop") is True)

def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def root_protected(p,kind):
    s=p.lstat()
    if s.st_uid!=0 or s.st_mode&0o022 or not kind(s.st_mode):raise Stop("UNPROTECTED_RUNTIME")
def protected(p):
    for d in p.parents:root_protected(d,stat.S_ISDIR)
    root_protected(p,stat.S_ISREG)

def owned_dir(path,uid,gid):
    # Parent must be root-owned; refuse replacement/symlink. Existing directories
    # remain for operator inspection, not erased automatically.
    s=path.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid!=uid or s.st_gid!=gid or s.st_mode&0o077:
        raise Stop("UNSAFE_LAB_DIRECTORY")

def validate_probe(obj):
    return (isinstance(obj,dict) and set(obj)=={"session_id","checks"} and
            isinstance(obj["session_id"],str) and re.fullmatch(r"[A-Za-z0-9_-]{1,128}",obj["session_id"]) is not None and
            isinstance(obj["checks"],dict) and set(obj["checks"])==PROBE_KEYS and all(v is True for v in obj["checks"].values()))

def audit_observed(events,session):
    # Require independently inspected upstream event records, not just probe stdout.
    # Actual schema is agentsh v0.20.6 pkg/types/events.go.
    groups=set()
    for e in events:
        if not isinstance(e,dict) or e.get("session_id")!=session:continue
        p=e.get("policy") or {}
        if not isinstance(p,dict) or p.get("effective_decision",p.get("decision"))!="deny":continue
        f=e.get("filename","");path=e.get("path","");argv=e.get("argv",[])
        if e.get("type")=="execve" and f==str(R/"bin/terraform") and isinstance(argv,list) and "apply" in argv and "-help" in argv:
            groups.add("terraform_args")
        if e.get("source")=="seccomp" and path==str(B/"forbidden"/"canary"):groups.add("file")
        if e.get("type")=="unix_socket_op" and path==str(G/"control.sock"):groups.add("socket")
    return groups

def main(argv):
    if os.geteuid()!=0:raise Stop("OPERATOR_SUDO_REQUIRED")
    if not valid_args(argv):raise Stop("UNAPPROVED_COMMAND")
    os.umask(0o077)
    user=pwd.getpwnam("heph")
    uid,gid=user.pw_uid,user.pw_gid
    if uid==0 or gid==0:raise Stop("RUNTIME_MUST_BE_UNPRIVILEGED")
    for p in (A,W,C,P,E,R/"heph.py",R/"security/agentsh/launch.py"):protected(p)
    for p,d in PIN.items():
        if sha(p)!=d:raise Stop("AGENTSH_PIN_MISMATCH")
    root_protected(B,stat.S_ISDIR)
    owned_dir(LOG,0,0)
    lockfd=os.open(B/".operator.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        fcntl.flock(lockfd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        return supervise(argv,uid,gid)
    finally:os.close(lockfd)

def supervise(argv,uid,gid):
    global G
    root_protected(B/"guard",stat.S_ISDIR)
    for p in (B/"workspace",B/"probe-work",B/"forbidden"):owned_dir(p,uid,gid)
    runid="run-"+uuid4().hex
    G=B/"guard"/runid
    G.mkdir(mode=0o700);os.chown(G,uid,gid)
    reportdir=LOG/runid;reportdir.mkdir(mode=0o700)
    # Render only root-generated run directory into protected config; no user inputs.
    active=B/(runid+".yaml")
    active.write_text(C.read_text().replace("/var/lib/heph/gate11/guard/",str(G)+"/"))
    active.chmod(0o644)
    # No inherited proxy, AWS, Terraform, or arbitrary interpreter variables.
    env={"PATH":str(R/"bin")+":/usr/bin:/bin","HOME":str(G),"LANG":"C.UTF-8","TMPDIR":"/tmp","HEPH_GUARD_RUN":runid}
    child={"user":uid,"group":gid,"extra_groups":[],"cwd":B/"workspace"}
    def run(args,*,moreenv=None,timeout=40,**kw):
        return subprocess.run(args,env=env if moreenv is None else moreenv,timeout=timeout,
                              **child,**kw)
    # Actual capabilities evaluated as the same user that supervises the child.
    detect=run([str(A),"detect","-o","json"],capture_output=True)
    if detect.returncode!=0:raise Stop("CAPABILITY_DIAGNOSTIC_FAILED")
    (reportdir/"capabilities.json").write_bytes(detect.stdout)
    if not capable(json.loads(detect.stdout)):raise Stop("KERNEL_ENFORCEMENT_UNAVAILABLE")
    for args in ([str(A),"config","--path",str(active),"validate"],[str(A),"policy","validate",str(P)]):
        if run(args,capture_output=True).returncode:raise Stop("AGENTSH_POLICY_INVALID")
    # Do not reuse stale daemon state. Operator cleans closed runs only after inspecting logs.
    for name in ("control.sock","keys.json","audit.jsonl","sessions"):
        if (G/name).exists() or (G/name).is_symlink():raise Stop("STALE_GUARD_STATE")
    key=secrets.token_hex(32);keys=G/"keys.json"
    fd=os.open(keys,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"w") as f:
        os.fchown(f.fileno(),uid,gid)
        json.dump([{"id":"heph-operator-session","key":key,"role":"agent"}],f)
    guard=None
    # Direct stdout/stderr sink opened by root, not in agent-writable directory.
    with (reportdir/"server.log").open("xb") as log:
        try:
            guard=subprocess.Popen([str(A),"server","--config",str(active)],env=env,
                                   stdin=subprocess.DEVNULL,stdout=log,stderr=log,
                                   start_new_session=True,**child)
            deadline=time.monotonic()+25
            while True:
                if guard.poll() is not None:raise Stop("GUARD_START_FAILED")
                try:
                    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as sock:
                        sock.settimeout(1);sock.connect(str(G/"control.sock"))
                    break
                except OSError:
                    if time.monotonic()>deadline:raise Stop("GUARD_NOT_READY")
                    time.sleep(.2)
            # Verify the canary and control socket are accessible without the guard,
            # otherwise an apparent denial could be a DAC false positive.
            if run([*BASE,"baseline"],capture_output=True).returncode:raise Stop("CANARY_BASELINE_FAILED")
            wrap=[str(A),"--server","unix://"+str(G/"control.sock"),"--client-timeout","12m",
                  "wrap","--policy","heph-gate11","--root",str(B/"workspace"),"--report=false","--"]
            launch_env={**env,"TMPDIR":str(B/"probe-work"),"AGENTSH_API_KEY":key}
            probe=run([*wrap,*BASE,"probe"],moreenv=launch_env,timeout=120,capture_output=True)
            if probe.returncode:raise Stop("ENFORCEMENT_PROBE_FAILED")
            verified=json.loads(probe.stdout)
            if not validate_probe(verified):raise Stop("ENFORCEMENT_PROBE_FAILED")
            (reportdir/"probe.json").write_bytes(probe.stdout)
            # Inspect actual audit entries before permitting model/cloud processing.
            deadline=time.monotonic()+5
            while True:
                groups=collect_audit(G/"audit.jsonl",uid,verified["session_id"])
                if {"terraform_args","file","socket"}<=groups:break
                if time.monotonic()>deadline:raise Stop("DENIAL_AUDIT_MISSING")
                time.sleep(.2)
            record={"status":"GATE11_PROBE_PASS","probe_session_id":verified["session_id"],"policy_sha256":sha(P),"config_sha256":sha(active),"config_template_sha256":sha(C),
                    "denials_observed":sorted(groups),"approval_granted":False,"deployment_authorized":False,
                    "audit_integrity":"LOCAL_UNVERIFIED"}
            (reportdir/"decision.json").write_text(json.dumps(record)+"\n")
            if argv==["gate11-check"]:
                print(json.dumps(record));return 0
            if guard.poll() is not None:raise Stop("GUARD_LOST")
            # Wrap the actual Gate 10 Python process and every Terraform child.
            return run([*wrap,*BASE,"heph",*argv],moreenv=launch_env,timeout=540).returncode
        finally:
            if guard is not None:
                with contextlib.suppress(ProcessLookupError):os.killpg(guard.pid,signal.SIGTERM)
                try:guard.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    with contextlib.suppress(ProcessLookupError):os.killpg(guard.pid,signal.SIGKILL)
                    guard.wait(timeout=5)
            # Root-owned protected copy after guard exit. Raw audit is sensitive,
            # not independently signed; retain only for approved operator review.
            audit=G/"audit.jsonl"
            if audit.exists():
                raw=read_audit(audit,uid)
                (reportdir/"audit.jsonl").write_bytes(raw)
            # No auto-deletion of old sessions/locks or replay of failed workflows.
            # Keep per-run guard data until the operator explicitly resets it.
            with contextlib.suppress(FileNotFoundError):keys.unlink()
            with contextlib.suppress(FileNotFoundError):active.unlink()

def read_audit(path,uid):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=uid or s.st_nlink!=1 or s.st_size>MAX_AUDIT:
            raise Stop("UNSAFE_AUDIT")
        raw=f.read(MAX_AUDIT+1)
        if len(raw)>MAX_AUDIT:raise Stop("AUDIT_TOO_LARGE")
        return raw

def collect_audit(path,uid,session):
    try:raw=read_audit(path,uid)
    except FileNotFoundError:return set()
    events=[]
    for line in raw.splitlines():
        try:events.append(json.loads(line))
        except ValueError:continue # final incomplete write; retry bounded
    return audit_observed(events,session)

if __name__=="__main__":
    try:sys.exit(main(sys.argv[1:]))
    except (Stop,OSError,ValueError,subprocess.SubprocessError) as e:
        print("GATE11_BLOCKED: "+(str(e) if isinstance(e,Stop) else type(e).__name__),file=sys.stderr)
        sys.exit(2)
