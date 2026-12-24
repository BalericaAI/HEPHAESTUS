"""Gate 14 protocol, binding and real workflow tests with explicit external process seams."""
import copy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch,Mock
from core import policy_gate as pg, executive as ex
from core.contract_io import ContractRejected,digest,parse_contract
from agents import validation_agent as agent
from schemas.policy import PolicyReceipt,CHECK_IDS
from schemas.planner import PlannerReceipt
from security.gate14.selftest import fixture,cases
from gate14_fixture import fake_evaluate,fake_verify,PIN
import test_gate09 as g9
import test_gate10 as g10

ROOT=Path(__file__).resolve().parents[2]
def blob(x):return json.dumps(x,separators=(",",":")).encode()
def cv_output(failed=()):
    def row(cid,status):
        return {"check_id":cid,"resource":pg.ADDRESS,"resource_address":pg.ADDRESS,"check_result":{"result":status}}
    p=[row(cid,"PASSED") for cid in CHECK_IDS if cid not in failed]
    f=[row(cid,"FAILED") for cid in failed]
    return {"check_type":"terraform_plan","summary":{"passed":len(p),"failed":len(f),"skipped":0,
        "parsing_errors":0,"resource_count":1,"checkov_version":"3.2.495"},
        "results":{"passed_checks":p,"failed_checks":f,"skipped_checks":[],"parsing_errors":[]}}
def opa_output(allow=True,codes=()):
    return {"result":[{"expressions":[{"text":"data.heph.gate14.decision","value":{
        "policy_version":"heph-gate14-v1","allow":allow,"deny":list(codes)}}]}]}

class ProtocolTests(unittest.TestCase):
    def test_checkov_positive(self):self.assertTrue(pg.checkov_result(0,blob(cv_output())))
    def test_checkov_deny(self):self.assertFalse(pg.checkov_result(1,blob(cv_output(("CKV_AWS_88",)))))
    def test_checkov_exit_mismatch(self):
        with self.assertRaises(pg.PolicyEngineError):pg.checkov_result(0,blob(cv_output(("CKV_AWS_88",))))
    def test_checkov_empty_pass_rejected(self):
        d=cv_output();d["results"]["passed_checks"]=[];d["summary"]["passed"]=0
        with self.assertRaises(pg.PolicyEngineError):pg.checkov_result(0,blob(d))
    def test_checkov_partial_or_extra_rejected(self):
        for change in ("missing","duplicate","wrong_resource","unknown_check","skipped","parse_error","version","type","bool"):
            with self.subTest(change=change):
                d=cv_output();s=d["summary"];r=d["results"]
                if change=="missing":r["passed_checks"].pop();s["passed"]=3
                elif change=="duplicate":r["passed_checks"][0]=r["passed_checks"][-1]
                elif change=="wrong_resource":r["passed_checks"][0]["resource_address"]="other"
                elif change=="unknown_check":r["passed_checks"][0]["check_id"]="CKV_AWS_1000"
                elif change=="skipped":r["skipped_checks"]=[{}];s["skipped"]=1
                elif change=="parse_error":r["parsing_errors"]=["bad"];s["parsing_errors"]=1
                elif change=="version":s["checkov_version"]="latest"
                elif change=="type":d["check_type"]="terraform"
                else:s["failed"]=False
                with self.assertRaises(pg.PolicyEngineError):pg.checkov_result(0,blob(d))
    def test_checkov_engine_error(self):
        for rc in (2,127,-9):
            with self.assertRaises(pg.PolicyEngineError):pg.checkov_result(rc,blob(cv_output()))
    def test_output_duplicate_keys(self):
        with self.assertRaises(pg.PolicyEngineError):pg.parse_output(b'{"x":1,"x":2}')
    def test_opa_allow(self):self.assertEqual(pg.opa_result(0,blob(opa_output())),(True,()))
    def test_opa_deny(self):
        self.assertEqual(pg.opa_result(0,blob(opa_output(False,["HEPH-003-NETWORK"]))),(False,("HEPH-003-NETWORK",)))
    def test_opa_undefined(self):
        for d in ({},{"result":[]},{"result":[{"expressions":[]}]}):
            with self.assertRaises(pg.PolicyEngineError):pg.opa_result(0,blob(d))
    def test_opa_invalid_decisions(self):
        for d in (opa_output(False),opa_output(True,["HEPH-003-NETWORK"]),opa_output(False,["untrusted-text"]),opa_output(1)):
            with self.assertRaises(pg.PolicyEngineError):pg.opa_result(0,blob(d))
    def test_opa_wrong_query_or_multiple_results(self):
        d=opa_output();d["result"][0]["expressions"][0]["text"]="true"
        with self.assertRaises(pg.PolicyEngineError):pg.opa_result(0,blob(d))
        d=opa_output();d["result"]*=2
        with self.assertRaises(pg.PolicyEngineError):pg.opa_result(0,blob(d))
    def test_opa_nonzero(self):
        with self.assertRaises(pg.PolicyEngineError):pg.opa_result(1,blob(opa_output()))

class RuntimeTests(unittest.TestCase):
    def test_environment_does_not_pass_credential_or_proxy_overrides(self):
        with patch.dict("os.environ",{"AWS_ACCESS_KEY_ID":"fake","BC_API_KEY":"fake","HTTP_PROXY":"fake","CHECKOV_SKIP_CHECK":"CKV_AWS_8"}):
            e=pg.env(Path("/unused"))
            for k in ("AWS_ACCESS_KEY_ID","BC_API_KEY","HTTP_PROXY","CHECKOV_SKIP_CHECK"):self.assertNotIn(k,e)
            self.assertEqual(e["AWS_EC2_METADATA_DISABLED"],"true")
    def test_opa_command_rule_exact(self):
        rules=json.loads((ROOT/"security/agentsh/policies/heph-gate11.yaml").read_text())["command_rules"]
        opa=next(x for x in rules if x["name"]=="allow-gate14-opa-fixed")
        p=opa["args_patterns"][0]
        self.assertTrue(re.fullmatch(p," ".join(pg.OPA_ARGS)))
        for bad in ("run --server","eval true","eval --data /tmp/evil.rego true"," ".join(pg.OPA_ARGS)+" --bundle bad"):
            self.assertIsNone(re.fullmatch(p,bad))
    def test_checkov_command_rule_exact(self):
        rules=json.loads((ROOT/"security/agentsh/policies/heph-gate11.yaml").read_text())["command_rules"]
        c=next(x for x in rules if x["name"]=="allow-gate14-checkov-fixed")
        p=c["args_patterns"][0]
        self.assertTrue(re.fullmatch(p,"-I -B /opt/heph/runtime/security/gate14/checkov_entry.py"))
        self.assertIsNone(re.fullmatch(p,"-I -B /opt/heph/runtime/security/gate14/checkov_entry.py --soft-fail"))
    def test_missing_tool_fails(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(pg.PolicyEngineError):pg.bundle(Path(d),require_root=False)
    def test_process_timeout(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(pg.PolicyEngineError):pg.process([sys.executable,"-c","import time;time.sleep(5)"],Path(d),.03)
    def test_process_overflow(self):
        with tempfile.TemporaryDirectory() as d,patch.object(pg,"MAX_OUTPUT",100):
            with self.assertRaises(pg.PolicyEngineError):pg.process([sys.executable,"-c","print('x'*10000)"],Path(d),5)
    def test_both_engines_receive_same_plan(self):
        plan,expected=fixture();raw=blob(plan)
        def runner(args,work,timeout):
            self.assertEqual((work/"gate14-plan.json").read_bytes(),raw)
            self.assertEqual(json.loads((work/"gate14-input.json").read_bytes()),{"plan":plan,"expected":expected})
            self.assertEqual((work/"gate14-plan.json").stat().st_mode&0o777,0o600)
            return (0,blob(cv_output())) if "python3" in args[0] else (0,blob(opa_output()))
        with tempfile.TemporaryDirectory() as d,patch.object(pg,"bundle",return_value=PIN):
            res=pg.scan(raw,expected,Path(d),runner=runner)
            self.assertEqual(res[:4],(True,True,(),PIN));self.assertFalse(list(Path(d).iterdir()))
    def test_changed_input_fails(self):
        plan,expected=fixture()
        def runner(args,work,timeout):
            if "python3" in args[0]:
                (work/"gate14-plan.json").write_bytes(b"{}")
                return 0,blob(cv_output())
            return 0,blob(opa_output())
        with tempfile.TemporaryDirectory() as d,patch.object(pg,"bundle",return_value=PIN):
            with self.assertRaises(pg.PolicyEngineError):pg.scan(blob(plan),expected,Path(d),runner=runner)
            self.assertFalse(list(Path(d).iterdir()))
    def test_bundle_drift_fails(self):
        plan,expected=fixture()
        with tempfile.TemporaryDirectory() as d,patch.object(pg,"bundle",side_effect=[PIN,"a"*64]):
            runner=Mock(side_effect=[(0,blob(cv_output())),(0,blob(opa_output()))])
            with self.assertRaises(pg.PolicyEngineError):pg.scan(blob(plan),expected,Path(d),runner=runner)
    def test_fixed_fixture_cases(self):self.assertEqual([x[0] for x in cases()],["approved","public_ip","unapproved_subnet"])

class PlannerIntegrationTests(unittest.TestCase):
    def setup_planner(self):
        f=g9.PlannerTests();f.setUp()
        return f
    def plan(self,f,store,policy,states=(g9.FP,g9.FP,g9.FP)):
        with patch.object(g9.tf,"verify_toolchain"),patch.object(agent,"open_planner",return_value=(dict(g9.CREDS),object())), \
             patch.object(agent,"read_empty_state",side_effect=states),patch.object(agent,"assert_no_lock"), \
             patch.object(g9.tf,"run",side_effect=f.fake_run),patch.object(agent,"evaluate_policy",side_effect=policy):
            return agent.create_plan(f.cfg,f.req,f.inv,f.des,f.z,target=f.target,catalog=f.cat,store=store,now=lambda:g9.NOW)
    def test_denied_plan_never_published(self):
        f=self.setup_planner()
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(pg.PolicyDenied):self.plan(f,Path(d),pg.PolicyDenied("POLICY_DENIED"))
            self.assertFalse((Path(d)/"plans").exists());self.assertIn("show",f.steps)
    def test_engine_failure_never_published(self):
        f=self.setup_planner()
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(pg.PolicyEngineError):self.plan(f,Path(d),pg.PolicyEngineError("POLICY_ENGINE_FAILURE"))
            self.assertFalse((Path(d)/"plans").exists())
    def test_state_changed_during_policy_never_published(self):
        f=self.setup_planner()
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ContractRejected,"STATE_CHANGED"):
                self.plan(f,Path(d),fake_evaluate,(g9.FP,g9.FP,replace(g9.FP,version_id="other")))
            self.assertFalse((Path(d)/"plans").exists())
    def test_pass_binds_plan_receipt_without_raw_json(self):
        f=self.setup_planner()
        with tempfile.TemporaryDirectory() as d:
            z=self.plan(f,Path(d),fake_evaluate)
            p=z.receipt.policy
            self.assertEqual(p.plan_sha256,z.artifact.plan_sha256);self.assertEqual(p.selection_sha256,digest(f.z.selection))
            fake_verify(p,z.artifact,f.z.selection,f.cfg.release_sha256)
            names={x.name for x in (Path(d)/z.artifact.artifact_key).parent.iterdir()}
            self.assertFalse(any("gate14-" in name or "plan.json"==name for name in names))
    def test_policy_receipt_not_optional(self):
        f=self.setup_planner()
        with tempfile.TemporaryDirectory() as d:
            z=self.plan(f,Path(d),fake_evaluate)
            data=z.receipt.model_dump(mode="json");data.pop("policy")
            with self.assertRaises(ContractRejected):parse_contract(PlannerReceipt,blob(data))
    def test_review_rejects_policy_bundle_or_plan_mismatch(self):
        f=self.setup_planner()
        with tempfile.TemporaryDirectory() as d:
            z=self.plan(f,Path(d),fake_evaluate)
            for p in (z.receipt.policy.model_copy(update={"plan_sha256":"c"*64}),z.receipt.policy.model_copy(update={"policy_bundle_sha256":"c"*64})):
                with self.assertRaises(pg.PolicyEngineError):fake_verify(p,z.artifact,f.z.selection,f.cfg.release_sha256)

class ExecutiveTests(unittest.TestCase):
    def run_case(self,error,status,code):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"w";root.mkdir(mode=0o700)
            plan=Path(d)/"p";plan.mkdir(mode=0o700)
            s=g10.Fixture(plan);s.plan=Mock(side_effect=error)
            out,rc=ex.run(s.settings,"workflow-start",raw=g10.REQUEST,root=root,services=s)
            self.assertEqual((out["status"],out["failure_code"],rc),(status,code,2))
            self.assertFalse(out["deployment_authorized"]);self.assertFalse(out["approval_granted"])
            self.assertFalse(out["resume_required"]);self.assertNotIn("plan_id",out)
    def test_denial_terminal(self):self.run_case(pg.PolicyDenied("POLICY_DENIED"),"REJECTED","POLICY_DENIED")
    def test_engine_failure_terminal(self):self.run_case(pg.PolicyEngineError("POLICY_ENGINE_FAILURE"),"FAILED","POLICY_ENGINE_FAILURE")
    def test_pass_same_receipt_on_resume(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"w";root.mkdir(mode=0o700)
            plan=Path(d)/"p";plan.mkdir(mode=0o700)
            s=g10.Fixture(plan)
            first,rc=ex.run(s.settings,"workflow-start",raw=g10.REQUEST,root=root,services=s)
            self.assertEqual(rc,0);self.assertEqual(first["policy_decision"],"PASS")
            final,rc=ex.run(s.settings,"workflow-resume",thread=first["thread_id"],root=root,services=s)
            self.assertEqual((final["status"],rc),("AWAITING_APPROVAL",0))
            self.assertEqual(final["policy_receipt_sha256"],first["policy_receipt_sha256"])
            self.assertEqual(final["checkov_passed"],list(CHECK_IDS));self.assertIs(final["opa_allow"],True)
            self.assertFalse(final["deployment_authorized"])

if __name__=="__main__":unittest.main()
