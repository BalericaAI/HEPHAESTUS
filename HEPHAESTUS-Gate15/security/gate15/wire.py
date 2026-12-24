"""Dependency-free strict evidence wire format for the privileged boundary.

HEPH-EVIDENCE-1 canonical JSON (ASCII, sorted keys, compact, integers only).
Not RFC 8785. No user/model text, paths, cloud IDs or raw logs in the envelope.
"""
import datetime as dt
import hashlib
import json
import re

MAX_WIRE=128*1024
ZERO="0"*64
RUN=r"run-[0-9a-f]{32}"
CHAIN=r"[0-9a-f]{32}"
HEX=r"[0-9a-f]{64}"
CLAIMS={
    "thread_id":r"wf-[0-9a-f]{32}", "plan_id":r"plan-[0-9a-f]{32}",
    "request_id":r"req-[0-9a-f]{32}", "trace_id":r"trace-[0-9a-f]{32}",
    "plan_sha256":HEX,"receipt_sha256":HEX,"config_sha256":HEX,
    "policy_receipt_sha256":HEX,"policy_bundle_sha256":HEX,
}
CHECKS=["CKV_AWS_8","CKV_AWS_79","CKV_AWS_88","CKV_AWS_126"]
STAGES=["INTENT_VALIDATED","DISCOVERED","DESIGN_PROPOSED","MODULE_SELECTED","CONFIG_GENERATED","PLAN_VALIDATED","AWAITING_APPROVAL"]
LOG_LIMITS={"capabilities.json":2**20,"probe.json":2**20,"decision.json":2**20,
            "gate13.json":2**20,"audit.jsonl":32*2**20,"workflow.stdout":2*2**20,
            "workflow.stderr":2*2**20,"server.log":32*2**20}
PLAN_FILES=("summary.json","artifact.json","receipt.json","config-manifest.json","module-selection.json")
class EvidenceError(ValueError):pass
def need(ok,code):
    if not ok:raise EvidenceError(code)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def canon(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")
def _pairs(items):
    result={}
    for k,v in items:
        need(k not in result,"DUPLICATE_KEY")
        result[k]=v
    return result
def _bad(_):raise EvidenceError("NON_INTEGER_NUMBER")
def load(raw,limit=MAX_WIRE,*,canonical=False):
    need(isinstance(raw,bytes) and 0<len(raw)<=limit,"WIRE_SIZE")
    try:
        obj=json.loads(raw.decode("utf-8"),object_pairs_hook=_pairs,parse_float=_bad,parse_constant=_bad)
        need(type(obj) is dict,"WIRE_OBJECT")
        if canonical:need(raw==canon(obj)+b"\n","NONCANONICAL")
        return obj
    except (UnicodeError,ValueError,RecursionError,OverflowError) as e:
        if isinstance(e,EvidenceError):raise
        raise EvidenceError("WIRE_INVALID") from None
def keys(obj,expected):
    need(type(obj) is dict and set(obj)==set(expected),"FIELD_SET")
def match(value,pattern):
    need(type(value) is str and re.fullmatch(pattern,value) is not None,"FIELD_FORMAT")
def eq(a,b):
    # bool is an int subclass; compare type as well.
    need(type(a) is type(b) and a==b,"BINDING_MISMATCH")
    if type(a) is dict:
        for k in a:eq(a[k],b[k])
    elif type(a) is list:
        for x,y in zip(a,b):eq(x,y)
def integer(value,lo,hi):
    need(type(value) is int and lo<=value<=hi,"INTEGER_RANGE")
def timestamp(value):
    match(value,r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
    try:dt.datetime.strptime(value,"%Y-%m-%dT%H:%M:%SZ")
    except ValueError:raise EvidenceError("CLOCK_FORMAT") from None
def now():return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
def claims(obj):
    keys(obj,CLAIMS)
    for k,pattern in CLAIMS.items():match(obj[k],pattern)

def status(raw,command):
    o=load(raw,LOG_LIMITS["workflow.stdout"])
    first=command=="workflow-start"
    need(first or command=="workflow-resume","COMMAND")
    eq(o["mode"],"EXECUTIVE")
    eq(o["status"],"PLAN_VALIDATED" if first else "AWAITING_APPROVAL")
    eq(o["checkpoint_stage"],o["status"])
    eq(o["completed_stages"],STAGES[:6] if first else STAGES)
    if not first:eq(o["review_executed"],True)
    eq(o["pending_node"],"review" if first else None)
    eq(o["resume_required"],first)
    eq(o["approval_granted"],False);eq(o["deployment_authorized"],False)
    eq(o["integrity"],"LOCAL_UNVERIFIED")
    eq(o["model_node_attempts"],2);eq(o["plan_node_attempts"],1)
    eq(o["failure_code"],None)
    eq(o["policy_decision"],"PASS");eq(o["opa_allow"],True)
    eq(o["checkov_passed"],CHECKS)
    eq(o["counts"],{"create":1,"update":0,"delete":0,"replace":0,"read":0,"no_op":0})
    for v in o["counts"].values():integer(v,0,1)
    c={k:o[k] for k in CLAIMS};claims(c)
    return c

def run_record(r,command):
    keys(r,("schema","run_id","command","observed_at","host_sha256","release_sha256","settings_sha256",
            "claims","files","logs","state_identity_sha256","authority","provenance"))
    eq(r["schema"],"HEPH-GATE15-RUN-1");match(r["run_id"],RUN);eq(r["command"],command)
    timestamp(r["observed_at"])
    for k in ("host_sha256","release_sha256","settings_sha256","state_identity_sha256"):match(r[k],HEX)
    claims(r["claims"])
    keys(r["files"],(*PLAN_FILES,"plan"))
    for v in r["files"].values():match(v,HEX)
    eq(r["files"]["plan"],r["claims"]["plan_sha256"])
    eq(r["files"]["receipt.json"],r["claims"]["receipt_sha256"])
    eq(r["files"]["config-manifest.json"],r["claims"]["config_sha256"])
    keys(r["logs"],LOG_LIMITS)
    for k,v in r["logs"].items():
        keys(v,("sha256","bytes"));match(v["sha256"],HEX);integer(v["bytes"],0,LOG_LIMITS[k])
        if k not in ("workflow.stderr","server.log"):need(v["bytes"]>0,"EMPTY_OBSERVATION")
    eq(r["authority"],"NO_APPROVAL_NO_DEPLOYMENT")
    eq(r["provenance"],"ROOT_CAPTURE_OF_LOCAL_CLAIMS_NOT_REMOTE_ATTESTATION")
    return r

def evidence(obj):
    keys(obj,("schema","start","review","approval_granted","deployment_authorized"))
    eq(obj["schema"],"HEPH-GATE15-EVIDENCE-1")
    eq(obj["approval_granted"],False);eq(obj["deployment_authorized"],False)
    a,b=run_record(obj["start"],"workflow-start"),run_record(obj["review"],"workflow-resume")
    need(a["run_id"]!=b["run_id"] and a["observed_at"]<=b["observed_at"],"RUN_ORDER")
    for k in ("host_sha256","release_sha256","settings_sha256","claims","files","state_identity_sha256"):eq(a[k],b[k])
    return obj

def record_payload(obj):
    keys(obj,("schema","chain_id","sequence","previous_sha256","key_sha256","sealed_at","evidence"))
    eq(obj["schema"],"HEPH-GATE15-CHAIN-1")
    match(obj["chain_id"],CHAIN);integer(obj["sequence"],1,10000)
    match(obj["previous_sha256"],HEX);match(obj["key_sha256"],HEX);timestamp(obj["sealed_at"])
    evidence(obj["evidence"])
    return obj
