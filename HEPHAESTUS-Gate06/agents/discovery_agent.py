"""Deterministic discovery facade. This is not an LLM or a deployment tool."""
from datetime import datetime, timezone
from pathlib import Path
import stat
from collections import Counter
from core.contract_io import parse_contract,digest
from core.request_boundary import ApprovedTarget,bind_request,assert_inventory
from core.discovery_session import open_discovery
from schemas.common import Scope
from tools.aws.discovery import collect,CANONICAL_OWNER
FIXED_INTENT=b'{"schema_version":"1.0","resource_type":"ec2","parameters":{"name":"heph-discovery","instance_type":"t3.micro","operating_system":"ubuntu-24.04","subnet_type":"private","public_ip":false,"ebs_encrypted":true,"ebs_size_gb":30,"imds_tokens":"required","monitoring":true}}'
TARGET_PATH=Path("/opt/heph/runtime/config/gate06.target.json")

def load_target(settings,path=TARGET_PATH,*,require_root=True):
    # The deployed path is a fixed absolute release-owned location.
    # Override is for trusted workstation/test calls only, not CLI input.
    check=[path] + (list(path.parents) if require_root else [])
    for p in check:
        st=p.lstat()
        if p==path:
            if not stat.S_ISREG(st.st_mode):raise ValueError("target not regular")
        elif not stat.S_ISDIR(st.st_mode):raise ValueError("unsafe target ancestor")
        if st.st_mode & 0o022 or (require_root and st.st_uid!=0):
            raise ValueError("target must be protected")
    with path.open("rb") as f:raw=f.read(16385)
    if len(raw)>16384:raise ValueError("target too large")
    t=parse_contract(ApprovedTarget,raw)
    if t.scope!=Scope(account_id=settings.account,region=settings.region,environment="dev"):
        raise ValueError("target scope mismatch")
    if t.ami_owner_id!=CANONICAL_OWNER:raise ValueError("target owner mismatch")
    return t

def discover(settings, *, show_snapshot=False):
    target=load_target(settings)
    ec2=open_discovery(settings)
    # Manual diagnostic uses the verified service principal, not an end-user
    # identity. Gate 07 will bind the actual authenticated request.
    request=bind_request(FIXED_INTENT,trusted_scope=target.scope,
        authenticated_requester="heph-dev-runtime",now=datetime.now(timezone.utc))
    r=collect(ec2,request,target)
    snap=r.snapshot
    usable=snap.completeness=="COMPLETE" and r.eligible
    if usable:
        assert_inventory(request,snap,now=datetime.now(timezone.utc),target=target)
    counts=Counter(x.kind for x in snap.resources)
    subnet_classes=Counter(x.route_class for x in snap.resources if x.kind=="subnet")
    ingress_classes=Counter(x.ingress_class for x in snap.resources if x.kind=="security_group")
    report={"mode":"LIVE_READ_ONLY","status":"DISCOVERED" if usable else "NEEDS_DISCOVERY",
        "completeness":snap.completeness,"region":target.scope.region,
        "request_id":request.request_id,"trace_id":request.trace_id,"inventory_id":snap.inventory_id,
        "captured_at":snap.captured_at,"completed_at":snap.completed_at,
        "resource_counts":{k:counts.get(k,0) for k in ("vpc","subnet","route_table","security_group","ec2","ebs","ami")},
        "subnet_route_classes":{k:subnet_classes.get(k,0) for k in ("PRIVATE","PUBLIC","UNKNOWN")},
        "security_group_ingress_classes":{k:ingress_classes.get(k,0) for k in ("NONE","RESTRICTED","PUBLIC","UNKNOWN")},
        "edge_count":len(snap.edges),"coverage":r.coverage,"ec2_calls":r.calls,
        "errors":[e.model_dump(mode="json") for e in snap.errors],
        "reference_candidate_available":r.eligible,"snapshot_sha256":digest(snap),
        "deployment_authorized":False}
    if show_snapshot:
        report["request"]=request.model_dump(mode="json")
        report["snapshot"]=snap.model_dump(mode="json")
    return report,0 if usable else 2
