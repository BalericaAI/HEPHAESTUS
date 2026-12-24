"""Gate 10: actual LangGraph lifecycle. Single writer, bounded, no approval/apply."""
from typing import TypedDict
from uuid import uuid4
import re
from botocore.exceptions import BotoCoreError,ClientError
from langgraph.graph import StateGraph, START, END
from core.contract_io import canonical_bytes,parse_contract,digest,ContractRejected
from core.reasoning_input import admit,ReasoningRejected
from core.reasoning_flow import utcnow
from core.workflow_contract import advance
from core.request_boundary import bind_request,assert_inventory,select_module
from core.catalog import load_verified
from core.session import session
from core.discovery_session import open_discovery
from core.planner_toolchain import verify_toolchain
from core.workflow_store import STORE,open_store,RecoveryRequired
from core.executive_review import verify_saved
from agents.discovery_agent import load_target
from agents.intent_agent import interpret
from agents.architecture_agent import propose
from agents.terraform_agent import render
from agents.validation_agent import create_plan,bind_backend,STORE as PLAN_STORE
from integrations.bedrock.reasoning_client import open_bedrock,BudgetedReasoner
from tools.aws.discovery import collect
from schemas.executive import Executive,Usage,STAGES,TERMINAL
from schemas.workflow_state import WorkflowState
from schemas.common import stamp

NODES=("intent","discovery","architecture","select","generate","plan","review")
class GraphState(TypedDict):
    envelope:str

def unpack(values):
    return parse_contract(Executive,values["envelope"].encode("ascii"))
def evolve(model,**kw):
    return type(model).model_validate({**dict(model),**kw},strict=True)
def cfg(thread):
    if not isinstance(thread,str) or not re.fullmatch(r"wf-[0-9a-f]{32}",thread):
        raise ContractRejected("INVALID_THREAD")
    return {"configurable":{"thread_id":thread},"recursion_limit":20}

class Services:
    def __init__(self,settings,*,now=utcnow,plan_store=PLAN_STORE):
        self.settings=settings;self.now=now;self.plan_store=plan_store
        self.target=load_target(settings);self.catalog=load_verified()
        verify_toolchain(self.catalog)
    def reasoner(self):
        return BudgetedReasoner(open_bedrock(session(self.settings),self.settings),self.settings.model)
    def discovery(self,request):
        return collect(open_discovery(self.settings),request,self.target,now=self.now)
    def render(self,w):
        return render(w.request,w.inventory,w.desired_state,target=self.target,catalog=self.catalog,now=self.now())
    def plan(self,w,rendered):
        return create_plan(self.settings,w.request,w.inventory,w.desired_state,rendered,target=self.target,
                           catalog=self.catalog,now=self.now,store=self.plan_store)
    def review(self,w,receipt):
        verify_saved(self.settings,w,receipt,target=self.target,catalog=self.catalog,now=self.now,store=self.plan_store)
    def identity(self):
        return dict(release_sha256=self.settings.release_sha256,target_sha256=digest(self.target),
                    catalog_pin_sha256=digest(self.catalog.pin))
    def check(self,e):
        if any(getattr(e,k)!=v for k,v in self.identity().items()):
            raise ContractRejected("WORKFLOW_PIN_CHANGED")

def transition(s,w,status,**kw):
    instant=s.now()
    candidate=evolve(w,status=status,updated_at=stamp(instant),**kw)
    return advance(w,candidate,target=s.target,pin=s.catalog.pin,now=instant)

def execute(s,e,node):
    w=e.workflow
    if node=="intent":
        text,expected=admit(e.input_text.encode("ascii"))
        reasoner=s.reasoner()
        proposal=interpret(reasoner,text,expected)
        request=bind_request(canonical_bytes(proposal),trusted_scope=s.target.scope,
                             authenticated_requester="heph-dev-runtime",now=s.now())
        w=WorkflowState(schema_version="1.0",request_id=request.request_id,trace_id=request.trace_id,
                         scope=request.scope,request=request,updated_at=stamp(s.now()),status="INTENT_VALIDATED")
        return evolve(e,input_text=None,workflow=w,completed=("intent",),intent_usage=Usage(**reasoner.usage["intent"]))
    updates={}
    if node=="discovery":
        result=s.discovery(w.request)
        if not result.eligible:
            return evolve(e,workflow=transition(s,w,"NEEDS_DISCOVERY",failure_code="DISCOVERY_INCOMPLETE",
                                               inventory=result.snapshot))
        w=transition(s,w,"DISCOVERED",inventory=result.snapshot)
    elif node=="architecture":
        assert_inventory(w.request,w.inventory,target=s.target,now=s.now())
        reasoner=s.reasoner()
        # Restore only validated completed usage; never replay intent to rebuild budget.
        reasoner.attempts=["intent"];reasoner.usage={"intent":dict(e.intent_usage)}
        desired=propose(reasoner,w.request,w.inventory,s.target,s.now)
        w=transition(s,w,"DESIGN_PROPOSED",desired_state=desired)
        updates["architecture_usage"]=Usage(**reasoner.usage["architecture"])
    elif node=="select":
        w=transition(s,w,"MODULE_SELECTED",module_selection=select_module(w.desired_state,pin=s.catalog.pin))
    elif node=="generate":
        rendered=s.render(w)
        if rendered.selection!=w.module_selection:raise ContractRejected("SELECTION_CHANGED")
        bound=bind_backend(rendered,s.settings)
        w=transition(s,w,"CONFIG_GENERATED",config_sha256=bound.config_sha256)
    elif node=="plan":
        rendered=s.render(w)
        if rendered.selection!=w.module_selection or bind_backend(rendered,s.settings).config_sha256!=w.config_sha256:
            raise ContractRejected("CONFIG_CHANGED")
        result=s.plan(w,rendered)
        w=transition(s,w,"PLAN_VALIDATED",plan=result.artifact,summary=result.summary)
        updates["receipt"]=result.receipt
    elif node=="review":
        s.review(w,e.receipt)
        w=transition(s,w,"AWAITING_APPROVAL")
    else:raise ContractRejected("INVALID_NODE")
    return evolve(e,workflow=w,completed=e.completed+(node,),**updates)

def build_graph(s,saver,journal):
    graph=StateGraph(GraphState)
    for index,node in enumerate(NODES):
        def step(state,node=node,index=index):
            e=unpack(state)
            s.check(e)
            if e.completed!=NODES[:index] or e.pre_intent_stop or (e.workflow and e.workflow.status in TERMINAL):
                raise ContractRejected("UNEXPECTED_NODE")
            # Durable independent commit before any model, AWS or Terraform effect.
            journal.reserve(e.thread_id,node)
            try:
                out=execute(s,e,node)
            except (ContractRejected,ReasoningRejected) as exc:
                if e.workflow is None:out=evolve(e,input_text=None,pre_intent_stop="REJECTED")
                else:
                    failure=("STALE_INVENTORY" if str(exc)=="NEEDS_DISCOVERY" else
                             {"discovery":"DISCOVERY_INCOMPLETE","architecture":"UNSAFE_DESIGN",
                              "select":"INVALID_CONFIG","generate":"INVALID_CONFIG",
                              "plan":"INVALID_PLAN","review":"INVALID_PLAN"}.get(node,"INTERNAL"))
                    out=evolve(e,workflow=transition(s,e.workflow,"REJECTED",failure_code=failure))
            except (BotoCoreError,ClientError,OSError,TimeoutError,ValueError,KeyError,AttributeError,TypeError):
                if e.workflow is None:out=evolve(e,input_text=None,pre_intent_stop="FAILED")
                else:out=evolve(e,workflow=transition(s,e.workflow,"FAILED",failure_code="INTERNAL"))
            return {"envelope":canonical_bytes(out).decode("ascii")}
        graph.add_node(node,step)
        successor=NODES[index+1] if index+1<len(NODES) else END
        def route(state,successor=successor):
            e=unpack(state)
            return END if e.pre_intent_stop or (e.workflow and e.workflow.status in TERMINAL) else successor
        graph.add_conditional_edges(node,route,{successor:successor,END:END})
    graph.add_edge(START,"intent")
    return graph.compile(checkpointer=saver,interrupt_after=["plan"])

def status(graph,journal,thread):
    snapshot=graph.get_state(cfg(thread))
    if not snapshot.values:
        return {"mode":"EXECUTIVE","thread_id":thread,"status":"RECOVERY_REQUIRED" if journal.attempts(thread) else "NOT_FOUND","approval_granted":False,"deployment_authorized":False},2
    e=unpack(snapshot.values)
    if e.thread_id!=thread:raise ContractRejected("THREAD_MISMATCH")
    w=e.workflow
    next_nodes=tuple(snapshot.next)
    attempts=journal.attempts(thread)
    if not set(e.completed)<=attempts or not attempts<=set(NODES):
        raise ContractRejected("ATTEMPT_JOURNAL_MISMATCH")
    phase=w.status if w else e.pre_intent_stop or "ADMITTED"
    expected=() if phase in TERMINAL else (NODES[len(e.completed)],)
    # A terminal plan failure may statically interrupt but has no pending task.
    if next_nodes!=expected:raise ContractRejected("CHECKPOINT_ROUTE_MISMATCH")
    uncertain=any(n in attempts for n in next_nodes)
    result={"mode":"EXECUTIVE","thread_id":thread,"status":"RECOVERY_REQUIRED" if uncertain else phase,
            "checkpoint_stage":phase,"completed_stages":list(STAGES[:len(e.completed)]),
            "pending_node":next_nodes[0] if next_nodes else None,
            "resume_required":bool(next_nodes) and not uncertain,
            "approval_granted":False,"deployment_authorized":False,
            "model_node_attempts":len(attempts&{"intent","architecture"}),
            "plan_node_attempts":int("plan" in attempts),
            "integrity":"LOCAL_UNVERIFIED",
            "model_usage":{"input_tokens_reported":sum(u.input_tokens for u in (e.intent_usage,e.architecture_usage) if u),
                           "output_tokens_reported":sum(u.output_tokens for u in (e.intent_usage,e.architecture_usage) if u),
                           "usage_complete":sum(u is not None for u in (e.intent_usage,e.architecture_usage))==len(attempts&{"intent","architecture"}),
                           "output_token_budget":640}}
    if w:
        result.update(request_id=w.request_id,trace_id=w.trace_id,failure_code=w.failure_code)
        if w.plan:
            result.update(plan_id=w.plan.plan_id,plan_sha256=w.plan.plan_sha256,
                          config_sha256=w.config_sha256,receipt_sha256=digest(e.receipt),
                          counts=w.summary.counts.model_dump(mode="json"))
    rc=0 if phase in {"PLAN_VALIDATED","AWAITING_APPROVAL"} and not uncertain else 2
    return result,rc

def run(settings,command,*,raw=None,thread=None,root=STORE,services=None,on_thread=None):
    # Admission before protected cloud/model operations; unknown names are not persisted.
    if command=="workflow-start":
        try:text,_=admit(raw)
        except ReasoningRejected:
            return {"mode":"EXECUTIVE","status":"CLARIFICATION_REQUIRED","approval_granted":False,
                    "deployment_authorized":False,"model_node_attempts":0,"plan_node_attempts":0},2
        thread="wf-"+uuid4().hex
        if on_thread:on_thread(thread)
    config=cfg(thread)
    # status does not construct live services, inspect catalog, or access credentials.
    with open_store(root) as (saver,journal):
        s=services if services is not None else (Services(settings) if command=="workflow-start" else None)
        graph=build_graph(s,saver,journal)
        if command=="workflow-start":
            e=Executive(thread_id=thread,input_text=text,**s.identity())
            if graph.get_state(config).values or journal.attempts(thread):raise ContractRejected("THREAD_EXISTS")
            try:graph.invoke({"envelope":canonical_bytes(e).decode("ascii")},config,durability="sync")
            except RecoveryRequired:pass
        elif command=="workflow-resume":
            report,rc=status(graph,journal,thread)
            if not report.get("resume_required"):return report,rc
            snapshot=graph.get_state(config)
            if s is None:
                s=Services(settings)
                graph=build_graph(s,saver,journal)
            s.check(unpack(snapshot.values))
            try:graph.invoke(None,config,durability="sync")
            except RecoveryRequired:pass
        elif command!="workflow-status":raise ContractRejected("INVALID_COMMAND")
        return status(graph,journal,thread)
