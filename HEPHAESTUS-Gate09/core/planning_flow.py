"""Gate 09 CLI integration: reason, verify, render, then separately scoped plan."""
import json
from core.contract_io import parse_contract,digest,ContractRejected
from core.catalog import load_verified
from core.catalog_flow import run_render
from core.reasoning_flow import utcnow
from agents.discovery_agent import load_target
from agents.terraform_agent import render
from agents.validation_agent import create_plan
from core.planner_toolchain import verify_toolchain
from schemas.request import InfrastructureRequest
from schemas.inventory import InventorySnapshot
from schemas.desired_state import DesiredState
from botocore.exceptions import ClientError,BotoCoreError

PRIVATE=("request","inventory","desired_state","module_selection","config_manifest","root_configuration")

def run_plan(settings,raw,*,now=utcnow):
    r={"mode":"PLAN_ONLY","status":"FAILED","stages":[],"deployment_authorized":False,
        "approval_granted":False,"plan_created":False,"terraform_executed":False,
        "model_budget":{"attempted_calls":0}}
    try:
        catalog=load_verified();verify_toolchain(catalog)
        base,rc=run_render(settings,raw,details=True,now=now)
        r.update({k:v for k,v in base.items() if k not in PRIVATE})
        r.update(mode="PLAN_ONLY",deployment_authorized=False,approval_granted=False,plan_created=False)
        if rc:return r,rc
        request=parse_contract(InfrastructureRequest,json.dumps(base["request"]).encode())
        inv=parse_contract(InventorySnapshot,json.dumps(base["inventory"]).encode())
        desired=parse_contract(DesiredState,json.dumps(base["desired_state"]).encode())
        target=load_target(settings)
        rendered=render(request,inv,desired,target=target,catalog=catalog,now=now())
        if rendered.config_sha256!=base["config_sha256"] or digest(rendered.selection)!=base["module_selection_sha256"]:
            raise ContractRejected("CONFIG_MISMATCH")
        # Send only the bound contracts to the deterministic planner.
        # On failure Terraform may have run; never imply no invocation.
        r["terraform_execution_requested"]=True
        r.pop("terraform_executed",None)
        result=create_plan(settings,request,inv,desired,rendered,target=target,catalog=catalog,now=now)
        a,s,p=result.artifact,result.summary,result.receipt
        r["stages"] += ["PLAN_VALIDATED"]
        r.update(status="PLAN_VALIDATED",review_required=True,backend_bound=True,
            terraform_executed=True,plan_created=True,plan_id=a.plan_id,
            unbound_config_sha256=p.unbound_config_sha256,config_sha256=a.config_sha256,
            plan_sha256=a.plan_sha256,summary_sha256=a.summary_sha256,artifact_sha256=digest(a),
            receipt_sha256=digest(p),state_unchanged=p.state_unchanged,
            artifact_key=a.artifact_key,counts=s.counts.model_dump(mode="json"),
            changes=[x.model_dump(mode="json") for x in s.changes],integrity=p.integrity)
        return r,0
    except ContractRejected as exc:
        # Codes originate only from trusted deterministic layers; output no data.
        r.update(status="NEEDS_DISCOVERY" if str(exc)=="NEEDS_DISCOVERY" else "REJECTED",
                 reason_code=str(exc) if str(exc).isupper() and len(str(exc))<=80 else "PLAN_REJECTED")
        return r,2
    except (BotoCoreError,ClientError,OSError,ValueError,KeyError,TypeError,AttributeError,TimeoutError,RecursionError):
        r.update(status="FAILED",reason_code="PLANNER_TECHNICAL_FAILURE")
        return r,1
