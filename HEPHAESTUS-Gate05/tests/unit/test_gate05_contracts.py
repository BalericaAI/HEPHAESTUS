import json
import unittest
from datetime import timedelta
from pydantic import ValidationError
from core.contract_io import canonical_bytes, digest, parse_contract, ContractRejected
from core.correlation import new_id
from core.request_boundary import bind_design, select_module, assert_inventory
from core.workflow_contract import advance
from schemas.common import stamp
from schemas.request import InfrastructureRequest, IntentProposal
from schemas.inventory import InventorySnapshot
from schemas.evidence import EvidenceEvent
from schemas.workflow_state import WorkflowState
from scripts.validation.gate05_demo import build_fixture, fixture_bytes, run_demo, NOW, corr

def wire(model, **updates):
    data=model.model_dump(mode="json")
    data.update(updates)
    return json.dumps(data).encode()

class ContractTests(unittest.TestCase):
    def setUp(self):
        self.target,self.pin,self.stages=build_fixture()
        self.final=self.stages[-1]
        self.request,self.inv,self.des,self.sel,self.plan,self.summary=(
            self.final.request,self.final.inventory,self.final.desired_state,
            self.final.module_selection,self.final.plan,self.final.summary)

    def test_valid_intent(self):
        intent=parse_contract(IntentProposal,fixture_bytes("intent-valid.json"))
        self.assertFalse(intent.parameters.public_ip)
        self.assertEqual(intent.parameters.ebs_size_gb,30)

    def test_bound_request(self):
        self.assertEqual(self.request.scope,self.target.scope)
        self.assertEqual(self.request.requester_ref,"lab-operator")
        self.assertRegex(self.request.request_id,r"^req-[0-9a-f]{32}$")

    def test_ids_unique(self):
        ids={new_id("req") for _ in range(100)}
        self.assertEqual(len(ids),100)

    def test_round_trip(self):
        for obj in (self.request,self.inv,self.des,self.sel,self.plan,self.summary,self.final):
            with self.subTest(model=type(obj).__name__):
                self.assertEqual(parse_contract(type(obj),canonical_bytes(obj)),obj)

    def test_digest_stable(self):
        raw=json.loads(canonical_bytes(self.request))
        reordered=json.dumps(dict(reversed(list(raw.items()))),indent=4).encode()
        self.assertEqual(digest(parse_contract(InfrastructureRequest,reordered)),digest(self.request))

    def test_digest_changes(self):
        other=parse_contract(InfrastructureRequest,wire(self.request,requester_ref="another-principal"))
        self.assertNotEqual(digest(other),digest(self.request))

    def test_inventory_graph(self):
        self.assertEqual(len(self.inv.resources),4)
        self.assertEqual(len(self.inv.edges),2)
        assert_inventory(self.request,self.inv,target=self.target,now=NOW)

    def test_empty_complete_inventory_is_structural_not_designable(self):
        empty=parse_contract(InventorySnapshot,wire(self.inv,resources=[],edges=[]))
        self.assertEqual(empty.completeness,"COMPLETE")
        with self.assertRaisesRegex(ContractRejected,"UNKNOWN_REFERENCE"):
            bind_design(fixture_bytes("design-valid.json"),request=self.request,inventory=empty,target=self.target,now=NOW)

    def test_partial_inventory_representation(self):
        errors=[{"operation":"describe_subnets","code":"ACCESS_DENIED"}]
        partial=parse_contract(InventorySnapshot,wire(self.inv,completeness="PARTIAL",errors=errors))
        self.assertEqual(partial.errors[0].code,"ACCESS_DENIED")

    def test_design_binding(self):
        self.assertEqual(self.des.inventory_sha256,digest(self.inv))
        self.assertEqual(self.des.request_sha256,digest(self.request))

    def test_deterministic_selection(self):
        self.assertEqual(select_module(self.des,pin=self.pin),self.sel)
        self.assertEqual(self.sel.catalog_sha256,self.pin.catalog_sha256)

    def test_plan_key_and_summary(self):
        self.assertEqual(self.plan.summary_sha256,digest(self.summary))
        self.assertEqual(self.summary.counts.create,1)
        self.assertIn(self.plan.plan_sha256,self.plan.artifact_key)

    def test_frozen_fields_and_tuples(self):
        with self.assertRaises(ValidationError):
            self.request.parameters.ebs_size_gb=50
        self.assertIsInstance(self.inv.resources,tuple)
        self.assertIsInstance(self.summary.changes,tuple)

    def test_valid_transitions(self):
        for a,b in zip(self.stages,self.stages[1:]):
            self.assertEqual(advance(a,b,target=self.target,pin=self.pin,now=NOW),b)

    def test_discovery_retry(self):
        first=self.stages[0]
        wait=WorkflowState(**corr(self.request),updated_at=stamp(NOW),request=self.request,
                           status="NEEDS_DISCOVERY",failure_code="DISCOVERY_INCOMPLETE")
        self.assertEqual(advance(first,wait,target=self.target,pin=self.pin,now=NOW),wait)
        self.assertEqual(advance(wait,self.stages[1],target=self.target,pin=self.pin,now=NOW),self.stages[1])

    def test_terminal_failure(self):
        failure=WorkflowState(**corr(self.request),updated_at=stamp(NOW),request=self.request,
                              status="FAILED",failure_code="INTERNAL")
        self.assertEqual(advance(self.stages[0],failure,target=self.target,pin=self.pin,now=NOW),failure)

    def test_evidence_label(self):
        e=EvidenceEvent(**corr(self.request),event_id=new_id("evt"),occurred_at=stamp(NOW),
            producer="workflow",event_type="awaiting_approval",outcome="SUCCESS",
            subject_sha256=digest(self.final),plan_id=self.plan.plan_id,integrity="LOCAL_UNVERIFIED")
        self.assertEqual(parse_contract(EvidenceEvent,canonical_bytes(e)),e)

    def test_demo_is_not_cloud_acceptance(self):
        d=run_demo()
        self.assertEqual(d["status"],"AWAITING_APPROVAL")
        self.assertFalse(d["deployment_authorized"])
        self.assertFalse(d["plan_artifact_exists"])
        self.assertFalse(d["aws_called"])
