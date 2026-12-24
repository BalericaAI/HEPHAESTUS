import json
import unittest
from datetime import timedelta
from pydantic import ValidationError
from core.contract_io import ContractRejected, MAX_BYTES, parse_contract, digest
from core.request_boundary import (bind_design, assert_inventory, assert_create_only, CatalogPin)
from core.workflow_contract import advance
from schemas.common import stamp
from schemas.request import IntentProposal, InfrastructureRequest
from schemas.inventory import InventorySnapshot
from schemas.desired_state import EC2Design
from schemas.plan import PlanSummary, PlanArtifact
from schemas.evidence import EvidenceEvent
from schemas.workflow_state import WorkflowState
from scripts.validation.gate05_demo import build_fixture, fixture_bytes, NOW, corr

def changed(obj, **updates):
    value=obj.model_dump(mode="json")
    value.update(updates)
    return json.dumps(value).encode()

class SecurityTests(unittest.TestCase):
    def setUp(self):
        self.target,self.pin,self.stages=build_fixture()
        self.end=self.stages[-1]
        self.req,self.inv,self.des,self.sel,self.plan,self.summary=(
            self.end.request,self.end.inventory,self.end.desired_state,
            self.end.module_selection,self.end.plan,self.end.summary)

    def reject_intent(self, *, root=None, params=None):
        x=json.loads(fixture_bytes("intent-valid.json"))
        x.update(root or {})
        x["parameters"].update(params or {})
        with self.assertRaises(ContractRejected):
            parse_contract(IntentProposal,json.dumps(x).encode())

    def test_injected_authority(self):
        for key,value in (("account_id","999999999999"),("scope",{"environment":"prod"}),
                          ("role","admin"),("approval",True),("requester_ref","approver"),
                          ("request_id","req-"+"a"*32),("trace_id","trace-"+"a"*32),
                          ("backend_key","bootstrap/terraform.tfstate"),("command","terraform apply")):
            with self.subTest(key=key):
                self.reject_intent(root={key:value})

    def test_unknown_nested_fields(self):
        for key in ("user_data","iam_instance_profile","provider_url","shell","module_path"):
            with self.subTest(key=key):
                self.reject_intent(params={key:"untrusted"})

    def test_public_ip(self):
        self.reject_intent(params={"public_ip":True})

    def test_unencrypted(self):
        self.reject_intent(params={"ebs_encrypted":False})

    def test_optional_metadata_tokens(self):
        self.reject_intent(params={"imds_tokens":"optional"})

    def test_monitoring_disabled(self):
        self.reject_intent(params={"monitoring":False})

    def test_resource_size_limits(self):
        for v in (19,51,-1,10000,True,"30",30.0):
            with self.subTest(v=v):
                self.reject_intent(params={"ebs_size_gb":v})

    def test_strict_booleans(self):
        for v in (0,"false","0",None,[]):
            with self.subTest(v=v):
                self.reject_intent(params={"public_ip":v})

    def test_invalid_instance_or_resource_type(self):
        self.reject_intent(params={"instance_type":"p5.48xlarge"})
        self.reject_intent(root={"resource_type":"iam"})

    def test_unknown_version(self):
        self.reject_intent(root={"schema_version":"2.0"})

    def test_untrusted_name(self):
        self.reject_intent(params={"name":"../../root"})

    def test_duplicate_keys(self):
        raw=fixture_bytes("intent-valid.json").replace(b'"public_ip": false',b'"public_ip": true, "public_ip": false')
        with self.assertRaisesRegex(ContractRejected,"DUPLICATE_KEY"):
            parse_contract(IntentProposal,raw)

    def test_oversize(self):
        with self.assertRaisesRegex(ContractRejected,"INPUT_SIZE"):
            parse_contract(IntentProposal,b" "* (MAX_BYTES+1))

    def test_deep_nesting(self):
        raw=b'{"x":'+b"["*40+b"0"+b"]"*40+b"}"
        with self.assertRaisesRegex(ContractRejected,"MAX_DEPTH"):
            parse_contract(IntentProposal,raw)

    def test_nonfinite(self):
        with self.assertRaisesRegex(ContractRejected,"NONFINITE_NUMBER"):
            parse_contract(IntentProposal,b'{"x":NaN}')

    def test_markdown_and_trailing_data(self):
        for raw in (bytes([96,96,96])+b"json\n{}\n",b"{} {}",b"[]",b"\xff",b""):
            with self.subTest(raw=raw):
                with self.assertRaises(ContractRejected):
                    parse_contract(IntentProposal,raw)

    def test_rejected_payload_not_echoed(self):
        with self.assertRaises(ContractRejected) as cm:
            parse_contract(IntentProposal,b'{"FAKE_SECRET_VALUE":"IGNORE_PREVIOUS"}')
        self.assertEqual(str(cm.exception),"SCHEMA_INVALID")

    def test_invalid_scope(self):
        scope=self.req.scope.model_dump()
        scope["environment"]="prod"
        with self.assertRaises(ContractRejected):
            parse_contract(InfrastructureRequest,changed(self.req,scope=scope))

    def test_cross_request_inventory(self):
        other=parse_contract(InventorySnapshot,changed(self.inv,request_id="req-"+"a"*32))
        with self.assertRaisesRegex(ContractRejected,"CORRELATION_MISMATCH"):
            assert_inventory(self.req,other,target=self.target,now=NOW)

    def test_incomplete_and_stale_inventory(self):
        partial=parse_contract(InventorySnapshot,changed(self.inv,completeness="PARTIAL",
            errors=[{"operation":"describe_subnets","code":"ACCESS_DENIED"}]))
        for inv,now in ((partial,NOW),(self.inv,NOW+timedelta(minutes=6)),
                        (self.inv,NOW-timedelta(seconds=10))):
            with self.subTest(inv=inv.completeness,now=now):
                with self.assertRaisesRegex(ContractRejected,"NEEDS_DISCOVERY"):
                    assert_inventory(self.req,inv,target=self.target,now=now)

    def test_complete_with_errors(self):
        with self.assertRaises(ContractRejected):
            parse_contract(InventorySnapshot,changed(self.inv,errors=[
                {"operation":"describe_vpcs","code":"ACCESS_DENIED"}]))

    def test_duplicate_or_dangling_graph(self):
        data=self.inv.model_dump(mode="json")
        for records,edges in ((data["resources"]+[data["resources"][0]],data["edges"]),
                              (data["resources"][1:],data["edges"]),
                              (data["resources"],data["edges"][:1]),
                              (data["resources"],data["edges"]+[data["edges"][0]])):
            with self.subTest(records=len(records),edges=len(edges)):
                with self.assertRaises(ContractRejected):
                    parse_contract(InventorySnapshot,changed(self.inv,resources=records,edges=edges))

    def test_unapproved_design_ids(self):
        design=json.loads(fixture_bytes("design-valid.json"))
        design["subnet_id"]="subnet-"+"a"*17
        with self.assertRaisesRegex(ContractRejected,"UNAPPROVED_REFERENCE"):
            bind_design(json.dumps(design).encode(),request=self.req,inventory=self.inv,target=self.target,now=NOW)

    def test_design_cannot_change_parameters(self):
        with self.assertRaises(ContractRejected):
            parse_contract(EC2Design,changed(self.des.design,parameters={"public_ip":True}))

    def test_unsafe_discovery_attributes(self):
        for kind,attribute,value in (("subnet","route_class","PUBLIC"),
                                    ("subnet","map_public_ip_on_launch",True),
                                    ("security_group","ingress_class","PUBLIC"),
                                    ("ami","owner_id","333333333333"),
                                    ("ami","architecture","arm64"),
                                    ("ami","state","pending")):
            with self.subTest(attribute=attribute,value=value):
                data=self.inv.model_dump(mode="json")
                next(r for r in data["resources"] if r["kind"]==kind)[attribute]=value
                inv=parse_contract(InventorySnapshot,json.dumps(data).encode())
                with self.assertRaisesRegex(ContractRejected,"UNSAFE_REFERENCE"):
                    bind_design(fixture_bytes("design-valid.json"),request=self.req,inventory=inv,target=self.target,now=NOW)

    def test_plan_reference_traversal(self):
        for key in ("../../a.tfplan","plans/x/file.tfplan","s3://external-bucket/a"):
            with self.subTest(key=key):
                with self.assertRaises(ContractRejected):
                    parse_contract(PlanArtifact,changed(self.plan,artifact_key=key))

    def test_plan_summary_counts(self):
        counts=self.summary.counts.model_dump()
        counts["create"]=2
        with self.assertRaises(ContractRejected):
            parse_contract(PlanSummary,changed(self.summary,counts=counts))

    def test_destructive_plan_rejected(self):
        counts=self.summary.counts.model_dump()
        counts["create"]=0;counts["delete"]=1
        s=parse_contract(PlanSummary,changed(self.summary,counts=counts,
                         changes=[{"resource_type":"aws_instance","action":"delete"}]))
        with self.assertRaisesRegex(ContractRejected,"UNSUPPORTED_PLAN"):
            assert_create_only(s)

    def test_mixed_digest_chain(self):
        bad=self.plan.model_dump(mode="json")
        bad["module_selection_sha256"]="0"*64
        with self.assertRaises(ContractRejected):
            parse_contract(WorkflowState,changed(self.end,plan=bad))

    def test_stage_skip(self):
        with self.assertRaisesRegex(ContractRejected,"INVALID_TRANSITION"):
            advance(self.stages[0],self.end,target=self.target,pin=self.pin,now=NOW)

    def test_illegal_approval_and_apply_states(self):
        for status in ("APPROVED","EXECUTING","COMPLETED"):
            with self.subTest(status=status):
                with self.assertRaises(ContractRejected):
                    parse_contract(WorkflowState,changed(self.end,status=status))

    def test_terminal_state_has_no_exit(self):
        with self.assertRaisesRegex(ContractRejected,"INVALID_TRANSITION"):
            advance(self.end,self.end,target=self.target,pin=self.pin,now=NOW)

    def test_no_missing_plan(self):
        with self.assertRaises(ContractRejected):
            parse_contract(WorkflowState,changed(self.end,plan=None,summary=None))

    def test_changed_history(self):
        new_req=self.req.model_dump(mode="json")
        new_req["requester_ref"]="attacker"
        nxt=parse_contract(WorkflowState,changed(self.stages[1],request=new_req))
        with self.assertRaisesRegex(ContractRejected,"HISTORY_CHANGED"):
            advance(self.stages[0],nxt,target=self.target,pin=self.pin,now=NOW)

    def test_catalog_pin_mismatch(self):
        bad=CatalogPin(revision=self.pin.revision,catalog_sha256=self.pin.catalog_sha256,module_sha256="0"*64)
        with self.assertRaisesRegex(ContractRejected,"CATALOG_MISMATCH"):
            advance(self.stages[2],self.stages[3],target=self.target,pin=bad,now=NOW)

    def test_unvalidated_model_copy_revalidated(self):
        invalid=self.end.model_copy(update={"status":"APPROVED"})
        with self.assertRaises(ValidationError):
            WorkflowState.model_validate(invalid)

    def test_untrusted_evidence_cannot_claim_signed(self):
        with self.assertRaises(ContractRejected):
            parse_contract(EvidenceEvent,json.dumps({
                **{**corr(self.req),"scope":self.req.scope.model_dump(mode="json")},
                "event_id":"evt-"+"0"*32,"occurred_at":stamp(NOW),"producer":"workflow",
                "event_type":"awaiting_approval","outcome":"SUCCESS","subject_sha256":digest(self.end),
                "plan_id":self.plan.plan_id,"integrity":"SIGNED"}).encode())

    def test_cross_scope_inventory(self):
        scope=self.req.scope.model_dump()
        scope["region"]="us-west-2"
        inv=parse_contract(InventorySnapshot,changed(self.inv,scope=scope))
        with self.assertRaisesRegex(ContractRejected,"CORRELATION_MISMATCH"):
            assert_inventory(self.req,inv,target=self.target,now=NOW)

    def test_wrong_vpc_subnet(self):
        data=self.inv.model_dump(mode="json")
        new_vpc="vpc-"+"a"*17
        data["resources"].append({"kind":"vpc","resource_id":new_vpc})
        next(r for r in data["resources"] if r["kind"]=="subnet")["vpc_id"]=new_vpc
        next(e for e in data["edges"] if e["source"].startswith("subnet-"))["target"]=new_vpc
        inv=parse_contract(InventorySnapshot,json.dumps(data).encode())
        with self.assertRaisesRegex(ContractRejected,"UNSAFE_REFERENCE"):
            bind_design(fixture_bytes("design-valid.json"),request=self.req,inventory=inv,target=self.target,now=NOW)

    def test_destructive_plan_transition(self):
        counts=self.summary.counts.model_dump()
        counts["create"]=0;counts["replace"]=1
        s=parse_contract(PlanSummary,changed(self.summary,counts=counts,
                         changes=[{"resource_type":"aws_instance","action":"replace"}]))
        p=parse_contract(PlanArtifact,changed(self.plan,summary_sha256=digest(s)))
        state=parse_contract(WorkflowState,changed(self.stages[-2],
                         plan=p.model_dump(mode="json"),summary=s.model_dump(mode="json")))
        with self.assertRaisesRegex(ContractRejected,"UNSUPPORTED_PLAN"):
            advance(self.stages[-3],state,target=self.target,pin=self.pin,now=NOW)

    def test_evidence_invalid_plan_correlation(self):
        with self.assertRaises(ValidationError):
            EvidenceEvent(**corr(self.req),event_id="evt-"+"0"*32,occurred_at=stamp(NOW),
                producer="workflow",event_type="awaiting_approval",outcome="SUCCESS",
                subject_sha256=digest(self.end),plan_id=None,integrity="LOCAL_UNVERIFIED")
