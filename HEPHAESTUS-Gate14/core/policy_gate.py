"""Fixed local Checkov + OPA plan admission. Never a cloud call, LLM or apply."""
import hashlib
import json
import os
from pathlib import Path
import selectors
import signal
import stat
import sys
import subprocess
import tempfile
import time
from core.contract_io import ContractRejected,digest
from core.plan_validation import decode,ADDRESS
from core.catalog import protected
from schemas.policy import PolicyReceipt,CHECK_IDS,CHECKOV_VERSION,OPA_VERSION,POLICY_VERSION

R=Path("/opt/heph/runtime")
OPA_SHA="1359b1bff233fc0a290066e864c75b8158e52756319757b6854df467fe7fc146"
OPA_MAX=80*1024*1024
MAX_OUTPUT=2*1024*1024
FILES=("security/gate14/policy.rego","security/gate14/checkov_entry.py",
       "security/gate14/checkov.yml","runtime/gate14-checkov.lock")
OPA_ARGS=("eval","--strict","--strict-builtin-errors","--format=json",
          "--data",str(R/"security/gate14/policy.rego"),"--input","gate14-input.json","data.heph.gate14.decision")
OPA_IDS=frozenset(("HEPH-001-PLAN-SCOPE","HEPH-002-TARGET","HEPH-003-NETWORK","HEPH-004-STORAGE",
                     "HEPH-005-IMDS","HEPH-006-MONITORING","HEPH-007-FORBIDDEN-FIELD","HEPH-008-TAGS"))
class PolicyDenied(ContractRejected):pass
class PolicyEngineError(ContractRejected):pass
def sha(raw):return hashlib.sha256(raw).hexdigest()
def read_pin(path,limit):
    s=path.lstat()
    if not stat.S_ISREG(s.st_mode) or not 0<s.st_size<=limit:raise PolicyEngineError("POLICY_ENGINE_FAILURE")
    with path.open("rb") as f:raw=f.read(limit+1)
    if len(raw)!=s.st_size:raise PolicyEngineError("POLICY_ENGINE_FAILURE")
    return sha(raw)
def bundle(root=R,*,require_root=True):
    """Deployment uses release-protected paths; local tests explicitly inject fixtures."""
    root=Path(root)
    try:
        for relative in (*FILES,"bin/opa","policy-vendor"):
            path=root/relative
            if require_root:
                for parent in path.parents:protected(parent,directory=True,require_root=True)
                protected(path,directory=relative=="policy-vendor",require_root=True)
        if read_pin(root/"bin/opa",OPA_MAX)!=OPA_SHA or not os.access(root/"bin/opa",os.X_OK):
            raise PolicyEngineError("POLICY_ENGINE_FAILURE")
        entries={file:read_pin(root/file,1024*1024) for file in FILES}
        entries["bin/opa"]=OPA_SHA
        return sha(json.dumps(entries,sort_keys=True,separators=(",",":")).encode())
    except (OSError,ContractRejected) as exc:
        raise PolicyEngineError("POLICY_ENGINE_FAILURE") from None

def scope(selection):
    p=selection.parameters;q=p.requested
    return {"ami":p.ami_id,"subnet_id":p.subnet_id,"security_group_id":p.security_group_id,
            "instance_type":q.instance_type,"ebs_size_gb":q.ebs_size_gb,
            "tags":{"Name":q.name,"Project":"HEPHAESTUS","Environment":"dev",
                    "ManagedBy":"Terraform","Module":"aws.ec2.private"}}

def env(work):
    return {"PATH":"/usr/bin:/bin","HOME":str(work),"TMPDIR":str(work),"LANG":"C.UTF-8",
            "AWS_EC2_METADATA_DISABLED":"true","AWS_CONFIG_FILE":"/dev/null","AWS_SHARED_CREDENTIALS_FILE":"/dev/null",
            "BC_SKIP_MAPPING":"true","CHECKOV_MAX_RUNNERS":"1","CHECKOV_MAX_WORKERS":"1",
            "CHECKOV_SKIP_DOWNLOAD":"true","CHECKOV_SKIP_RESULTS_UPLOAD":"true"}

def process(argv,work,timeout):
    """Capture bounded output, kill whole process group on timeout or overflow."""
    end=time.monotonic()+timeout
    try:
        p=subprocess.Popen(argv,cwd=work,env=env(work),stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True,close_fds=True)
    except OSError:raise PolicyEngineError("POLICY_ENGINE_FAILURE") from None
    streams={p.stdout:bytearray(),p.stderr:bytearray()}
    try:
        with selectors.DefaultSelector() as sel:
            for f in streams:sel.register(f,selectors.EVENT_READ)
            while sel.get_map():
                remaining=end-time.monotonic()
                if remaining<=0:raise PolicyEngineError("POLICY_ENGINE_FAILURE")
                for key,_ in sel.select(remaining):
                    b=os.read(key.fileobj.fileno(),65536)
                    if not b:sel.unregister(key.fileobj);continue
                    streams[key.fileobj].extend(b)
                    if sum(len(x) for x in streams.values())>MAX_OUTPUT:raise PolicyEngineError("POLICY_ENGINE_FAILURE")
            rc=p.wait(timeout=max(.01,end-time.monotonic()))
        return rc,bytes(streams[p.stdout])
    except BaseException:
        try:os.killpg(p.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        p.wait(timeout=5)
        raise
    finally:p.stdout.close();p.stderr.close()

def parse_output(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_OUTPUT:raise PolicyEngineError("POLICY_ENGINE_FAILURE")
    try:return decode(raw)
    except (ContractRejected,TypeError,ValueError):raise PolicyEngineError("POLICY_ENGINE_FAILURE") from None

def checkov_result(rc,raw):
    """4 exact findings, correct address/version, no omissions/suppressions/errors."""
    if rc not in (0,1):raise PolicyEngineError("POLICY_ENGINE_FAILURE")
    try:
        d=parse_output(raw);s=d["summary"];r=d["results"]
        if d["check_type"]!="terraform_plan" or s["checkov_version"]!=CHECKOV_VERSION:
            raise ValueError()
        if any(type(s[k]) is not int for k in ("passed","failed","skipped","parsing_errors","resource_count")):
            raise ValueError()
        p,f=r["passed_checks"],r["failed_checks"]
        if not isinstance(p,list) or not isinstance(f,list) or r["skipped_checks"]!=[] or r["parsing_errors"]!=[]:
            raise ValueError()
        if (s["passed"],s["failed"],s["skipped"],s["parsing_errors"],s["resource_count"])!=(len(p),len(f),0,0,1):
            raise ValueError()
        seen=set()
        for rows,verdict in ((p,"PASSED"),(f,"FAILED")):
            for x in rows:
                cid=x["check_id"]
                if cid not in CHECK_IDS or cid in seen or x["resource"]!=ADDRESS or x["resource_address"]!=ADDRESS or x["check_result"]["result"]!=verdict:
                    raise ValueError()
                seen.add(cid)
        if seen!=set(CHECK_IDS) or rc!=(1 if f else 0):raise ValueError()
        return not f
    except (KeyError,TypeError,ValueError,AttributeError):
        raise PolicyEngineError("POLICY_ENGINE_FAILURE") from None

def opa_result(rc,raw):
    """Exactly one defined expression with explicit decision and known deny codes."""
    if rc!=0:raise PolicyEngineError("POLICY_ENGINE_FAILURE")
    try:
        d=parse_output(raw);results=d["result"]
        if not isinstance(results,list) or len(results)!=1:raise ValueError()
        expr=results[0]["expressions"]
        if not isinstance(expr,list) or len(expr)!=1:raise ValueError()
        if expr[0]["text"]!="data.heph.gate14.decision":raise ValueError()
        v=expr[0]["value"]
        if set(v)!={"policy_version","allow","deny"} or v["policy_version"]!=POLICY_VERSION or type(v["allow"]) is not bool or not isinstance(v["deny"],list):
            raise ValueError()
        codes=v["deny"]
        if any(not isinstance(c,str) or c not in OPA_IDS for c in codes) or codes!=sorted(set(codes)) or v["allow"]!=(not codes):
            raise ValueError()
        return v["allow"],tuple(codes)
    except (KeyError,TypeError,ValueError,AttributeError):
        raise PolicyEngineError("POLICY_ENGINE_FAILURE") from None

def write(path,data):
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"wb") as f:f.write(data)

def scan(raw,expected,work,*,root=R,require_root=True,runner=process):
    """Run actual engines over identical plan content; return bounded disposition and output hashes."""
    root=Path(root)
    pin=bundle(root,require_root=require_root)
    try:
        plan=decode(raw)
        envelope=json.dumps({"plan":plan,"expected":expected},separators=(",",":"),allow_nan=False).encode()
        if len(envelope)>17*1024*1024:raise PolicyEngineError("POLICY_ENGINE_FAILURE")
        with tempfile.TemporaryDirectory(prefix="gate14-",dir=work) as tmp:
            d=Path(tmp)
            write(d/"gate14-plan.json",raw)
            write(d/"gate14-input.json",envelope)
            ca=[str(root/"bin/opa"),*OPA_ARGS]
            ca[6]=str(root/"security/gate14/policy.rego")
            c_rc,c_raw=runner(["/usr/bin/python3","-I","-B",str(root/"security/gate14/checkov_entry.py")],d,60)
            o_rc,o_raw=runner(ca,d,15)
            clean=checkov_result(c_rc,c_raw);allow,codes=opa_result(o_rc,o_raw)
            if (d/"gate14-plan.json").read_bytes()!=raw or (d/"gate14-input.json").read_bytes()!=envelope:
                raise PolicyEngineError("POLICY_ENGINE_FAILURE")
        if bundle(root,require_root=require_root)!=pin:raise PolicyEngineError("POLICY_ENGINE_FAILURE")
        return clean,allow,codes,pin,sha(c_raw),sha(o_raw)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,subprocess.SubprocessError,RecursionError):
        raise PolicyEngineError("POLICY_ENGINE_FAILURE") from None

def evaluate(raw,artifact,selection,release_sha,work,*,root=R,require_root=True,runner=process):
    clean,allow,codes,pin,checkov_sha,opa_sha=scan(raw,scope(selection),work,root=root,require_root=require_root,runner=runner)
    if not clean or not allow:
        # Stable rule codes only, never plan values or raw tool diagnostics.
        print(json.dumps({"status":"POLICY_DENIED","checkov_allow":clean,"opa_allow":allow,"opa_codes":list(codes)}),file=sys.stderr,flush=True)
        raise PolicyDenied("POLICY_DENIED")
    return PolicyReceipt(plan_id=artifact.plan_id,plan_sha256=artifact.plan_sha256,plan_json_sha256=sha(raw),
        config_sha256=artifact.config_sha256,release_sha256=release_sha,selection_sha256=digest(selection),
        policy_bundle_sha256=pin,checkov_output_sha256=checkov_sha,opa_output_sha256=opa_sha,
        checkov_passed=CHECK_IDS,opa_allow=True)

def verify_receipt(policy,artifact,selection,release_sha,*,root=R,require_root=True):
    if (policy.plan_id,policy.plan_sha256,policy.config_sha256,policy.selection_sha256,policy.release_sha256,
        policy.policy_bundle_sha256)!=(artifact.plan_id,artifact.plan_sha256,artifact.config_sha256,digest(selection),
                                         release_sha,bundle(root,require_root=require_root)):
        raise PolicyEngineError("POLICY_ENGINE_FAILURE")
