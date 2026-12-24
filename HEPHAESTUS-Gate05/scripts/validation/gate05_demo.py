"""Synthetic offline fixture producer. Does not read AWS credentials or invoke AWS."""
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
from core.correlation import new_id
from core.contract_io import digest, parse_contract
from core.request_boundary import ApprovedTarget, CatalogPin, bind_request, bind_design, select_module
from core.workflow_contract import advance
from schemas.common import Scope, stamp
from schemas.inventory import InventorySnapshot
from schemas.plan import PlanArtifact, PlanSummary, ChangeCounts, ResourceChange
from schemas.workflow_state import WorkflowState
from schemas.evidence import EvidenceEvent

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "tests/fixtures/gate05"
# Fixed simulated clock so the fixture is repeatable, NOT a live timestamp.
NOW = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)

def fixture_bytes(name):
    return (FIX / name).read_bytes()

def corr(request):
    return dict(schema_version="1.0", request_id=request.request_id,
                trace_id=request.trace_id, scope=request.scope)

def build_fixture():
    scope = Scope(account_id="111111111111", region="us-east-1", environment="dev")
    target = ApprovedTarget(scope=scope, workload_vpc_id="vpc-"+"1"*17,
        subnet_ids=("subnet-"+"2"*17,), security_group_ids=("sg-"+"3"*17,),
        ami_ids=("ami-"+"4"*17,), ami_owner_id="222222222222")
    pin = CatalogPin(revision="a"*40,catalog_sha256="b"*64,module_sha256="c"*64)
    req = bind_request(fixture_bytes("intent-valid.json"), trusted_scope=scope,
                       authenticated_requester="lab-operator", now=NOW-timedelta(seconds=20))
    obs = json.loads(fixture_bytes("inventory-observations.json"))
    raw = dict(**corr(req),inventory_id=new_id("inv"),captured_at=stamp(NOW-timedelta(seconds=15)),
               completed_at=stamp(NOW-timedelta(seconds=5)),completeness="COMPLETE",
               resources=obs["resources"],edges=obs["edges"],errors=[])
    raw["scope"] = scope.model_dump(mode="json")
    inv = parse_contract(InventorySnapshot,json.dumps(raw).encode())
    des = bind_design(fixture_bytes("design-valid.json"), request=req, inventory=inv,
                      target=target, now=NOW)
    sel = select_module(des, pin=pin)
    plan_id = new_id("plan")
    summary = PlanSummary(**corr(req), plan_id=plan_id, counts=ChangeCounts(
        create=1,update=0,delete=0,replace=0,read=0,no_op=0),
        changes=(ResourceChange(resource_type="aws_instance",action="create"),),redaction_status="REDACTED")
    config_sha, plan_sha = "d"*64, "e"*64
    plan = PlanArtifact(**corr(req),plan_id=plan_id,created_at=stamp(NOW),source_commit="f"*40,
        module_selection_sha256=digest(sel),config_sha256=config_sha,plan_sha256=plan_sha,
        summary_sha256=digest(summary),terraform_version="1.14.8",provider_version="6.66.0",
        backend_key="dev/managed/ec2/terraform.tfstate",artifact_key=f"plans/{plan_id}/{plan_sha}.tfplan")
    base = dict(**corr(req),updated_at=stamp(NOW),request=req)
    stages = [WorkflowState(**base,status="INTENT_VALIDATED"),
        WorkflowState(**base,status="DISCOVERED", inventory=inv),
        WorkflowState(**base,status="DESIGN_PROPOSED",inventory=inv,desired_state=des),
        WorkflowState(**base,status="MODULE_SELECTED",inventory=inv,desired_state=des,module_selection=sel),
        WorkflowState(**base,status="CONFIG_GENERATED",inventory=inv,desired_state=des,module_selection=sel,config_sha256=config_sha),
        WorkflowState(**base,status="PLAN_VALIDATED",inventory=inv,desired_state=des,module_selection=sel,config_sha256=config_sha,plan=plan,summary=summary),
        WorkflowState(**base,status="AWAITING_APPROVAL",inventory=inv,desired_state=des,module_selection=sel,config_sha256=config_sha,plan=plan,summary=summary)]
    return target,pin,stages

def run_demo():
    target,pin,stages=build_fixture()
    for prev,nxt in zip(stages,stages[1:]):
        advance(prev,nxt,target=target,pin=pin,now=NOW)
    end=stages[-1]
    evidence=EvidenceEvent(**corr(end.request),event_id=new_id("evt"),occurred_at=stamp(NOW),
        producer="workflow",event_type="awaiting_approval",outcome="SUCCESS",
        subject_sha256=digest(end),plan_id=end.plan.plan_id,integrity="LOCAL_UNVERIFIED")
    return {"mode":"SYNTHETIC_OFFLINE","request_id":end.request_id,"trace_id":end.trace_id,
            "stages":[s.status for s in stages],"status":end.status,
            "plan_artifact_exists":False,"aws_called":False,"deployment_authorized":False,
            "evidence_integrity":evidence.integrity,"state_sha256":digest(end)}
