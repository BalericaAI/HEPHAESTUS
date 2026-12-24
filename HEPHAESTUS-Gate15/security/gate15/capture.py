"""Trusted root collector: fixed paths and bounded descriptor-relative I/O.

Root never executes a plan, imports agent packages, accesses AWS or signs.
The operator lock already held by launch spans capture. Audit bytes originate
from a same-UID daemon, not an independent kernel audit source.
"""
import contextlib
import os
from pathlib import Path
import stat
from security.gate15 import wire as w

ROOT_LOG=Path("/var/log/heph/gate11")
STORE=Path("/var/lib/heph/gate09")
SETTINGS=Path("/etc/heph/settings.json")
MACHINE=Path("/etc/machine-id")
CREDENTIAL=Path("/run/heph-gate13/runtime-credentials.json")
MARKER="gate15-run.json"

@contextlib.contextmanager
def directory(path,uid,*,parent=None,private=True,logging_parent=False):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_DIRECTORY|os.O_CLOEXEC,dir_fd=parent)
    try:
        s=os.fstat(fd)
        mask=0o077 if private else 0o022
        if logging_parent and s.st_mode&0o020:
            # Ubuntu may make /var/log root:syslog group-writable. Only that
            # system group (or root) is trusted here, not any runtime UID/GID.
            import grp
            try:trusted={0,grp.getgrnam("syslog").gr_gid}
            except KeyError:trusted={0}
            w.need(uid==0 and s.st_gid in trusted,"LOGGING_PARENT_GROUP")
            mask=0o002
        w.need(s.st_uid==uid and not(s.st_mode&mask),"DIRECTORY_OWNER")
        yield fd
    finally:os.close(fd)

@contextlib.contextmanager
def rooted_directory(path,uid,root_uid=0,*,private=True):
    # Traverse every ancestor without symlinks. Only the final directory may
    # belong to the agent. Fixed absolute path in production.
    path=Path(path)
    w.need(path.is_absolute() and ".." not in path.parts,"DIRECTORY_PATH")
    with contextlib.ExitStack() as stack:
        fd=stack.enter_context(directory("/",root_uid,private=False))
        for i,name in enumerate(path.parts[1:]):
            final=i==len(path.parts)-2
            fd=stack.enter_context(directory(name,uid if final else root_uid,parent=fd,private=final and private,
                        logging_parent=path.parts[:i+2]==("/", "var", "log")))
        yield fd

def fingerprint(st):
    return (st.st_dev,st.st_ino,st.st_uid,st.st_mode,st.st_nlink,st.st_size,st.st_mtime_ns,st.st_ctime_ns)

def read(fd,name,uid,limit,*,private=True,nonempty=True):
    w.need("/" not in name and name not in (".",".."),"FILE_NAME")
    f=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=fd)
    with os.fdopen(f,"rb") as source:
        st=os.fstat(source.fileno())
        w.need(stat.S_ISREG(st.st_mode) and st.st_uid==uid and st.st_nlink==1 and
               not(st.st_mode&(0o077 if private else 0o022)) and
               int(nonempty)<=st.st_size<=limit,"FILE_UNSAFE")
        raw=source.read(limit+1)
        w.need(len(raw)==st.st_size and fingerprint(st)==fingerprint(os.fstat(source.fileno())),"FILE_CHANGED")
        return raw

def fixed_read(path,uid,limit):
    # /etc is root-controlled, non-private; do not accept symlink substitution.
    with directory(path.parent,uid,private=False) as fd:return read(fd,path.name,uid,limit,private=False)

def log_snapshot(fd,uid):
    raw={k:read(fd,k,uid,v,nonempty=k not in ("workflow.stderr","server.log")) for k,v in w.LOG_LIMITS.items()}
    d=w.load(raw["decision.json"]);g=w.load(raw["gate13.json"])
    w.eq(d["status"],"GATE11_PROBE_PASS");w.eq(d["approval_granted"],False);w.eq(d["deployment_authorized"],False)
    w.need(type(d["denials_observed"]) is list and {"terraform_args","file","socket"}<=set(d["denials_observed"]),"DENIAL_OBSERVATION")
    w.eq(g["status"],"GATE13_PROBE_PASS")
    for k in ("approval_granted","deployment_authorized","tls_interception"):w.eq(g[k],False)
    from security.gate13.enforcement import REQUIRED_AGENT,REQUIRED_PROXY
    for k,required in (("agent_counter_deltas",REQUIRED_AGENT),("proxy_counter_deltas",REQUIRED_PROXY)):
        w.keys(g[k],required)
        for name,minimum in required.items():w.integer(g[k][name],minimum,2**64-1)
    return raw,{k:{"sha256":w.sha(v),"bytes":len(v)} for k,v in raw.items()}

def plan_snapshot(fd,uid,c,settings):
    with directory("plans",uid,parent=fd) as p, directory(c["plan_id"],uid,parent=p) as d:
        binary=c["plan_sha256"]+".tfplan"
        expected=set(w.PLAN_FILES)|{binary}
        w.need(set(os.listdir(d))==expected,"PLAN_FILE_SET")
        raw={n:read(d,n,uid,512*1024) for n in w.PLAN_FILES}
        objects={n:w.load(v,512*1024,canonical=True) for n,v in raw.items()}
        hashes={n:w.sha(v[:-1]) for n,v in raw.items()}
        hashes["plan"]=w.sha(read(d,binary,uid,16*1024*1024))
        w.need(set(os.listdir(d))==expected,"PLAN_FILE_SET_CHANGED")
    r,a,s,m,sel=(objects[n] for n in ("receipt.json","artifact.json","summary.json","config-manifest.json","module-selection.json"))
    w.eq(hashes["plan"],c["plan_sha256"]);w.eq(hashes["receipt.json"],c["receipt_sha256"])
    w.eq(hashes["config-manifest.json"],c["config_sha256"])
    for obj in (r,a,s,sel):
        w.eq(obj["request_id"],c["request_id"]);w.eq(obj["trace_id"],c["trace_id"])
        w.eq(obj["scope"],{"account_id":settings["account"],"region":settings["region"],"environment":"dev"})
    for obj in (r,a,s):w.eq(obj["plan_id"],c["plan_id"])
    for k,v in (("plan_sha256",c["plan_sha256"]),("config_sha256",c["config_sha256"]),("summary_sha256",hashes["summary.json"]),
                ("module_selection_sha256",hashes["module-selection.json"]),("artifact_key","plans/"+c["plan_id"]+"/"+binary)):
        w.eq(a[k],v)
    w.eq(m["module_selection_sha256"],hashes["module-selection.json"])
    w.eq(r["artifact_sha256"],hashes["artifact.json"])
    w.eq(r["bound_config_sha256"],c["config_sha256"]);w.eq(r["release_sha256"],settings["release_sha256"])
    w.eq(r["created_at"],a["created_at"]);w.eq(r["catalog_revision"],a["source_commit"]);w.eq(r["catalog_revision"],sel["catalog_revision"])
    w.eq(r["state_unchanged"],True);w.eq(r["integrity"],"LOCAL_UNVERIFIED");w.eq(r["deployment_authorized"],False)
    w.eq(s["counts"],{"create":1,"update":0,"delete":0,"replace":0,"read":0,"no_op":0})
    pol=r["policy"];w.eq(w.sha(w.canon(pol)),c["policy_receipt_sha256"])
    for k,v in (("plan_id",c["plan_id"]),("plan_sha256",c["plan_sha256"]),("config_sha256",c["config_sha256"]),
                ("release_sha256",settings["release_sha256"]),("selection_sha256",hashes["module-selection.json"]),
                ("policy_bundle_sha256",c["policy_bundle_sha256"]),("checkov_passed",w.CHECKS),("opa_allow",True),
                ("decision","PASS"),("integrity","LOCAL_UNVERIFIED"),("deployment_authorized",False)):
        w.eq(pol[k],v)
    w.match(r["empty_state_identity_sha256"],w.HEX)
    return hashes,r["empty_state_identity_sha256"]

def observe(logfd,storefd,runid,argv,uid,settings_raw,machine_raw,*,root_uid=0):
    w.match(runid,w.RUN)
    settings=w.load(settings_raw,16384)
    w.match(settings["release_sha256"],w.HEX)
    w.match(machine_raw.decode("ascii").strip(),w.CHAIN)
    raw,logs=log_snapshot(logfd,root_uid)
    c=w.status(raw["workflow.stdout"],argv[0])
    if argv[0]=="workflow-resume":w.eq(argv,["workflow-resume","--thread",c["thread_id"]])
    else:w.eq(argv,["workflow-start"])
    files,state=plan_snapshot(storefd,uid,c,settings)
    record={"schema":"HEPH-GATE15-RUN-1","run_id":runid,"command":argv[0],"observed_at":w.now(),
            "host_sha256":w.sha(machine_raw.strip()),"release_sha256":settings["release_sha256"],"settings_sha256":w.sha(settings_raw),
            "claims":c,"files":files,"logs":logs,"state_identity_sha256":state,
            "authority":"NO_APPROVAL_NO_DEPLOYMENT","provenance":"ROOT_CAPTURE_OF_LOCAL_CLAIMS_NOT_REMOTE_ATTESTATION"}
    return w.run_record(record,argv[0])

def write_marker(fd,record):
    # Marker created only after successful root supervisor cleanup. Incomplete
    # marker (e.g. power loss) cannot parse; never overwritten.
    f=os.open(MARKER,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=fd)
    with os.fdopen(f,"wb") as out:
        out.write(w.canon(record)+b"\n");out.flush();os.fsync(out.fileno())
    os.fsync(fd)

def capture(reportdir,argv,uid):
    w.need(os.geteuid()==0 and reportdir.parent==ROOT_LOG,"ROOT_CAPTURE_REQUIRED")
    w.need(not CREDENTIAL.exists() and not CREDENTIAL.is_symlink(),"CREDENTIAL_STILL_PRESENT")
    with rooted_directory(ROOT_LOG,0) as parent, directory(reportdir.name,0,parent=parent) as fd, rooted_directory(STORE,uid) as store:
        record=observe(fd,store,reportdir.name,argv,uid,fixed_read(SETTINGS,0,16384),fixed_read(MACHINE,0,256))
        write_marker(fd,record)
