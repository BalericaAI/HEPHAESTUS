"""Review the existing saved plan; never run Terraform or call an LLM."""
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import stat
from agents.validation_agent import STORE,MAX_PLAN,private_dir,bind_backend
from agents.terraform_agent import render
from core.contract_io import canonical_bytes,digest,ContractRejected
from core.planner_session import open_planner,assert_no_lock,read_empty_state
from core.planner_toolchain import PROVIDER_SHA
from core.request_boundary import assert_inventory

def read_private(path,limit):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.geteuid() or st.st_mode & 0o077 or st.st_nlink!=1 or not 0<st.st_size<=limit:
            raise ContractRejected("PLAN_FILE_UNSAFE")
        raw=f.read(limit+1)
        if len(raw)!=st.st_size:raise ContractRejected("PLAN_FILE_CHANGED")
        return raw

def verify_saved(settings,w,receipt,*,target,catalog,now,store=STORE):
    assert_inventory(w.request,w.inventory,target=target,now=now())
    # Recompute deterministic config bytes in memory only; do not regenerate a plan.
    unbound=render(w.request,w.inventory,w.desired_state,target=target,catalog=catalog,now=now())
    bound=bind_backend(unbound,settings)
    a=w.plan
    if (w.module_selection!=bound.selection or w.config_sha256!=bound.config_sha256
        or receipt.unbound_config_sha256!=unbound.config_sha256
        or receipt.provider_zip_sha256!=PROVIDER_SHA or receipt.release_sha256!=settings.release_sha256
        or receipt.artifact_sha256!=digest(a)):
        raise ContractRejected("REVIEW_BINDING_MISMATCH")
    store=Path(store)
    directory=store/"plans"/a.plan_id
    for d in (store,store/"plans",directory):private_dir(d)
    files={"summary.json":w.summary,"artifact.json":a,"receipt.json":receipt,
           "config-manifest.json":bound.manifest,"module-selection.json":bound.selection}
    planname=a.plan_sha256+".tfplan"
    if a.artifact_key!=f"plans/{a.plan_id}/{planname}" or {p.name for p in directory.iterdir()}!=set(files)|{planname}:
        raise ContractRejected("REVIEW_FILE_SET")
    for name,value in files.items():
        if read_private(directory/name,512*1024)!=canonical_bytes(value)+b"\n":
            raise ContractRejected("REVIEW_METADATA_CHANGED")
    if hashlib.sha256(read_private(directory/planname,MAX_PLAN)).hexdigest()!=a.plan_sha256:
        raise ContractRejected("REVIEW_PLAN_CHANGED")
    creds,s3=open_planner(settings)
    try:
        assert_no_lock(s3,settings)
        fp=read_empty_state(s3,settings)
        actual=hashlib.sha256(json.dumps(asdict(fp),sort_keys=True,separators=(",",":")).encode()).hexdigest()
        if actual!=receipt.empty_state_identity_sha256:raise ContractRejected("REVIEW_STATE_CHANGED")
        assert_no_lock(s3,settings)
    finally:creds.clear()
    assert_inventory(w.request,w.inventory,target=target,now=now())
