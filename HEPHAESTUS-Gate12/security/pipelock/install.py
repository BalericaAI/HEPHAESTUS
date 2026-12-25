#!/usr/bin/python3
"""One-time root-controlled boot installation, after verified release extraction."""
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import secrets
import subprocess
import sys
R=Path("/opt/heph/runtime")
sys.path.insert(0,str(R/"security/pipelock"))
from policy import config
PIN="0bb5fdc67f6aca37504dda50bb522c408e816ce39fa1f72337fecc8ddc40fa44"
def exclusive(path,data,mode,gid=0):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode)
    with os.fdopen(fd,"wb") as f:
        os.fchown(f.fileno(),0,gid);os.fchmod(f.fileno(),mode);f.write(data)
def main():
    if os.geteuid()!=0:raise RuntimeError("root required")
    os.umask(0o077)
    h=pwd.getpwnam("heph");p=pwd.getpwnam("heph-pipe")
    if h.pw_uid==p.pw_uid or p.pw_uid==0 or h.pw_gid==p.pw_gid:raise RuntimeError("distinct identity required")
    b=R/"bin/pipelock"
    with b.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=PIN:raise RuntimeError("Pipelock pin mismatch")
    cfg=json.loads(Path("/etc/heph/settings.json").read_text())
    secret=secrets.token_hex(32)
    cd=Path("/etc/heph/pipelock")
    cd.mkdir(mode=0o750);os.chown(cd,0,p.pw_gid);cd.chmod(0o750)
    # Root-generated receipt-signing key; service group may read, agent may not.
    key=cd/"receipt-signing.key"
    subprocess.run([str(b),"signing","key","generate","--purpose","receipt-signing","--out",str(key)],check=True,stdout=subprocess.DEVNULL)
    os.chown(key,0,p.pw_gid);key.chmod(0o640)
    exclusive(cd/"config.json",(json.dumps(config(cfg["account"],cfg["region"],secret),indent=2)+"\n").encode(),0o640,p.pw_gid)
    exclusive(Path("/etc/heph/pipelock-scan-token"),(secret+"\n").encode(),0o640,h.pw_gid)
    service=Path("/etc/systemd/system/heph-pipelock.service")
    exclusive(service,(R/"security/pipelock/heph-pipelock.service").read_bytes(),0o644)
    subprocess.run(["/usr/bin/systemctl","daemon-reload"],check=True)
    subprocess.run(["/usr/bin/systemctl","enable","--now","heph-pipelock.service"],check=True)
    subprocess.run(["/usr/bin/systemctl","is-active","--quiet","heph-pipelock.service"],check=True)
    print("Gate12 proxy service started; runtime probes still required")
if __name__=="__main__":main()
