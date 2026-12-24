"""Synthetic plan JSON, real contracts, mocked cloud and subprocesses."""
import copy
import fcntl
import io
import json
from datetime import timedelta
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch,MagicMock
from types import SimpleNamespace
from core.contract_io import digest,ContractRejected,parse_contract
from core.settings import Settings
from core.planner_session import validate_empty_state,read_empty_state,assert_no_lock,StateFingerprint,STATE_KEY,backend
from core import planner_toolchain as tf
from core.plan_validation import validate_plan,ADDRESS
from agents import validation_agent as agent
from agents.terraform_agent import render
from schemas.plan import PlanArtifact,PlanSummary
from schemas.planner import PlannerReceipt
from schemas.workflow_state import WorkflowState
from schemas.common import stamp
from core.workflow_contract import advance
from test_gate08 import checked,ref,NOW
from core import planning_flow

PLAN_ID="plan-"+"1"*32
EMPTY={"version":4,"terraform_version":"1.14.8","serial":0,
       "lineage":"22345678-1234-1234-1234-123456789abc","outputs":{},"resources":[],"check_results":None}
CREDS={"AccessKeyId":"fixture","SecretAccessKey":"fixture","SessionToken":"fixture"}
FP=StateFingerprint("version-1","etag-1","a"*64)

def blob(d):return json.dumps(d).encode()

def inputs():
    t,r,i,d=ref();c=checked();settings=Settings(r.scope.account_id,r.scope.region,"fixture","b"*64)
    z=render(r,i,d,target=t,catalog=c,now=NOW)
    return settings,t,r,i,d,c,z

def plan_doc(sel):
    p=sel.parameters;q=p.requested
    tags={"Name":q.name,"Project":"HEPHAESTUS","Environment":"dev","ManagedBy":"Terraform","Module":"aws.ec2.private"}
    a={"ami":p.ami_id,"instance_type":q.instance_type,"subnet_id":p.subnet_id,
       "vpc_security_group_ids":[p.security_group_id],"associate_public_ip_address":False,
       "monitoring":True,"source_dest_check":True,"tags":tags,"volume_tags":dict(tags),
       "root_block_device":[{"encrypted":True,"volume_type":"gp3","volume_size":q.ebs_size_gb,"delete_on_termination":True}],
       "metadata_options":[{"http_endpoint":"enabled","http_tokens":"required","http_put_response_hop_limit":1,
                            "http_protocol_ipv6":"disabled","instance_metadata_tags":"disabled"}],
       "credit_specification":[{"cpu_credits":"standard"}],"iam_instance_profile":None,"key_name":None,"user_data":None,"user_data_base64":None}
    return {"format_version":"1.2","terraform_version":"1.14.8","applyable":True,"complete":True,"errored":False,
        "checks":[{"status":"pass","instances":[{"status":"pass"}]}],
        "planned_values":{"root_module":{"child_modules":[{"address":"module.workload","resources":[{"address":ADDRESS,"mode":"managed"}]}]}},
        "resource_changes":[{"address":ADDRESS,"module_address":"module.workload","mode":"managed",
           "type":"aws_instance","name":"this","provider_name":"registry.terraform.io/hashicorp/aws",
           "change":{"actions":["create"],"before":None,"after":a,"after_unknown":{"id":True,
                 "root_block_device":[{"device_name":True}],"tags":{k:False for k in tags}}}}]}

class StateTests(unittest.TestCase):
    def test_initial_empty_state(self):self.assertEqual(validate_empty_state(blob(EMPTY)),EMPTY)
    def test_nonempty_resource_rejected(self):
        with self.assertRaises(ContractRejected):validate_empty_state(blob(EMPTY|{"resources":[{"type":"aws_instance"}]}))
    def test_changed_serial_and_version(self):
        for changes in ({"serial":1},{"serial":False},{"version":True},{"terraform_version":"1.0.0"},{"lineage":"bad"},{"outputs":{"x":1}}):
            with self.subTest(changes=changes),self.assertRaises(ContractRejected):validate_empty_state(blob(EMPTY|changes))
    def test_duplicate_state_key(self):
        with self.assertRaises(ContractRejected):validate_empty_state(b'{"serial":0,"serial":1}')
    def test_exact_s3_read(self):
        cfg,*_=inputs();s=MagicMock();raw=blob(EMPTY)
        s.get_object.return_value={"Body":io.BytesIO(raw),"ContentLength":len(raw),"VersionId":"v1","ETag":"e1","ServerSideEncryption":"AES256"}
        f=read_empty_state(s,cfg)
        self.assertEqual(f.version_id,"v1")
        s.get_object.assert_called_once_with(Bucket=f"heph-dev-tfstate-{cfg.account}-{cfg.region}",Key=STATE_KEY,ExpectedBucketOwner=cfg.account)
        self.assertTrue(s.get_object.return_value["Body"].closed)
    def test_state_encryption_and_version_required(self):
        cfg,*_=inputs();raw=blob(EMPTY)
        for fields in ({"ServerSideEncryption":"aws:kms"},{"VersionId":"null"},{"ContentLength":65537}):
            s=MagicMock();s.get_object.return_value={"Body":io.BytesIO(raw),"ContentLength":len(raw),"VersionId":"v1","ETag":"e1","ServerSideEncryption":"AES256"}|fields
            with self.assertRaises(ContractRejected):read_empty_state(s,cfg)
    def test_lock_absent_and_exact_prefix(self):
        cfg,*_=inputs();s=MagicMock();s.list_objects_v2.return_value={"KeyCount":0,"IsTruncated":False}
        assert_no_lock(s,cfg)
        s.list_objects_v2.assert_called_once_with(Bucket=backend(cfg)["bucket"],Prefix=STATE_KEY+".tflock",MaxKeys=1,ExpectedBucketOwner=cfg.account)
        s.list_objects_v2.return_value={"KeyCount":1,"Contents":[{"Key":STATE_KEY+".tflock"}]}
        with self.assertRaisesRegex(ContractRejected,"STATE_LOCK_PRESENT"):assert_no_lock(s,cfg)
    def test_exact_backend(self):
        cfg,*_=inputs();b=backend(cfg)
        self.assertEqual(b["key"],STATE_KEY)
        self.assertEqual(b["workspace_key_prefix"],"heph-no-workspaces")
        self.assertEqual(b["allowed_account_ids"],[cfg.account])
        self.assertIs(b["encrypt"],True);self.assertIs(b["use_lockfile"],True)
        self.assertNotIn("access_key",b);self.assertNotIn("profile",b)

class PlanTests(unittest.TestCase):
    def setUp(self):*_,z=inputs();self.sel=z.selection;self.doc=plan_doc(self.sel)
    def check(self):return validate_plan(blob(self.doc),self.sel,PLAN_ID)
    def after(self):return self.doc["resource_changes"][0]["change"]["after"]
    def change(self):return self.doc["resource_changes"][0]["change"]
    def test_exact_create_redacted(self):
        s=self.check()
        self.assertEqual(s.counts.create,1)
        self.assertEqual(s.redaction_status,"REDACTED")
        self.assertNotIn(self.sel.parameters.ami_id,s.model_dump_json())
    def test_reject_other_actions(self):
        for a in (["update"],["delete"],["delete","create"],["no-op"],["read"],[]):
            self.change()["actions"]=a
            with self.assertRaises(ContractRejected):self.check()
    def test_reject_extra_resources(self):
        self.doc["resource_changes"]+=copy.deepcopy(self.doc["resource_changes"])
        with self.assertRaises(ContractRejected):self.check()
    def test_reject_wrong_address(self):
        self.doc["resource_changes"][0]["address"]="module.other.aws_instance.this"
        with self.assertRaises(ContractRejected):self.check()
    def test_reject_provider(self):
        self.doc["resource_changes"][0]["provider_name"]="example.invalid/provider/aws"
        with self.assertRaises(ContractRejected):self.check()
    def test_reject_import(self):
        self.change()["importing"]={"id":"example"}
        with self.assertRaises(ContractRejected):self.check()
    def test_reject_previous_address(self):
        self.doc["resource_changes"][0]["previous_address"]="aws_instance.old"
        with self.assertRaises(ContractRejected):self.check()
    def test_reject_existing_resource(self):
        self.change()["before"]={}
        with self.assertRaises(ContractRejected):self.check()
    def test_reject_unsafe_public_ip(self):
        self.after()["associate_public_ip_address"]=True
        with self.assertRaises(ContractRejected):self.check()
    def test_reject_unencrypted(self):
        self.after()["root_block_device"][0]["encrypted"]=False
        with self.assertRaises(ContractRejected):self.check()
    def test_reject_imds(self):
        self.after()["metadata_options"][0]["http_tokens"]="optional"
        with self.assertRaises(ContractRejected):self.check()
    def test_reject_disk_mismatch(self):
        self.after()["root_block_device"][0]["volume_size"]=31
        with self.assertRaises(ContractRejected):self.check()
    def test_reject_boolean_number(self):
        self.after()["associate_public_ip_address"]=0
        with self.assertRaises(ContractRejected):self.check()
    def test_reject_changed_image(self):
        self.after()["ami"]="ami-"+"9"*17
        with self.assertRaises(ContractRejected):self.check()
    def test_unknown_critical(self):
        self.change()["after_unknown"]["associate_public_ip_address"]=True
        with self.assertRaises(ContractRejected):self.check()
    def test_unknown_nested_critical(self):
        self.change()["after_unknown"]["root_block_device"]=[{"encrypted":True}]
        with self.assertRaises(ContractRejected):self.check()
    def test_reject_role_or_userdata(self):
        for key in ("iam_instance_profile","user_data","key_name","user_data_base64"):
            with self.subTest(key=key):
                self.after()[key]="unexpected"
                with self.assertRaises(ContractRejected):self.check()
                self.after()[key]=None
    def test_reject_missing_tags(self):
        self.after()["tags"].pop("Project")
        with self.assertRaises(ContractRejected):self.check()
    def test_reject_state_drift(self):
        self.doc["resource_drift"]=[{}]
        with self.assertRaises(ContractRejected):self.check()
    def test_reject_incomplete(self):
        self.doc["complete"]=False
        with self.assertRaises(ContractRejected):self.check()
    def test_reject_failed_checks(self):
        self.doc["checks"][0]["status"]="fail"
        with self.assertRaises(ContractRejected):self.check()
    def test_reject_unknown_checks(self):
        self.doc["checks"][0]["instances"][0]["status"]="unknown"
        with self.assertRaises(ContractRejected):self.check()
    def test_reject_plan_json_duplicate(self):
        with self.assertRaises(ContractRejected):validate_plan(b'{"format_version":"1.2","format_version":"1.1"}',self.sel,PLAN_ID)
    def test_reject_extra_planned_resource(self):
        self.doc["planned_values"]["root_module"]["resources"]=[{"address":"aws_s3_bucket.bad","mode":"managed"}]
        with self.assertRaises(ContractRejected):self.check()

class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.cfg,self.target,self.req,self.inv,self.des,self.cat,self.z=inputs()
        self.steps=[];self.raw=plan_doc(self.z.selection)
    def fake_run(self,step,work,env,**kw):
        self.steps.append(step)
        self.assertEqual(env["TF_WORKSPACE"],"default")
        self.assertEqual(env["AWS_EC2_METADATA_DISABLED"],"true")
        if step=="version":return blob({"terraform_version":"1.14.8","platform":"linux_amd64"})
        if step=="validate":return blob({"valid":True,"error_count":0})
        if step=="plan":(work/"review.tfplan").write_bytes(b"fixture-plan-not-executable")
        if step=="show":return blob(self.raw)
        return b""
    def go(self,store,states=None,run=None,now=lambda:NOW):
        with patch.object(tf,"verify_toolchain"),patch.object(agent,"open_planner",return_value=(dict(CREDS),object())), \
             patch.object(agent,"read_empty_state",side_effect=states or [FP,FP]),patch.object(agent,"assert_no_lock"),patch.object(tf,"run",side_effect=run or self.fake_run):
            return agent.create_plan(self.cfg,self.req,self.inv,self.des,self.z,target=self.target,catalog=self.cat,store=store,now=now)
    def test_bound_configuration_hash(self):
        b=agent.bind_backend(self.z,self.cfg)
        self.assertNotEqual(self.z.config_sha256,b.config_sha256)
        self.assertEqual(json.loads(dict(b.files)["main.tf.json"])["terraform"]["backend"]["s3"],backend(self.cfg))
        self.assertEqual(self.z.selection,b.selection)
    def test_bound_scope_mismatch(self):
        with self.assertRaises(ContractRejected):agent.bind_backend(self.z,Settings("999999999999",self.cfg.region,"fixture","a"*64))
    def test_real_fixed_argv_no_apply(self):
        self.assertEqual(set(tf.COMMANDS),{"version","init","validate","plan","show"})
        self.assertEqual(tf.COMMANDS["plan"][2],{2})
        self.assertIn("-lockfile=readonly",tf.COMMANDS["init"][0])
        self.assertNotIn("-lock=false",tf.COMMANDS["plan"][0])
        with self.assertRaises(ContractRejected):tf.run("apply",Path("/tmp"),{})
    def test_clean_env(self):
        import os
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"TF_CLI_ARGS_plan":"-destroy","AWS_PROFILE":"bad","HTTP_PROXY":"bad","TF_VAR_foo":"bad"}):
            env=tf.environment(Path(tmp),self.cfg,CREDS)
            for key in ("TF_CLI_ARGS_plan","AWS_PROFILE","HTTP_PROXY","TF_VAR_foo"):self.assertNotIn(key,env)
            self.assertEqual(env["AWS_ACCESS_KEY_ID"],"fixture")
    def test_complete_local_artifact(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);result=self.go(root)
            a=result.artifact;s=result.summary;p=result.receipt
            self.assertEqual(self.steps,["version","init","validate","plan","show"])
            self.assertEqual(a.summary_sha256,digest(s));self.assertEqual(p.artifact_sha256,digest(a))
            self.assertNotEqual(a.config_sha256,p.unbound_config_sha256)
            plan=root/a.artifact_key;self.assertTrue(plan.is_file())
            self.assertEqual(stat.S_IMODE(plan.stat().st_mode),0o600)
            self.assertEqual(stat.S_IMODE(plan.parent.stat().st_mode),0o700)
            self.assertEqual(parse_contract(PlanArtifact,(plan.parent/"artifact.json").read_bytes()),a)
            self.assertEqual(parse_contract(PlanSummary,(plan.parent/"summary.json").read_bytes()),s)
            self.assertEqual(parse_contract(PlannerReceipt,(plan.parent/"receipt.json").read_bytes()),p)
            self.assertEqual(a.plan_sha256,tf.file_sha(plan,agent.MAX_PLAN))
            self.assertEqual(sorted(x.name for x in root.iterdir()),[".planner.lock","plans"])
            self.assertTrue(p.state_unchanged);self.assertFalse(p.deployment_authorized)
    def test_state_changed_no_artifact(self):
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaisesRegex(ContractRejected,"STATE_CHANGED"):
                self.go(Path(t),states=[FP,StateFingerprint("other","etag-1","a"*64)])
            self.assertFalse((Path(t)/"plans").exists())
    def test_rejected_plan_not_published(self):
        self.raw["resource_changes"][0]["change"]["actions"]=["delete"]
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(ContractRejected):self.go(Path(t))
            self.assertFalse((Path(t)/"plans").exists())
    def test_validate_failure_never_plan(self):
        def run(step,work,env,**kw):
            if step=="validate":return blob({"valid":False,"error_count":1})
            return self.fake_run(step,work,env,**kw)
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaisesRegex(ContractRejected,"TERRAFORM_VALIDATE_REJECTED"):self.go(Path(t),run=run)
            self.assertNotIn("plan",self.steps)
    def test_plan_bytes_tamper(self):
        def run(step,work,env,**kw):
            data=self.fake_run(step,work,env,**kw)
            if step=="show":(work/"review.tfplan").write_bytes(b"changed")
            return data
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaisesRegex(ContractRejected,"PLAN_CHANGED"):self.go(Path(t),run=run)
    def test_override_rejected_before_plan(self):
        def run(step,work,env,**kw):
            out=self.fake_run(step,work,env,**kw)
            if step=="init":(work/"override.tf").write_text("bad")
            return out
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaisesRegex(ContractRejected,"WORKTREE_EXTRA"):self.go(Path(t),run=run)
            self.assertNotIn("plan",self.steps)
    def test_bad_provider_lock(self):
        with tempfile.TemporaryDirectory() as t:
            f=Path(t)/"provider.zip";f.write_bytes(b"fixture")
            with self.assertRaisesRegex(ContractRejected,"PROVIDER_HASH_MISMATCH"):tf.check_provider(f,('zh:'+tf.PROVIDER_SHA).encode())
    def test_concurrent_local_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            lock=Path(t)/".planner.lock"
            with lock.open("w") as f:
                fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
                with self.assertRaisesRegex(ContractRejected,"PLANNER_BUSY"):self.go(Path(t))
    def test_stale_before_plan(self):
        with tempfile.TemporaryDirectory() as t:
            times=iter([NOW,NOW+timedelta(seconds=301)])
            with self.assertRaisesRegex(ContractRejected,"NEEDS_DISCOVERY"):self.go(Path(t),now=lambda:next(times))
            self.assertNotIn("plan",self.steps)
    def test_workflow_plan_advancement(self):
        with tempfile.TemporaryDirectory() as t:
            z=self.go(Path(t));a=z.artifact
            common=dict(schema_version="1.0",request_id=self.req.request_id,trace_id=self.req.trace_id,
                        scope=self.req.scope,updated_at=stamp(NOW),request=self.req,inventory=self.inv,
                        desired_state=self.des,module_selection=self.z.selection,config_sha256=a.config_sha256)
            before=WorkflowState(**common,status="CONFIG_GENERATED")
            after=WorkflowState(**common,status="PLAN_VALIDATED",plan=a,summary=z.summary)
            self.assertEqual(advance(before,after,target=self.target,pin=self.cat.pin,now=NOW),after)

class RunnerTests(unittest.TestCase):
    def fake(self,t,text):
        p=Path(t)/"fake-terraform";p.write_text("#!/usr/bin/python3\n"+text+"\n");p.chmod(0o700);return p
    def test_bounded_runner_accepts_plan_exit_two(self):
        with tempfile.TemporaryDirectory() as t:
            p=self.fake(t,'import sys; print("fixture"); sys.exit(2)')
            with patch.object(tf,"TF",p):
                self.assertEqual(tf.run("plan",Path(t),{}),b"fixture\n")
                with self.assertRaisesRegex(ContractRejected,"TERRAFORM_VALIDATE_FAILED"):tf.run("validate",Path(t),{})
    def test_bounded_output_rejects_overflow(self):
        with tempfile.TemporaryDirectory() as t:
            p=self.fake(t,'print("x"*1024)')
            with patch.object(tf,"TF",p),patch.object(tf,"OUTPUT_MAX",64):
                with self.assertRaisesRegex(ContractRejected,"TERRAFORM_OUTPUT_LIMIT"):tf.run("version",Path(t),{})
    def test_timeout_kills_process(self):
        with tempfile.TemporaryDirectory() as t:
            p=self.fake(t,'import time; time.sleep(2)')
            with patch.object(tf,"TF",p),patch.dict(tf.COMMANDS,{"version":(["version"],.05,{0})}):
                with self.assertRaisesRegex(ContractRejected,"TERRAFORM_TIMEOUT"):tf.run("version",Path(t),{})

class FlowTests(unittest.TestCase):
    def test_end_to_end_report_redacts_private_data(self):
        cfg,target,req,inv,des,cat,z=inputs()
        base={"status":"CONFIG_GENERATED","stages":["INTENT_VALIDATED","DISCOVERED","DESIGN_PROPOSED","MODULE_SELECTED","CONFIG_GENERATED"],
            "request":req.model_dump(mode="json"),"inventory":inv.model_dump(mode="json"),"desired_state":des.model_dump(mode="json"),
            "module_selection":z.selection.model_dump(mode="json"),"config_manifest":z.manifest.model_dump(mode="json"),
            "root_configuration":json.loads(dict(z.files)["main.tf.json"]),"config_sha256":z.config_sha256,
            "module_selection_sha256":digest(z.selection),"model_budget":{"attempted_calls":2,"usage_complete":True}}
        runner=PlannerTests();runner.setUp()
        # Use the same exact fixture history, not a separate random request/trace.
        runner.cfg,runner.target,runner.req,runner.inv,runner.des,runner.cat,runner.z=cfg,target,req,inv,des,cat,z
        runner.raw=plan_doc(z.selection)
        with tempfile.TemporaryDirectory() as t:
            result=runner.go(Path(t))
            with patch.object(planning_flow,"load_verified",return_value=cat),patch.object(planning_flow,"verify_toolchain"),patch.object(planning_flow,"run_render",return_value=(base,0)),patch.object(planning_flow,"load_target",return_value=target),patch.object(planning_flow,"create_plan",return_value=result):
                r,rc=planning_flow.run_plan(cfg,b"fixture",now=lambda:NOW)
                self.assertEqual(rc,0);self.assertEqual(r["status"],"PLAN_VALIDATED")
                self.assertTrue(r["state_unchanged"]);self.assertTrue(r["plan_created"])
                self.assertFalse(r["approval_granted"]);self.assertFalse(r["deployment_authorized"])
                self.assertEqual(r["config_sha256"],result.artifact.config_sha256)
                self.assertNotIn(z.selection.parameters.ami_id,json.dumps(r))
                for k in planning_flow.PRIVATE:self.assertNotIn(k,r)

    def test_bad_toolchain_before_model(self):
        cfg,*_=inputs()
        with patch.object(planning_flow,"load_verified",return_value=checked()),patch.object(planning_flow,"verify_toolchain",side_effect=ContractRejected("PROVIDER_HASH_MISMATCH")),patch.object(planning_flow,"run_render") as render_call:
            r,rc=planning_flow.run_plan(cfg,b"request")
            self.assertEqual(rc,2);self.assertFalse(r["plan_created"]);render_call.assert_not_called()
    def test_ambiguous_stops_before_planner(self):
        cfg,*_=inputs()
        base={"status":"CLARIFICATION_REQUIRED","stages":[],"model_budget":{"attempted_calls":0}}
        with patch.object(planning_flow,"load_verified",return_value=checked()),patch.object(planning_flow,"verify_toolchain"),patch.object(planning_flow,"run_render",return_value=(base,2)),patch.object(planning_flow,"create_plan") as plan:
            r,rc=planning_flow.run_plan(cfg,b"bad")
            self.assertEqual(rc,2);self.assertEqual(r["status"],"CLARIFICATION_REQUIRED");plan.assert_not_called()
if __name__=="__main__":unittest.main()
