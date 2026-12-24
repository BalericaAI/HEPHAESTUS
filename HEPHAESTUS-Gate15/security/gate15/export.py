#!/usr/bin/python3
"""Root-only sanitized export; no signing or cloud/API calls."""
import argparse
import fcntl
import os
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from security.gate15 import capture as c, wire as w

def load_run(parent,runid,command,uid=0):
    w.match(runid,w.RUN)
    with c.directory(runid,uid,parent=parent) as fd:
        r=w.run_record(w.load(c.read(fd,c.MARKER,uid,w.MAX_WIRE),canonical=True),command)
        w.eq(r["run_id"],runid)
        _,logs=c.log_snapshot(fd,uid)
        w.eq(r["logs"],logs)
        # Cross-check stdout again; raw stdout never leaves the host.
        w.eq(r["claims"],w.status(c.read(fd,"workflow.stdout",uid,w.LOG_LIMITS["workflow.stdout"]),command))
        return r

def export(parent,start,review,uid=0):
    return w.evidence({"schema":"HEPH-GATE15-EVIDENCE-1","start":load_run(parent,start,"workflow-start",uid),
                       "review":load_run(parent,review,"workflow-resume",uid),"approval_granted":False,
                       "deployment_authorized":False})

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--start-run",required=True);p.add_argument("--review-run",required=True)
    a=p.parse_args()
    try:
        w.need(os.geteuid()==0 and ROOT==Path("/opt/heph/runtime"),"ROOT_EXPORT_REQUIRED")
        # Same root-owned lock as the supervisor. No concurrent admitted run.
        with c.rooted_directory(Path("/var/lib/heph/gate11"),0,private=False) as parent:
            fd=os.open(".operator.lock",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
            try:
                import stat
                s=os.fstat(fd)
                w.need(stat.S_ISREG(s.st_mode) and s.st_uid==0 and s.st_nlink==1 and not s.st_mode&0o077,"LOCK_UNSAFE")
                fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                w.need(not c.CREDENTIAL.exists() and not c.CREDENTIAL.is_symlink(),"CREDENTIAL_STILL_PRESENT")
                with c.rooted_directory(c.ROOT_LOG,0) as logs:obj=export(logs,a.start_run,a.review_run)
            finally:os.close(fd)
        sys.stdout.buffer.write(w.canon(obj)+b"\n")
        return 0
    except (OSError,ValueError,KeyError,TypeError,RecursionError):
        print("GATE15_EXPORT_BLOCKED",file=sys.stderr);return 2
if __name__=="__main__":sys.exit(main())
