#!/usr/bin/python3
"""Install the host boundary before Pipelock or the operator entry is available."""
import os
from pathlib import Path
import subprocess
import sys
R=Path("/opt/heph/runtime")
def main():
    if os.geteuid()!=0:raise RuntimeError("root required")
    src=R/"security/gate13/heph-gate13-firewall.service"
    dest=Path("/etc/systemd/system/heph-gate13-firewall.service")
    fd=os.open(dest,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o644)
    with os.fdopen(fd,"wb") as f:
        os.fchmod(f.fileno(),0o644);f.write(src.read_bytes())
    subprocess.run(["/usr/bin/systemctl","daemon-reload"],check=True)
    subprocess.run(["/usr/bin/systemctl","enable","--now",dest.name],check=True)
    subprocess.run(["/usr/bin/python3","-I","-B",str(R/"security/gate13/firewall.py"),"verify"],check=True)
if __name__=="__main__":main()
