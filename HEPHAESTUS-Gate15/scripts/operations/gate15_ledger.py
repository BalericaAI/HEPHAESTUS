#!/usr/bin/env python3
"""OFF-HOST ONLY: Ed25519 evidence custody, not authorization to deploy."""
import argparse
import contextlib
import fcntl
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from security.gate15 import wire as w
OPENSSL="/usr/bin/openssl"
DOMAIN=b"HEPHAESTUS\0GATE15\0EVIDENCE-CUSTODY\0V1\0"
ED25519_SPKI=bytes.fromhex("302a300506032b6570032100")
MAX_RECORDS=10000

def command(args,*,input=None):
    # No terminal/passphrase prompt, inherited OpenSSL config, or network.
    p=subprocess.run([OPENSSL,*args],input=input if input is not None else b"",
                     capture_output=True,timeout=10,env={"PATH":"/usr/bin:/bin","LANG":"C","OPENSSL_CONF":"/dev/null"})
    w.need(p.returncode==0,"CRYPTO_FAILURE")
    return p.stdout

def key_der(public):
    raw=command(["pkey","-pubin","-in",str(public),"-outform","DER"])
    w.need(len(raw)==44 and raw.startswith(ED25519_SPKI),"ED25519_KEY_REQUIRED")
    return raw

def public_pin(public):return w.sha(key_der(public))

def crypto(payload,der,*,signature=None,private=None):
    msg=DOMAIN+w.canon(w.record_payload(payload))
    with tempfile.TemporaryDirectory(prefix="heph15-crypto-") as tmp:
        d=Path(tmp);(d/"message").write_bytes(msg);(d/"public.der").write_bytes(der)
        if private is not None:
            signature=command(["pkeyutl","-sign","-rawin","-inkey",str(private),"-in",str(d/"message")])
        w.need(type(signature) is bytes and len(signature)==64,"SIGNATURE_SIZE")
        (d/"signature").write_bytes(signature)
        command(["pkeyutl","-verify","-rawin","-pubin","-keyform","DER","-inkey",str(d/"public.der"),
                 "-in",str(d/"message"),"-sigfile",str(d/"signature")])
        return signature

def read_file(path,limit=w.MAX_WIRE,*,dirfd=None,private=False):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=dirfd)
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno())
        w.need(stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid() and st.st_nlink==1 and
               0<st.st_size<=limit and not(st.st_mode&(0o077 if private else 0o022)),"INPUT_FILE_UNSAFE")
        raw=f.read(limit+1)
        after=os.fstat(f.fileno())
        w.need(len(raw)==st.st_size and (st.st_size,st.st_mtime_ns,st.st_ctime_ns)==(after.st_size,after.st_mtime_ns,after.st_ctime_ns),"INPUT_CHANGED")
        return raw

@contextlib.contextmanager
def ledger(path):
    # Operator-controlled parent; no shared writable directory. Lock covers
    # verification and one atomic append; no half-written accepted record.
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        s=os.fstat(fd);w.need(s.st_uid==os.getuid() and not s.st_mode&0o077,"LEDGER_DIRECTORY")
        lock=os.open(".lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,0o600,dir_fd=fd)
        try:
            st=os.fstat(lock);w.need(stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid() and not st.st_mode&0o077 and st.st_nlink==1,"LEDGER_LOCK")
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);yield fd
        finally:os.close(lock)
    finally:os.close(fd)

def correlation(ev):
    a,b=ev["start"],ev["review"]
    return {a["claims"]["thread_id"],a["claims"]["plan_id"],a["claims"]["request_id"],a["claims"]["trace_id"],a["run_id"],b["run_id"]}

def verify(fd,der,key_pin,chain_id,expected_head):
    w.match(chain_id,w.CHAIN);w.match(expected_head,w.HEX);w.match(key_pin,w.HEX);w.eq(w.sha(der),key_pin)
    names=sorted(set(os.listdir(fd))-{".lock"})
    w.need(len(names)<=MAX_RECORDS,"LEDGER_LIMIT")
    previous=w.ZERO;seen=set();last=None
    for i,name in enumerate(names,1):
        w.eq(name,f"{i:08d}.json")
        raw=read_file(name,dirfd=fd,private=True)
        envelope=w.load(raw,canonical=True);w.keys(envelope,("payload","signature_hex"))
        payload=w.record_payload(envelope["payload"])
        w.match(envelope["signature_hex"],r"[0-9a-f]{128}")
        for k,v in (("chain_id",chain_id),("sequence",i),("previous_sha256",previous),("key_sha256",key_pin)):w.eq(payload[k],v)
        if last is not None:w.need(last<=payload["sealed_at"],"CHAIN_CLOCK_ORDER")
        # Custodian clock is not an independently trusted timestamp.
        w.need(payload["evidence"]["review"]["observed_at"]<=payload["sealed_at"],"SEAL_BEFORE_CAPTURE")
        corr=correlation(payload["evidence"])
        w.need(not corr&seen,"REPLAY")
        crypto(payload,der,signature=bytes.fromhex(envelope["signature_hex"]))
        seen|=corr;previous=w.sha(raw);last=payload["sealed_at"]
    w.eq(previous,expected_head)
    return len(names),previous,seen,last

def write_record(fd,name,raw):
    # Fixed temp pathname deliberately blocks further operations after a
    # crash until an authorized custodian investigates; no silent recovery.
    temp=".pending"
    out=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=fd)
    with os.fdopen(out,"wb") as f:f.write(raw);f.flush();os.fsync(f.fileno())
    # link is exclusive; never replace existing record. fsync directory.
    os.link(temp,name,src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
    os.unlink(temp,dir_fd=fd);os.fsync(fd)

def append(fd,der,key_pin,chain_id,head,ev,private,release,host):
    w.evidence(ev);w.match(release,w.HEX);w.match(host,w.HEX)
    w.eq(ev["start"]["release_sha256"],release);w.eq(ev["start"]["host_sha256"],host)
    n,previous,seen,last=verify(fd,der,key_pin,chain_id,head)
    w.need(n<MAX_RECORDS and not correlation(ev)&seen,"REPLAY_OR_LIMIT")
    # Require private key outside the chain; caller keeps it offline and
    # under custody. OpenSSL reads the key; script never copies it to ledger.
    read_file(private,65536,private=True)
    sealed=w.now()
    w.need(ev["review"]["observed_at"]<=sealed and (last is None or last<=sealed),"SEAL_CLOCK")
    payload=w.record_payload({"schema":"HEPH-GATE15-CHAIN-1","chain_id":chain_id,"sequence":n+1,
        "previous_sha256":previous,"key_sha256":key_pin,"sealed_at":sealed,"evidence":ev})
    sig=crypto(payload,der,private=private)
    raw=w.canon({"payload":payload,"signature_hex":sig.hex()})+b"\n"
    w.need(len(raw)<=w.MAX_WIRE,"RECORD_LIMIT")
    write_record(fd,f"{n+1:08d}.json",raw)
    new_head=w.sha(raw)
    verify(fd,der,key_pin,chain_id,new_head)
    return n+1,new_head

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="action",required=True)
    pin=sub.add_parser("key-pin");pin.add_argument("--public-key",required=True,type=Path)
    for name in ("verify","append"):
        cmd=sub.add_parser(name)
        cmd.add_argument("--ledger",required=True,type=Path);cmd.add_argument("--public-key",required=True,type=Path)
        cmd.add_argument("--key-sha256",required=True);cmd.add_argument("--chain-id",required=True)
        cmd.add_argument("--expected-head",required=True)
        if name=="append":
            cmd.add_argument("--private-key",required=True,type=Path);cmd.add_argument("--evidence",required=True,type=Path)
            cmd.add_argument("--release-sha256",required=True);cmd.add_argument("--host-sha256",required=True)
    a=p.parse_args()
    try:
        if a.action=="key-pin":print(public_pin(a.public_key));return 0
        der=key_der(a.public_key)
        with ledger(a.ledger) as fd:
            if a.action=="append":
                w.need(not a.private_key.resolve().is_relative_to(a.ledger.resolve()),"KEY_IN_LEDGER")
                ev=w.evidence(w.load(read_file(a.evidence),canonical=True))
                n,head=append(fd,der,a.key_sha256,a.chain_id,a.expected_head,ev,a.private_key,a.release_sha256,a.host_sha256)
            else:n,head,_,_=verify(fd,der,a.key_sha256,a.chain_id,a.expected_head)
        print(w.canon({"status":"EVIDENCE_CHAIN_VERIFIED","sequence":n,"head_sha256":head,
                      "chain_id":a.chain_id,"key_sha256":a.key_sha256,"approval_granted":False,
                      "deployment_authorized":False}).decode("ascii"));return 0
    except (OSError,ValueError,KeyError,TypeError,RecursionError,subprocess.SubprocessError):
        print("GATE15_LEDGER_BLOCKED",file=sys.stderr);return 2
if __name__=="__main__":sys.exit(main())
