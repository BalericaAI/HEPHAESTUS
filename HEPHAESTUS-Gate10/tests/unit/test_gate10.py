"""Real compiled LangGraph + SQLite, fixture-only AWS/Bedrock/TF ports."""
from pathlib import Path
from datetime import timedelta
from dataclasses import replace
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from core import executive as ex, executive_review as review
from core.workflow_store import open_store
from core.contract_io import ContractRejected
from core.settings import Settings
from agents import validation_agent as agent
from core import planner_toolchain as tf
from integrations.bedrock.reasoning_client import BudgetedReasoner
from tools.aws.discovery import collect
from test_gate07 import REQUEST,Model,response,idecision,choice
from test_gate06 import ctx,Fake,baseline,NOW
from test_gate08 import checked
from test_gate09 import plan_doc,blob,FP,CREDS

class Fixture(ex.Services):
    def __init__(self,root):
        _,self.target=ctx()
        self.settings=Settings(self.target.scope.account_id,self.target.scope.region,"fixture","b"*64)
        self.catalog=checked();self.clock=NOW;self.now=lambda:self.clock
        self.plan_store=root;self.model=Model(response(idecision()),response(choice()))
        self.ec2=Fake(baseline());self.steps=[];self.reviews=0;self.fp=FP;self.discoveries=0
    def reasoner(self):return BudgetedReasoner(self.model,self.settings.model)
    def discovery(self,request):
        self.discoveries+=1
        return collect(self.ec2,request,self.target,now=self.now)
    def plan(self,w,z):
        def fake_run(step,work,env,**kw):
            self.steps.append(step)
            if step=="version":return blob({"terraform_version":"1.14.8","platform":"linux_amd64"})
            if step=="validate":return blob({"valid":True,"error_count":0})
            if step=="plan":(work/"review.tfplan").write_bytes(b"fixture-plan-not-executable")
            if step=="show":return blob(plan_doc(z.selection))
            return b""
        with patch.object(tf,"verify_toolchain"),patch.object(tf,"run",side_effect=fake_run), \
            patch.object(agent,"open_planner",return_value=(dict(CREDS),object())), \
            patch.object(agent,"assert_no_lock"),patch.object(agent,"read_empty_state",return_value=FP):
            return super().plan(w,z)
    def review(self,w,receipt):
        self.reviews+=1
        with patch.object(review,"open_planner",return_value=(dict(CREDS),object())), \
            patch.object(review,"assert_no_lock"),patch.object(review,"read_empty_state",return_value=self.fp):
            return super().review(w,receipt)

class ExecutiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/"workflow";self.root.mkdir(mode=0o700)
        self.plan=Path(self.tmp.name)/"planner";self.plan.mkdir(mode=0o700)
        self.s=Fixture(self.plan)
    def run_command(self,cmd,thread=None,raw=None):
        return ex.run(self.s.settings,cmd,thread=thread,raw=raw,root=self.root,services=self.s if cmd!="workflow-status" else None)
    def start(self):
        r,rc=self.run_command("workflow-start",raw=REQUEST)
        self.assertEqual((r["status"],rc),("PLAN_VALIDATED",0),r)
        self.assertTrue(r["resume_required"]);self.assertEqual(r["pending_node"],"review")
        return r
    def resume(self,r):return self.run_command("workflow-resume",thread=r["thread_id"])
    def test_real_pause_reopen_and_resume(self):
        r=self.start();events=list(self.s.steps)
        self.assertEqual(events,["version","init","validate","plan","show"])
        with patch.object(ex,"Services",side_effect=AssertionError("status opened services")):
            status,rc=self.run_command("workflow-status",thread=r["thread_id"])
        self.assertEqual(status,r)
        a,rc=self.resume(r)
        self.assertEqual((a["status"],rc),("AWAITING_APPROVAL",0),a)
        self.assertEqual(a["completed_stages"],list(ex.STAGES))
        for k in ("thread_id","plan_id","plan_sha256","receipt_sha256","config_sha256","counts"):
            self.assertEqual(r[k],a[k])
        self.assertFalse(a["approval_granted"]);self.assertFalse(a["deployment_authorized"])
        self.assertEqual(len(self.s.model.calls),2);self.assertEqual(self.s.steps,events);self.assertEqual(self.s.reviews,1)
        self.assertEqual(self.resume(r),(a,0));self.assertEqual(self.s.reviews,1)
    def isolated(self,command,thread="",crash=False):
        code="""
import sys,os,json
from pathlib import Path
from test_gate10 import Fixture,ex,REQUEST
s=Fixture(Path(sys.argv[2]))
command=sys.argv[3]
if command=="workflow-resume":
    def forbidden(*a,**k):raise AssertionError("unexpected repeated effect")
    s.reasoner=forbidden;s.discovery=forbidden;s.plan=forbidden
if sys.argv[5]=="True":
    original=s.plan
    def crash(w,z):
        original(w,z)
        os._exit(71)
    s.plan=crash
r,rc=ex.run(s.settings,command,root=Path(sys.argv[1]),services=s,
            thread=sys.argv[4] or None,raw=REQUEST if command=="workflow-start" else None,
            on_thread=lambda t:print(t,flush=True) if sys.argv[5]=="True" else None)
print(json.dumps(r));sys.exit(rc)
"""
        env=dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parent)+os.pathsep+str(Path(__file__).resolve().parents[2]))
        return subprocess.run([sys.executable,"-c",code,str(self.root),str(self.plan),command,thread,str(crash)],
                              env=env,capture_output=True,text=True,timeout=20)
    def test_distinct_processes_start_and_resume(self):
        p=self.isolated("workflow-start")
        self.assertEqual(p.returncode,0,p.stderr)
        r=json.loads(p.stdout);self.assertEqual(r["status"],"PLAN_VALIDATED")
        p=self.isolated("workflow-resume",r["thread_id"])
        self.assertEqual(p.returncode,0,p.stderr)
        a=json.loads(p.stdout);self.assertEqual(a["status"],"AWAITING_APPROVAL")
        self.assertEqual(a["plan_sha256"],r["plan_sha256"])
    def test_hard_process_exit_after_plan_publication(self):
        p=self.isolated("workflow-start",crash=True)
        self.assertEqual(p.returncode,71,p.stderr)
        thread=p.stdout.strip()
        r,rc=self.run_command("workflow-status",thread=thread)
        self.assertEqual((r["status"],r["pending_node"],rc),("RECOVERY_REQUIRED","plan",2))
        p=self.isolated("workflow-resume",thread)
        self.assertEqual(p.returncode,2,p.stderr)
        self.assertEqual(json.loads(p.stdout),r)
        self.assertEqual(len(list(self.plan.rglob("*.tfplan"))),1)
    def test_private_metadata_missing(self):
        r=self.start();next(self.plan.rglob("summary.json")).unlink()
        a,rc=self.resume(r);self.assertIn(a["status"],{"REJECTED","FAILED"});self.assertEqual(rc,2)
    def test_no_resume_input_or_authorization_contract(self):
        r=self.start()
        with open_store(self.root) as (saver,journal):
            g=ex.build_graph(self.s,saver,journal);e=ex.unpack(g.get_state(ex.cfg(r["thread_id"])).values)
            with self.assertRaises(ValueError):ex.evolve(e,approval_granted=True)
        a,rc=self.resume(r);self.assertFalse(a["deployment_authorized"])
    def test_history_and_permissions(self):
        r=self.start()
        with open_store(self.root) as (saver,journal):
            g=ex.build_graph(self.s,saver,journal)
            states=[ex.unpack(x.values).workflow.status for x in g.get_state_history(ex.cfg(r["thread_id"])) if x.values and ex.unpack(x.values).workflow]
        self.assertEqual(states,list(reversed(ex.STAGES[:6])))
        for f in self.root.iterdir():self.assertEqual(f.stat().st_mode&0o077,0)
    def test_invalid_admission_no_store(self):
        r,rc=self.run_command("workflow-start",raw=b"create an admin")
        self.assertEqual((r["status"],rc),("CLARIFICATION_REQUIRED",2))
        self.assertFalse(list(self.root.iterdir()));self.assertFalse(self.s.model.calls)
    def test_stale_resume(self):
        r=self.start();self.s.clock=NOW+timedelta(seconds=301)
        a,rc=self.resume(r);self.assertEqual((a["status"],rc),("REJECTED",2))
        self.assertEqual(a["failure_code"],"STALE_INVENTORY");self.assertEqual(len(self.s.model.calls),2)
    def test_changed_plan(self):
        r=self.start();next(self.plan.rglob("*.tfplan")).write_bytes(b"tampered")
        a,rc=self.resume(r);self.assertEqual((a["status"],rc),("REJECTED",2))
        self.assertEqual(a["plan_id"],r["plan_id"])
    def test_changed_receipt(self):
        r=self.start();next(self.plan.rglob("receipt.json")).write_bytes(b"{}")
        self.assertEqual(self.resume(r)[0]["status"],"REJECTED")
    def test_state_version_changed(self):
        r=self.start();self.s.fp=replace(FP,version_id="other")
        self.assertEqual(self.resume(r)[0]["status"],"REJECTED")
    def test_release_changed_no_resume(self):
        r=self.start();self.s.settings=replace(self.s.settings,release_sha256="c"*64)
        with self.assertRaisesRegex(ContractRejected,"WORKFLOW_PIN_CHANGED"):self.resume(r)
        self.assertEqual(self.s.reviews,0)
    def test_wrong_thread(self):
        r,rc=self.run_command("workflow-status",thread="wf-"+"0"*32)
        self.assertEqual((r["status"],rc),("NOT_FOUND",2))
        with self.assertRaises(ContractRejected):self.run_command("workflow-resume",thread="../../etc")
    def test_uncertain_plan_attempt_never_replays(self):
        original=self.s.plan
        def crash(w,z):
            original(w,z)
            raise RuntimeError("simulated termination after publication before checkpoint")
        self.s.plan=crash
        with self.assertRaises(RuntimeError):self.run_command("workflow-start",raw=REQUEST)
        with sqlite3.connect(self.root/"attempts.sqlite") as db:
            thread=db.execute("select distinct thread from attempts").fetchone()[0]
        self.s.plan=original
        a,rc=self.run_command("workflow-status",thread=thread)
        self.assertEqual((a["status"],rc,a["pending_node"]),("RECOVERY_REQUIRED",2,"plan"))
        self.assertEqual(self.run_command("workflow-resume",thread=thread),(a,rc))
        self.assertEqual(self.s.steps.count("plan"),1)
    def test_model_stop_never_discovery(self):
        self.s.model=Model(response(idecision(),stopReason="max_tokens"))
        a,rc=self.run_command("workflow-start",raw=REQUEST)
        self.assertEqual((a["status"],rc),("REJECTED",2));self.assertEqual(self.s.discoveries,0)
    def test_reject_symlink_checkpoint(self):
        (self.root/"checkpoints.sqlite").symlink_to("/etc/passwd")
        with self.assertRaises(ContractRejected):self.run_command("workflow-status",thread="wf-"+"0"*32)
    def test_concurrent_writer(self):
        with open_store(self.root):
            with self.assertRaisesRegex(ContractRejected,"WORKFLOW_BUSY"):self.run_command("workflow-status",thread="wf-"+"0"*32)

if __name__=="__main__":unittest.main()
