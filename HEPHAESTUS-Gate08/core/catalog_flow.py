"""Gate 08 composes Gate 07 with the governed catalog and deterministic renderer."""
import json
from core.catalog import load_verified
from core.contract_io import parse_contract, digest, ContractRejected
from core.reasoning_flow import run_reason,utcnow
from agents.discovery_agent import load_target
from agents.terraform_agent import render
from schemas.request import InfrastructureRequest
from schemas.inventory import InventorySnapshot
from schemas.desired_state import DesiredState

PRIVATE_KEYS=("request","inventory","desired_state")

def catalog_report(catalog=None):
    catalog=load_verified() if catalog is None else catalog
    return {"status":"CATALOG_VERIFIED","module_id":"aws.ec2.private",
            "module_version":"0.1.0",**catalog.pin.model_dump(mode="json"),
            "terraform_version":"1.14.8","provider_version":"6.66.0",
            "deployment_authorized":False,"plan_created":False}

def run_render(settings,raw,*,details=False,now=utcnow):
    r={"mode":"READ_ONLY_CATALOG_RENDER","status":"FAILED","stages":[],
       "deployment_authorized":False,"approval_granted":False,"plan_created":False,
       "terraform_executed":False,"model_budget":{"attempted_calls":0}}
    try:
        catalog=load_verified()
        base,rc=run_reason(settings,raw,details=True,now=now)
        r.update({k:v for k,v in base.items() if k not in PRIVATE_KEYS})
        r.update(mode="READ_ONLY_CATALOG_RENDER",terraform_executed=False)
        if rc:return r,rc
        request=parse_contract(InfrastructureRequest,json.dumps(base["request"]).encode())
        inventory=parse_contract(InventorySnapshot,json.dumps(base["inventory"]).encode())
        desired=parse_contract(DesiredState,json.dumps(base["desired_state"]).encode())
        target=load_target(settings)
        result=render(request,inventory,desired,target=target,catalog=catalog,now=now())
        r["stages"] += ["MODULE_SELECTED","CONFIG_GENERATED"]
        r.update(status="CONFIG_GENERATED",module_version=result.selection.module_version,
                 catalog_revision=result.selection.catalog_revision,
                 catalog_sha256=result.selection.catalog_sha256,module_sha256=result.selection.module_sha256,
                 module_selection_sha256=digest(result.selection),config_sha256=result.config_sha256,
                 file_count=len(result.files),backend_bound=False,review_required=True)
        if details:
            r.update({k:base[k] for k in PRIVATE_KEYS})
            r.update(module_selection=result.selection.model_dump(mode="json"),
                config_manifest=result.manifest.model_dump(mode="json"),
                root_configuration=json.loads(dict(result.files)["main.tf.json"]))
        return r,0
    except ContractRejected as exc:
        # Internal errors are stable codes; never return rejected byte content.
        r.update(status="NEEDS_DISCOVERY" if str(exc)=="NEEDS_DISCOVERY" else "REJECTED",
                 reason_code="NEEDS_DISCOVERY" if str(exc)=="NEEDS_DISCOVERY" else "CATALOG_OR_CONFIG_REJECTED")
        return r,2
    except (OSError,ValueError,KeyError,TypeError,AttributeError,TimeoutError):
        r.update(status="FAILED",reason_code="CATALOG_OR_CONFIG_FAILED")
        return r,1
