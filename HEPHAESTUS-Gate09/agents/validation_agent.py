"""Deterministic live Terraform validation and planning. No apply path."""
from dataclasses import dataclass,asdict,replace
from datetime import datetime,timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile
import time
from core.catalog import descriptor
from core.contract_io import canonical_bytes,digest,ContractRejected
from core.correlation import new_id
from core.request_boundary import assert_inventory,assert_design,assert_create_only
from schemas.catalog import RenderManifest
from schemas.plan import PlanArtifact
from schemas.planner import PlannerReceipt
from schemas.common import stamp
from core.planner_session import backend,open_planner,read_empty_state,assert_no_lock,STATE_KEY
from core import planner_toolchain as tf
from core.plan_validation import validate_plan,decode

STORE=Path("/var/lib/heph/gate09")
MAX_PLAN=16*1024*1024

def utcnow():return datetime.now(timezone.utc)

def bind_backend(rendered,settings):
    if (rendered.selection.scope.account_id,rendered.selection.scope.region)!=(settings.account,settings.region):
        raise ContractRejected("PLANNER_SCOPE")
    files=dict(rendered.files)
    root=json.loads(files["main.tf.json"])
    if root["terraform"]["backend"]!={"s3":{}}:raise ContractRejected("BACKEND_ALREADY_BOUND")
    root["terraform"]["backend"]["s3"]=backend(settings)
    files["main.tf.json"]=(json.dumps(root,sort_keys=True,indent=2,ensure_ascii=True,allow_nan=False)+"\n").encode("ascii")
    manifest=RenderManifest(schema_version="1.0",module_selection_sha256=digest(rendered.selection),
        files=tuple(descriptor(k,v) for k,v in sorted(files.items())))
    return replace(rendered,manifest=manifest,files=tuple(sorted(files.items())))

def private_dir(p):
    s=p.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.geteuid() or s.st_mode & 0o077:
        raise ContractRejected("PRIVATE_STORE_REQUIRED")

def materialize(work,bound):
    for k,v in bound.files:
        dest=work/k;dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        write(dest,v)
    verify_tree(work,bound)

def write(path,raw):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as f:f.write(raw)

def verify_tree(work,bound):
    expected=dict(bound.files)
    # No unreviewed override, variable files or additional executable config.
    visible={p.name for p in work.iterdir()}
    allowed={"module","main.tf.json",".terraform.lock.hcl","home","tmp",".terraform","review.tfplan"}
    if not visible<=allowed:raise ContractRejected("WORKTREE_EXTRA")
    m=work/"module"
    if not m.is_dir() or m.is_symlink() or {p.name for p in m.iterdir()}!={Path(k).name for k in expected if k.startswith("module/")}:
        raise ContractRejected("WORKTREE_MODULE")
    for k,v in expected.items():
        p=work/k;s=p.lstat()
        if not stat.S_ISREG(s.st_mode) or s.st_size!=len(v) or p.read_bytes()!=v:
            raise ContractRejected("WORKTREE_TAMPER")
    for k in ("home","tmp",".terraform"):
        p=work/k
        if p.exists() or p.is_symlink():
            if not p.is_dir() or p.is_symlink():raise ContractRejected("WORKTREE_UNSAFE")

def publish(store,plan_id,raw,summary,artifact,receipt,bound):
    plans=store/"plans"
    plans.mkdir(mode=0o700,exist_ok=True);private_dir(plans)
    final=plans/plan_id
    if final.exists() or final.is_symlink():raise ContractRejected("PLAN_ID_EXISTS")
    # Stage private siblings then rename all validated files together.
    with tempfile.TemporaryDirectory(prefix=".pending-",dir=plans) as tmp:
        staged=Path(tmp)
        for name,data in ((artifact.plan_sha256+".tfplan",raw),
            ("summary.json",canonical_bytes(summary)+b"\n"),
            ("artifact.json",canonical_bytes(artifact)+b"\n"),
            ("receipt.json",canonical_bytes(receipt)+b"\n"),
            ("config-manifest.json",canonical_bytes(bound.manifest)+b"\n"),
            ("module-selection.json",canonical_bytes(bound.selection)+b"\n")):
            write(staged/name,data)
        # plan_id is generated independently, lock held, destination exclusive.
        staged.rename(final)

@dataclass(frozen=True)
class Result:
    artifact:PlanArtifact
    summary:object
    receipt:PlannerReceipt

def create_plan(settings,request,inventory,desired,rendered,*,target,catalog,now=utcnow,store=STORE):
    # Rebuild the exact unbound artifact before any credential acquisition.
    from agents.terraform_agent import verify_render
    rendered=verify_render(rendered,request,inventory,desired,target=target,catalog=catalog,now=now())
    bound=bind_backend(rendered,settings)
    tf.verify_toolchain(catalog)
    private_dir(store)
    lockfd=os.open(store/".planner.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        if not stat.S_ISREG(os.fstat(lockfd).st_mode):raise ContractRejected("PRIVATE_LOCK")
        try:fcntl.flock(lockfd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise ContractRejected("PLANNER_BUSY") from None
        deadline=time.monotonic()+240
        # 900-second verified session, subprocess environment receives only these
        # short-lived credentials. No credential in root/backend config or argv.
        credentials,s3=open_planner(settings)
        assert_no_lock(s3,settings)
        state_before=read_empty_state(s3,settings)
        with tempfile.TemporaryDirectory(prefix="work-",dir=store) as temp:
            work=Path(temp)
            materialize(work,bound)
            env=tf.environment(work,settings,credentials)
            try:
                version=decode(tf.run("version",work,env,deadline=deadline))
                if version.get("terraform_version")!="1.14.8" or version.get("platform")!="linux_amd64":
                    raise ContractRejected("TERRAFORM_VERSION")
                tf.run("init",work,env,deadline=deadline);verify_tree(work,bound)
                valid=decode(tf.run("validate",work,env,deadline=deadline))
                if valid.get("valid") is not True or type(valid.get("error_count")) is not int or valid["error_count"]!=0:
                    raise ContractRejected("TERRAFORM_VALIDATE_REJECTED")
                verify_tree(work,bound)
                assert_inventory(request,inventory,target=target,now=now())
                tf.run("plan",work,env,deadline=deadline)
                plan=work/"review.tfplan"
                plan_sha=tf.file_sha(plan,MAX_PLAN)
                raw_json=tf.run("show",work,env,deadline=deadline)
                plan_id=new_id("plan")
                summary=validate_plan(raw_json,bound.selection,plan_id)
                assert_create_only(summary)
                verify_tree(work,bound)
                with plan.open("rb") as f:raw=f.read(MAX_PLAN+1)
                if len(raw)>MAX_PLAN or hashlib.sha256(raw).hexdigest()!=plan_sha:
                    raise ContractRejected("PLAN_CHANGED")
                assert_no_lock(s3,settings)
                state_after=read_empty_state(s3,settings)
                if state_before!=state_after:raise ContractRejected("STATE_CHANGED")
                instant=now()
                assert_design(request,inventory,desired.design,target=target,now=instant)
                artifact=PlanArtifact(schema_version="1.0",request_id=request.request_id,trace_id=request.trace_id,
                    scope=request.scope,plan_id=plan_id,created_at=stamp(instant),
                    source_commit=bound.selection.catalog_revision,module_selection_sha256=digest(bound.selection),
                    config_sha256=bound.config_sha256,plan_sha256=plan_sha,summary_sha256=digest(summary),
                    terraform_version="1.14.8",provider_version="6.66.0",backend_key=STATE_KEY,
                    artifact_key=f"plans/{plan_id}/{plan_sha}.tfplan")
                fp=hashlib.sha256(json.dumps(asdict(state_after),sort_keys=True,separators=(",",":")).encode()).hexdigest()
                receipt=PlannerReceipt(schema_version="1.0",request_id=request.request_id,trace_id=request.trace_id,
                    scope=request.scope,plan_id=plan_id,created_at=stamp(instant),
                    catalog_revision=bound.selection.catalog_revision,release_sha256=settings.release_sha256,
                    provider_zip_sha256=tf.PROVIDER_SHA,unbound_config_sha256=rendered.config_sha256,
                    bound_config_sha256=bound.config_sha256,artifact_sha256=digest(artifact),
                    empty_state_identity_sha256=fp,state_unchanged=True,integrity="LOCAL_UNVERIFIED",deployment_authorized=False)
                publish(store,plan_id,raw,summary,artifact,receipt,bound)
                return Result(artifact,summary,receipt)
            finally:env.clear();credentials.clear()
    finally:os.close(lockfd)
