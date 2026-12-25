#!/usr/bin/python3
"""Root-only encrypted exact-plan export. No signing or deployment authority."""
import argparse
import base64
import fcntl
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from security.gate15 import capture as c,wire as w
from security.gate16.review_export import snapshot

MAX_PLAN=16*1024*1024
def plan_bytes(logfd,storefd,start,review,settings,machine,uid,expected,*,root_uid=0):
    snap=snapshot(logfd,storefd,start,review,settings,machine,uid,root_uid=root_uid)
    a=snap["metadata"]["artifact.json"];w.eq(a["plan_sha256"],expected)
    with c.directory("plans",uid,parent=storefd) as p,c.directory(a["plan_id"],uid,parent=p) as d:
        raw=c.read(d,expected+".tfplan",uid,MAX_PLAN)
    w.eq(w.sha(raw),expected);return raw

def encrypt(raw,cert,pin):
    w.need(0<len(cert)<=8192 and 0<len(raw)<=MAX_PLAN,"EXPORT_SIZE")
    w.eq(w.sha(cert),pin)
    # Authenticated CMS EnvelopedData, with the independent recipient's RSA cert.
    with tempfile.TemporaryDirectory(prefix="heph17-cert-") as t:
        path=Path(t)/"recipient.pem";path.write_bytes(cert)
        proc=subprocess.run(["/usr/bin/openssl","cms","-encrypt","-binary","-aes-256-gcm",
            "-outform","DER","-recip",str(path)],input=raw,capture_output=True,timeout=20,
            env={"PATH":"/usr/bin:/bin","LANG":"C","OPENSSL_CONF":"/dev/null"})
        w.need(proc.returncode==0 and 0<len(proc.stdout)<=MAX_PLAN+65536,"ENCRYPTION_FAILED")
        return base64.encodebytes(proc.stdout)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--start-run",required=True);p.add_argument("--review-run",required=True)
    p.add_argument("--plan-sha256",required=True)
    p.add_argument("--recipient-cert-base64",required=True);p.add_argument("--cert-sha256",required=True)
    a=p.parse_args()
    try:
        w.need(os.geteuid()==0 and ROOT==Path("/opt/heph/runtime"),"ROOT_EXPORT_REQUIRED")
        w.match(a.plan_sha256,w.HEX);w.match(a.cert_sha256,w.HEX)
        w.need(len(a.recipient_cert_base64)<=12000,"CERT_SIZE")
        cert=base64.b64decode(a.recipient_cert_base64,validate=True)
        import pwd
        uid=pwd.getpwnam("heph").pw_uid
        w.need(uid!=0,"RUNTIME_UID")
        with c.rooted_directory(Path("/var/lib/heph/gate11"),0,private=False) as base:
            fd=os.open(".operator.lock",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=base)
            try:
                st=os.fstat(fd)
                w.need(stat.S_ISREG(st.st_mode) and st.st_uid==0 and st.st_nlink==1 and not st.st_mode&0o077,"LOCK_UNSAFE")
                fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                w.need(not c.CREDENTIAL.exists() and not c.CREDENTIAL.is_symlink(),"CREDENTIAL_PRESENT")
                with c.rooted_directory(c.ROOT_LOG,0) as logs,c.rooted_directory(c.STORE,uid) as store:
                    raw=plan_bytes(logs,store,a.start_run,a.review_run,c.fixed_read(c.SETTINGS,0,16384),
                        c.fixed_read(c.MACHINE,0,256),uid,a.plan_sha256)
                encrypted=encrypt(raw,cert,a.cert_sha256)
            finally:os.close(fd)
        sys.stdout.buffer.write(encrypted);return 0
    except Exception:
        print("GATE17_ENCRYPTED_EXPORT_BLOCKED",file=sys.stderr);return 2
if __name__=="__main__":sys.exit(main())
