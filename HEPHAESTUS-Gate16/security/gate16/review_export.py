#!/usr/bin/python3
"""Root-only point-in-time review export for the separate Gate16 authority.

No signing, AWS credentials, mutation, checkpoint read or execution.
"""
import argparse
import fcntl
import os
from pathlib import Path
import stat
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from security.gate15 import capture as c, export as e, wire as w
METADATA=("artifact.json","summary.json","receipt.json","module-selection.json","config-manifest.json")

def snapshot(logfd,storefd,start,review,settings_raw,machine_raw,uid,*,root_uid=0):
    ev=e.export(logfd,start,review,root_uid)
    r=ev["review"];claims=r["claims"]
    settings=w.load(settings_raw,16384)
    w.eq(r["host_sha256"],w.sha(machine_raw.strip()))
    w.eq(r["settings_sha256"],w.sha(settings_raw));w.eq(r["release_sha256"],settings["release_sha256"])
    files,state=c.plan_snapshot(storefd,uid,claims,settings)
    w.eq(files,r["files"]);w.eq(state,r["state_identity_sha256"])
    # Read exact metadata again and bind each to previously reviewed hashes.
    # No raw binary, raw logs, scanner output, credential, inventory or prompt.
    with c.directory("plans",uid,parent=storefd) as p,c.directory(claims["plan_id"],uid,parent=p) as d:
        metadata={}
        for name in METADATA:
            raw=c.read(d,name,uid,512*1024)
            metadata[name]=w.load(raw,512*1024,canonical=True)
            w.eq(w.sha(raw[:-1]),files[name])
        # Recheck binary after metadata read.
        w.eq(w.sha(c.read(d,claims["plan_sha256"]+".tfplan",uid,16*1024*1024)),files["plan"])
    obj={"schema":"HEPH-GATE16-REVIEW-1","captured_at":w.now(),
         "evidence_sha256":w.sha(w.canon(ev)+b"\n"),"metadata":metadata,
         "host_sha256":r["host_sha256"],"release_sha256":r["release_sha256"],
         "settings_sha256":r["settings_sha256"],"thread_id":claims["thread_id"],
         "approval_granted":False,"deployment_authorized":False}
    w.need(len(w.canon(obj))+1<=w.MAX_WIRE,"REVIEW_TOO_LARGE")
    return obj

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--start-run",required=True);p.add_argument("--review-run",required=True)
    a=p.parse_args()
    try:
        w.need(os.geteuid()==0 and ROOT==Path("/opt/heph/runtime"),"ROOT_EXPORT_REQUIRED")
        import pwd
        uid=pwd.getpwnam("heph").pw_uid
        w.need(uid!=0,"RUNTIME_UID")
        with c.rooted_directory(Path("/var/lib/heph/gate11"),0,private=False) as base:
            fd=os.open(".operator.lock",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=base)
            try:
                st=os.fstat(fd)
                w.need(stat.S_ISREG(st.st_mode) and st.st_uid==0 and st.st_nlink==1 and not st.st_mode&0o077,"LOCK_UNSAFE")
                fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                w.need(not c.CREDENTIAL.exists() and not c.CREDENTIAL.is_symlink(),"CREDENTIAL_STILL_PRESENT")
                with c.rooted_directory(c.ROOT_LOG,0) as logs,c.rooted_directory(c.STORE,uid) as store:
                    obj=snapshot(logs,store,a.start_run,a.review_run,c.fixed_read(c.SETTINGS,0,16384),c.fixed_read(c.MACHINE,0,256),uid)
            finally:os.close(fd)
        sys.stdout.buffer.write(w.canon(obj)+b"\n");return 0
    except (OSError,ValueError,KeyError,TypeError,RecursionError):
        print("GATE16_REVIEW_EXPORT_BLOCKED",file=sys.stderr);return 2
if __name__=="__main__":sys.exit(main())
