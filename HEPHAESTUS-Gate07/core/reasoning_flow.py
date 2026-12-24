"""Sequential, ephemeral plan-free flow. Durable workflow belongs to Gate 10."""
from datetime import datetime, timezone
from core.contract_io import canonical_bytes,ContractRejected,digest
from core.request_boundary import bind_request,assert_inventory
from core.reasoning_input import admit,ReasoningRejected
from core.session import session
from core.discovery_session import open_discovery
from agents.discovery_agent import load_target
from agents.intent_agent import interpret
from agents.architecture_agent import propose
from integrations.bedrock.reasoning_client import open_bedrock,BudgetedReasoner
from tools.aws.discovery import collect
from botocore.exceptions import ClientError,BotoCoreError

def utcnow():return datetime.now(timezone.utc)

def run_reason(settings, raw, *, details=False, now=utcnow):
    report={"mode":"READ_ONLY_REASONING","status":"FAILED","stages":[],
            "deployment_authorized":False,"approval_granted":False,"plan_created":False,
            "model_budget":{"attempted_calls":0,"input_tokens_reported":0,
                "output_tokens_reported":0,"usage_complete":True,"output_token_budget":640}}
    reasoner=None
    stage="admission"
    try:
        text,expected=admit(raw)
        stage="identity"
        target=load_target(settings)
        runtime=session(settings)
        reasoner=BudgetedReasoner(open_bedrock(runtime,settings),settings.model)
        stage="intent"
        proposal=interpret(reasoner,text,expected)
        request=bind_request(canonical_bytes(proposal),trusted_scope=target.scope,
            authenticated_requester="heph-dev-runtime",now=now())
        report.update(request_id=request.request_id,trace_id=request.trace_id,
                      request_sha256=digest(request),parameters=proposal.parameters.model_dump(mode="json"))
        report["stages"].append("INTENT_VALIDATED")
        stage="discovery"
        ec2=open_discovery(settings)
        result=collect(ec2,request,target,now=now)
        inventory=result.snapshot
        report.update(inventory_id=inventory.inventory_id,completeness=inventory.completeness,
            inventory_sha256=digest(inventory),ec2_calls=result.calls,
            discovery_errors=[e.model_dump(mode="json") for e in inventory.errors])
        if not result.eligible:raise ReasoningRejected("NEEDS_DISCOVERY")
        assert_inventory(request,inventory,target=target,now=now())
        report["stages"].append("DISCOVERED")
        stage="architecture"
        desired=propose(reasoner,request,inventory,target,now)
        report.update(status="DESIGN_PROPOSED",desired_state_sha256=digest(desired),
                      module_candidate=desired.design.module_id,
                      rationale=desired.design.rationale,review_required=True)
        report["stages"].append("DESIGN_PROPOSED")
        if details:
            report.update(request=request.model_dump(mode="json"),
                          inventory=inventory.model_dump(mode="json"),
                          desired_state=desired.model_dump(mode="json"))
        return report,0
    except ReasoningRejected as exc:
        code=str(exc)
        report["reason_code"]=code
        if stage=="admission" or code in {"INTENT_AMBIGUOUS","INTENT_UNSUPPORTED"}:
            report["status"]="CLARIFICATION_REQUIRED"
        elif code in {"NEEDS_DISCOVERY","NO_ELIGIBLE_CANDIDATES"}:
            report["status"]="NEEDS_DISCOVERY"
        else:report["status"]="REJECTED"
        return report,2
    except ContractRejected as exc:
        report["reason_code"]="NEEDS_DISCOVERY" if str(exc)=="NEEDS_DISCOVERY" else "CONTRACT_REJECTED"
        report["status"]="NEEDS_DISCOVERY" if str(exc)=="NEEDS_DISCOVERY" else "REJECTED"
        return report,2
    except (ClientError,BotoCoreError,TimeoutError,ValueError,OSError,KeyError,TypeError,AttributeError):
        report["reason_code"]={"identity":"IDENTITY_OR_ENDPOINT_FAILED",
            "discovery":"DISCOVERY_FAILED","intent":"INTENT_FAILED",
            "architecture":"ARCHITECTURE_FAILED"}.get(stage,"REASONING_FAILED")
        report["status"]="NEEDS_DISCOVERY" if stage=="discovery" else "FAILED"
        return report,1
    finally:
        if reasoner is not None:report["model_budget"]=reasoner.summary()
