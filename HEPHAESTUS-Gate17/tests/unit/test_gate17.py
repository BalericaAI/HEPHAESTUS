"""Actual signatures/ciphertext/journals, fixture workflow and mocked AWS/Terraform."""
import copy,io,json,os,subprocess,tempfile,unittest,zipfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch,MagicMock
from types import SimpleNamespace
from core.contract_io import digest
from core.settings import Settings
from core.catalog import TF_FILES
from schemas.common import stamp
from schemas.execution import *
from scripts.operations import gate17_authority as auth,gate17_role as role,gate17_toolchain as tc,gate17_live as live
from scripts.operations import gate15_ledger as l,gate16_authority as a
from security.gate17 import plan_export as export
from security.gate15 import capture as c,wire as w
import test_gate16 as g16
import test_gate09 as g9
import test_gate10 as g10

def replace(model,**kw):return type(model).model_validate_json(model.model_copy(update=kw).model_dump_json(by_alias=True),strict=True)

# Real archive structure with synthetic tfplan payload; actual native layout
# independently checked against Terraform 1.14.8 in native validation.
def zip_plan(bound,changes=None):
    f=dict(bound.files)
    files={"tfconfig/m-/main.tf.json":f["main.tf.json"],
      **{"tfconfig/m-workload/"+n:f["module/"+n] for n in TF_FILES},
      ".terraform.lock.hcl":f[".terraform.lock.hcl"],"tfplan":b"synthetic-protobuf-not-executable",
      "tfstate":g9.blob(g9.EMPTY),"tfstate-prev":g9.blob(g9.EMPTY),
      "tfconfig/modules.json":g9.blob([{"Key":"","Dir":"."},{"Key":"workload","Source":"./module","Dir":"module"}])}
    if changes:changes(files)
    result=io.BytesIO()
    with zipfile.ZipFile(result,"w",zipfile.ZIP_DEFLATED) as z:
        for k,v in files.items():z.writestr(k,v)
    return result.getvalue()

class Gate17Tests(unittest.TestCase):
    def setUp(self):
        self.prev=g16.Gate16Tests();self.prev.setUp();self.addCleanup(self.prev.doCleanups)
        f=self.prev;self.clock=f.clock;self.ap=f.trust;self.ad=f.ader;self.ed=f.eder;self.base=f.base
        self.m=f.register();self.h=f.consume(self.m);self.clock.tick(2);self.review=f.snap();self.binding=f.bind(self.review)
        self.ah=f.head;self.eh=f.ehead;self.xhead=w.ZERO
        self.xdir=self.base/"exec-journal";self.xdir.mkdir(mode=0o700)
        exe=f"arn:aws:iam::{self.ap.target.scope.account_id}:role/IndependentExecutor"
        expire=stamp(self.clock()+timedelta(minutes=30))
        start=stamp(self.clock()-timedelta(minutes=1))
        self.bundle=role.bundle(self.ap,exe,start,expire)
        self.tr=ExecutionTrust(schema_version="HEPH-GATE17-TRUST-1",approval_trust_sha256=digest(self.ap),
             execution_journal_id="c"*32,executor_role_arn=exe,executor_profile="independent-executor",
             window_starts_at=start,window_expires_at=expire,role_bundle_sha256=role.bundle_pin(self.bundle),toolchain_release_sha256=self.ap.release_sha256,
             deployment_role_name=role.ROLE_NAME)
        self.ticket=self.sign();self.cat=f.s.catalog
    def sign(self,**kw):
        return auth.sign(self.ap,self.tr,self.ad,self.m,self.h,self.binding,self.review,self.ah,self.xhead,
            kw.get("confirm","EXECUTE "+self.binding.plan_sha256+" "+self.m.payload.mandate_id),
            kw.get("key",self.prev.apriv),now=self.clock)
    def context(self,review=None,head=None):
        with l.ledger(self.prev.ledger) as e,l.ledger(self.prev.journal) as j:
            return auth.context(e,j,self.ap,self.ed,self.ad,self.eh,head or self.ah,review or self.review,self.m.payload.mandate_id,now=self.clock)
    def bind(self,t=None,**kw):
        return auth.bind_ticket(t or self.ticket,self.ap,self.tr,self.ad,self.m,self.h,self.binding,
            kw.get("review",self.review),kw.get("ahead",self.ah),kw.get("head",self.xhead),now=self.clock)
    def state(self,head=None):
        with l.ledger(self.xdir) as fd:
            h,n=auth.history(fd,self.ap,self.tr,self.ad,head or self.xhead);return h.records[self.ticket.payload.execution_id][1],n
    def attempt(self,**kw):
        self.bind()
        defaults=dict(prepare=MagicMock(),acknowledge=MagicMock(return_value=True),pre_apply=MagicMock(),
            apply=MagicMock(),postcheck=MagicMock(return_value=("1"*64,"2"*64)),now=self.clock)
        defaults.update(kw)
        with l.ledger(self.xdir) as fd:
            self.xhead,n,r=auth.attempt(fd,self.ap,self.tr,self.ad,self.xhead,self.ticket,self.m,self.review,**defaults)
        return r
    def archive(self,changes=None):
        bound=tc.reconstruct(self.review,self.ap,self.cat);raw=zip_plan(bound,changes)
        ar=replace(self.review.metadata.artifact,plan_sha256=w.sha(raw),
            artifact_key="plans/"+self.binding.plan_id+"/"+w.sha(raw)+".tfplan")
        rv=replace(self.review,metadata=replace(self.review.metadata,artifact=ar))
        return raw,bound,rv
    def test_context_real_gate16_chain(self):
        m,h,b=self.context();self.assertEqual((m,h,b),(self.m,self.h,self.binding))
        self.assertEqual(self.bind().purpose,"APPLY_EXACT_SAVED_PLAN_ONCE")
    def test_different_approval_head(self):
        with self.assertRaises(ValueError):self.context(head=w.ZERO)
    def test_old_review_after_handoff(self):
        with self.assertRaises(ValueError):self.context(review=self.prev.review)
    def test_exact_confirmation(self):
        with self.assertRaises(ValueError):self.sign(confirm="yes")
    def test_wrong_signing_key(self):
        with self.assertRaises(ValueError):self.sign(key=self.prev.epriv)
    def test_signature_tamper(self):
        with self.assertRaises(ValueError):self.bind(replace(self.ticket,signature_hex="0"*128))
    def test_ticket_payload_tamper(self):
        with self.assertRaises(ValueError):self.bind(replace(self.ticket,payload=replace(self.ticket.payload,authority_head="1"*64)))
    def test_wrong_execution_head(self):
        with self.assertRaises(ValueError):self.bind(head="1"*64)
    def test_fresh_snapshot_substitution(self):
        self.clock.tick(1)
        with self.assertRaises(ValueError):self.bind(review=self.prev.snap())
    def test_expiry(self):
        self.clock.tick(301)
        with self.assertRaises(ValueError):self.bind()
    def test_single_attempt_and_anchored_before_apply(self):
        calls=[]
        def ack(head,n):
            self.assertEqual(self.state_under_lock(head),("ATTEMPTED",1));calls.append("anchor");return True
        def apply():
            self.assertEqual(calls,["anchor","pre"]);calls.append("apply")
        r=self.attempt(acknowledge=ack,pre_apply=lambda:calls.append("pre"),apply=apply)
        self.assertEqual(r.status,"APPLIED_VERIFIED");self.assertTrue(r.apply_invoked)
        self.assertEqual(self.state(),("APPLIED_VERIFIED",2))
        with self.assertRaises(ValueError):self.attempt()
        self.assertEqual(calls,["anchor","pre","apply"])
    def state_under_lock(self,head):
        # Don't reacquire lock while executor holds it; the durable bytes already exist.
        raw=(self.xdir/"00000001.json").read_bytes();self.assertEqual(w.sha(raw),head)
        ev=a.strict(ExecutionEvent,raw);return ev.event,ev.sequence
    def test_no_ack_never_calls_preapply(self):
        pre=MagicMock();ap=MagicMock()
        r=self.attempt(acknowledge=lambda *_:False,pre_apply=pre,apply=ap)
        self.assertEqual(r.status,"ABORTED_BEFORE_APPLY");pre.assert_not_called();ap.assert_not_called()
        self.assertEqual(self.state(),("ABORTED_BEFORE_APPLY",2))
    def test_prepare_failure_no_attempt(self):
        with self.assertRaises(ValueError):self.attempt(prepare=MagicMock(side_effect=ValueError()))
        self.assertFalse((self.xdir/"00000001.json").exists())
    def test_preapply_failure_no_apply(self):
        ap=MagicMock();r=self.attempt(pre_apply=MagicMock(side_effect=ValueError()),apply=ap)
        self.assertEqual(r.status,"ABORTED_BEFORE_APPLY");ap.assert_not_called()
    def test_expired_during_ack(self):
        def ack(*_):self.clock.tick(301);return True
        ap=MagicMock();r=self.attempt(acknowledge=ack,apply=ap);self.assertEqual(r.status,"ABORTED_BEFORE_APPLY");ap.assert_not_called()
    def test_failed_apply_uncertain(self):
        pc=MagicMock();r=self.attempt(apply=MagicMock(side_effect=ValueError()),postcheck=pc)
        self.assertEqual(r.status,"APPLY_UNCERTAIN");pc.assert_not_called();self.assertTrue(r.apply_invoked)
    def test_failed_postcheck_uncertain(self):
        r=self.attempt(postcheck=MagicMock(side_effect=ValueError()));self.assertEqual(r.status,"APPLY_UNCERTAIN")
    def test_interruption_leaves_attempted(self):
        with self.assertRaises(KeyboardInterrupt):self.attempt(apply=MagicMock(side_effect=KeyboardInterrupt()))
        raw=(self.xdir/"00000001.json").read_bytes();self.assertEqual(self.state(w.sha(raw)),("ATTEMPTED",1))
        self.assertFalse((self.xdir/"00000002.json").exists())
    def test_rollback_rejected(self):
        self.attempt();old=self.xhead
        (self.xdir/"00000002.json").unlink()
        with self.assertRaises(ValueError):self.state(old)
    def test_cancel_signed_closes_plan(self):
        z=auth.sign_cancel(self.ticket,self.ap,self.tr,self.ad,"WITHDRAWN","CANCEL "+self.ticket.payload.execution_id,self.prev.apriv,now=self.clock)
        with l.ledger(self.xdir) as fd:self.xhead,n=auth.append(fd,self.ap,self.tr,self.ad,self.xhead,self.ticket,"CANCELLED",cancel=z,now=self.clock)
        self.assertEqual(self.state(),("CANCELLED",1))
        with self.assertRaises(ValueError):self.attempt()
    def test_forged_cancellation(self):
        z=auth.sign_cancel(self.ticket,self.ap,self.tr,self.ad,"DRIFT","CANCEL "+self.ticket.payload.execution_id,self.prev.apriv,now=self.clock)
        with l.ledger(self.xdir) as fd,self.assertRaises(ValueError):
            auth.append(fd,self.ap,self.tr,self.ad,self.xhead,self.ticket,"CANCELLED",cancel=replace(z,signature_hex="0"*128),now=self.clock)
    def test_trust_role_separation(self):
        for arn in (self.ap.reviewer_role_arn,f"arn:aws:iam::{self.ap.target.scope.account_id}:role/heph/dev/heph-dev-runtime"):
            with self.assertRaises(ValueError):role.bundle(self.ap,arn,self.tr.window_starts_at,self.tr.window_expires_at)
        with self.assertRaises(ValueError):role.check_trust(replace(self.tr,executor_profile=self.ap.reviewer_profile),self.ap)
    def test_role_policy_quotas_and_no_broad_mutations(self):
        b=self.bundle;self.assertLessEqual(len(w.canon(b["boundary"])),6144)
        statements=b["grants"]["Statement"]
        actions={a for s in statements for a in ([s["Action"]] if isinstance(s["Action"],str) else s["Action"])}
        self.assertEqual({a for a in actions if a.startswith("ec2:")},{"ec2:Describe*","ec2:RunInstances","ec2:CreateTags"})
        self.assertNotIn("iam:PassRole",actions);self.assertNotIn("sts:AssumeRole",actions)
        delete=[s["Resource"] for s in statements if s["Action"]=="s3:DeleteObject"]
        self.assertEqual(len(delete),1);self.assertTrue(delete[0].endswith(".tflock"))
    def test_role_verification_wrong_trust(self):
        iam=MagicMock();iam.get_role.return_value={"Role":{"Arn":role.role_arn(self.ap.target.scope.account_id),"Path":role.ROLE_PATH,
             "MaxSessionDuration":3600,"AssumeRolePolicyDocument":{}}}
        with self.assertRaises(ValueError):live.verify_role(iam,self.ap,self.tr)
    def test_config_reconstruction(self):
        b=tc.reconstruct(self.review,self.ap,self.cat);self.assertEqual(b.manifest,self.review.metadata.manifest)
    def test_archive_exact_layout_and_prior_lineage(self):
        raw,b,rv=self.archive();self.assertEqual(tc.inspect_archive(raw,b,rv),g9.EMPTY["lineage"])
    def test_archive_wrong_binary(self):
        raw,b,rv=self.archive()
        with self.assertRaises(ValueError):tc.inspect_archive(raw+b"junk",b,rv)
    def test_archive_extra_file(self):
        raw,b,rv=self.archive(lambda f:f.update({"tfconfig/m-/evil.tf":b"malicious fixture"}))
        with self.assertRaises(ValueError):tc.inspect_archive(raw,b,rv)
    def test_archive_config_change(self):
        raw,b,rv=self.archive(lambda f:f.update({"tfconfig/m-/main.tf.json":b"{}"}))
        with self.assertRaises(ValueError):tc.inspect_archive(raw,b,rv)
    def test_archive_state_change(self):
        raw,b,rv=self.archive(lambda f:f.update({"tfstate":g9.blob(g9.EMPTY|{"serial":1})}))
        with self.assertRaises(ValueError):tc.inspect_archive(raw,b,rv)
    def test_archive_wrong_module_manifest(self):
        raw,b,rv=self.archive(lambda f:f.update({"tfconfig/modules.json":b"[]"}))
        with self.assertRaises(ValueError):tc.inspect_archive(raw,b,rv)
    def test_work_prepare_and_apply_fixed_steps(self):
        raw,b,rv=self.archive()
        work=self.base/"local-work";work.mkdir(mode=0o700)
        prepared=[]
        def runner(step,workdir,env,root,**kw):
            prepared.append(step)
            if step in ("version","init-local","show"):self.assertNotIn("AWS_ACCESS_KEY_ID",env)
            if step=="version":return g9.blob({"terraform_version":"1.14.8","platform":"linux_amd64"})
            if step=="show":return g9.blob(g9.plan_doc(rv.metadata.selection))
            if step in ("init-backend","apply"):self.assertEqual(env["AWS_ACCESS_KEY_ID"],"fixture")
            return b""
        tw=tc.Work(work,self.base,rv,self.ap,self.tr,raw,runner=runner)
        with patch.object(tc,"verify_install",return_value=self.cat),patch.object(tc,"scan",return_value=(True,True,(),self.ap.policy_bundle_sha256,"1"*64,"2"*64)):
            tw.prepare(limit=60)
        self.assertEqual(prepared,["version","init-local","show"])
        tw.init_backend(g9.CREDS,30);tw.apply()
        self.assertEqual(prepared,["version","init-local","show","init-backend","apply"])
        tw.clear();self.assertEqual(tw.env,{})
    def test_work_rejects_second_scan_denial(self):
        raw,b,rv=self.archive();work=self.base/"local-work";work.mkdir(mode=0o700)
        def runner(step,*args,**kw):
            if step=="version":return g9.blob({"terraform_version":"1.14.8","platform":"linux_amd64"})
            if step=="show":return g9.blob(g9.plan_doc(rv.metadata.selection))
            return b""
        tw=tc.Work(work,self.base,rv,self.ap,self.tr,raw,runner=runner)
        with patch.object(tc,"verify_install",return_value=self.cat),patch.object(tc,"scan",return_value=(False,True,(),self.ap.policy_bundle_sha256,"1"*64,"2"*64)):
            with self.assertRaises(ValueError):tw.prepare(limit=60)
    def test_work_rejects_binary_changed_after_inspection(self):
        raw,b,rv=self.archive();work=self.base/"local-work";work.mkdir(mode=0o700)
        def runner(step,*args,**kw):
            if step=="version":return g9.blob({"terraform_version":"1.14.8","platform":"linux_amd64"})
            if step=="show":return g9.blob(g9.plan_doc(rv.metadata.selection))
            return b""
        runner=MagicMock(side_effect=runner);tw=tc.Work(work,self.base,rv,self.ap,self.tr,raw,runner=runner)
        with patch.object(tc,"verify_install",return_value=self.cat),patch.object(tc,"scan",return_value=(True,True,(),self.ap.policy_bundle_sha256,"1"*64,"2"*64)):
            tw.prepare(limit=60)
        (work/"review.tfplan").write_bytes(b"changed")
        with self.assertRaises(ValueError):tw.apply()
        self.assertNotIn("apply",[x.args[0] for x in runner.call_args_list])
    def test_role_window_cap(self):
        with self.assertRaises(ValueError):role.bundle(self.ap,self.tr.executor_role_arn,self.tr.window_starts_at,
            stamp(self.clock()+timedelta(hours=5)))
    def test_role_verification_exact_bundle(self):
        iam=MagicMock();account=self.ap.target.scope.account_id;boundary=role.boundary_arn(account)
        iam.get_role.return_value={"Role":{"Arn":role.role_arn(account),"Path":role.ROLE_PATH,"MaxSessionDuration":3600,
            "AssumeRolePolicyDocument":self.bundle["trust"],"PermissionsBoundary":{"PermissionsBoundaryArn":boundary,"PermissionsBoundaryType":"Policy"}}}
        iam.list_role_policies.return_value={"IsTruncated":False,"PolicyNames":[role.ROLE_POLICY]}
        iam.list_attached_role_policies.return_value={"IsTruncated":False,"AttachedPolicies":[]}
        iam.list_instance_profiles_for_role.return_value={"IsTruncated":False,"InstanceProfiles":[]}
        iam.get_role_policy.return_value={"PolicyDocument":self.bundle["grants"]}
        iam.get_policy.return_value={"Policy":{"Arn":boundary,"DefaultVersionId":"v1"}}
        iam.get_policy_version.return_value={"PolicyVersion":{"IsDefaultVersion":True,"Document":self.bundle["boundary"]}}
        live.verify_role(iam,self.ap,self.tr)
        iam.list_attached_role_policies.return_value={"IsTruncated":False,"AttachedPolicies":[{"PolicyArn":"unexpected"}]}
        with self.assertRaises(ValueError):live.verify_role(iam,self.ap,self.tr)
    def test_exact_fixed_command(self):
        seq=tc.COMMANDS["apply"][0]
        self.assertEqual(seq,["apply","-input=false","-no-color","-lock-timeout=0s","-parallelism=1","review.tfplan"])
        self.assertNotIn("plan",tc.COMMANDS);self.assertNotIn("destroy",tc.COMMANDS)
    def test_encryption_real_cms_roundtrip(self):
        path=self.base/"recipient.pem";key=self.base/"key.pem"
        subprocess.run(["/usr/bin/openssl","req","-x509","-newkey","rsa:2048","-nodes","-subj","/CN=gate17-fixture",
            "-days","1","-keyout",str(key),"-out",str(path)],capture_output=True,check=True)
        os.chmod(key,0o600)
        raw=b"fixture binary bytes";cert=path.read_bytes()
        cipher=export.encrypt(raw,cert,w.sha(cert));cp=self.base/"encrypted.b64";g16.put(cp,cipher)
        self.assertEqual(tc.decrypt(cp,path,key),raw)
        import base64
        tampered=bytearray(base64.b64decode(cipher));tampered[-10]^=1;g16.put(cp,base64.encodebytes(bytes(tampered)))
        with self.assertRaises(ValueError):tc.decrypt(cp,path,key)
        with self.assertRaises(ValueError):export.encrypt(raw,cert,"0"*64)
    def test_export_rechecks_actual_binary(self):
        f=self.prev
        with c.directory(f.logs,g16.UID) as logs,c.directory(f.plan,g16.UID) as store:
            raw=export.plan_bytes(logs,store,g16.START,g16.REVIEW,f.settings,g16.MACHINE,g16.UID,self.binding.plan_sha256,root_uid=g16.UID)
        self.assertEqual(w.sha(raw),self.binding.plan_sha256)
        g16.put(next(f.plan.rglob("*.tfplan")),b"changed")
        with c.directory(f.logs,g16.UID) as logs,c.directory(f.plan,g16.UID) as store,self.assertRaises(ValueError):
            export.plan_bytes(logs,store,g16.START,g16.REVIEW,f.settings,g16.MACHINE,g16.UID,self.binding.plan_sha256,root_uid=g16.UID)

class PostconditionTests(unittest.TestCase):
    def setUp(self):
        self.f=g16.Gate16Tests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.rev=self.f.review;self.binding=self.f.binding;self.settings=self.f.s.settings;self.ec2=MagicMock();self.s3=MagicMock()
        p=self.rev.metadata.selection.parameters;q=p.requested;t=live.expected_tags(self.rev)
        iid="i-"+"1"*17;vid="vol-"+"2"*17
        attr={"id":iid,"ami":p.ami_id,"instance_type":q.instance_type,"subnet_id":p.subnet_id,"vpc_security_group_ids":[p.security_group_id],
            "associate_public_ip_address":False,"monitoring":True,"source_dest_check":True,"tags":t}
        self.d=g9.EMPTY|{"serial":1,"resources":[{"module":"module.workload","mode":"managed","type":"aws_instance","name":"this",
            "provider":'provider["registry.terraform.io/hashicorp/aws"]',"instances":[{"attributes":attr}]}]}
        tlist=[{"Key":k,"Value":v} for k,v in t.items()]
        self.inst={"InstanceId":iid,"ImageId":p.ami_id,"InstanceType":q.instance_type,"VpcId":p.vpc_id,"SubnetId":p.subnet_id,
            "SourceDestCheck":True,"State":{"Name":"running"},"Monitoring":{"State":"enabled"},"SecurityGroups":[{"GroupId":p.security_group_id}],
            "Tags":tlist,"MetadataOptions":{"State":"applied","HttpTokens":"required","HttpEndpoint":"enabled","HttpPutResponseHopLimit":1,
            "HttpProtocolIpv6":"disabled","InstanceMetadataTags":"disabled"},"NetworkInterfaces":[{"SubnetId":p.subnet_id,"VpcId":p.vpc_id,
            "Groups":[{"GroupId":p.security_group_id}],"PrivateIpAddresses":[]}],"RootDeviceName":"/dev/sda1",
            "BlockDeviceMappings":[{"DeviceName":"/dev/sda1","Ebs":{"VolumeId":vid,"DeleteOnTermination":True}}]}
        self.vol={"VolumeId":vid,"Encrypted":True,"VolumeType":"gp3","Size":q.ebs_size_gb,"State":"in-use","Tags":tlist,
            "Attachments":[{"InstanceId":iid,"State":"attached"}]}
        self.sg={"GroupId":p.security_group_id,"VpcId":p.vpc_id,"OwnerId":self.settings.account,"IpPermissions":[],"IpPermissionsEgress":[]}
        self.ec2.describe_instances.return_value={"Reservations":[{"OwnerId":self.settings.account,"Instances":[self.inst]}]}
        self.ec2.describe_volumes.return_value={"Volumes":[self.vol]}
        self.ec2.describe_security_groups.return_value={"SecurityGroups":[self.sg]}
        self.s3.get_bucket_versioning.return_value={"Status":"Enabled"}
        self.s3.list_objects_v2.return_value={"KeyCount":0,"IsTruncated":False}
        def get(**kw):
            raw=g9.blob(self.d);return {"Body":io.BytesIO(raw),"ContentLength":len(raw),"VersionId":"version-2","ETag":"etag-2","ServerSideEncryption":"AES256"}
        self.s3.get_object.side_effect=get
    def go(self):return live.postcheck(self.s3,self.ec2,self.settings,self.rev,self.binding,g9.EMPTY["lineage"])
    def test_postcheck_pass(self):
        state,instance=self.go();self.assertEqual(len(state),64);self.assertEqual(instance,w.sha(self.inst["InstanceId"].encode()))
    def test_postcheck_public_ip(self):
        self.inst["PublicIpAddress"]="192.0.2.1"
        with self.assertRaises(ValueError):self.go()
    def test_postcheck_unencrypted(self):
        self.vol["Encrypted"]=False
        with self.assertRaises(ValueError):self.go()
    def test_postcheck_extra_resource(self):
        self.d["resources"].append(copy.deepcopy(self.d["resources"][0]))
        with self.assertRaises(ValueError):self.go()
    def test_postcheck_wrong_lineage(self):
        self.d["lineage"]="00000000-0000-0000-0000-000000000000"
        with self.assertRaises(ValueError):self.go()
    def test_postcheck_security_group_drift(self):
        self.sg["IpPermissionsEgress"]=[{}]
        with self.assertRaises(ValueError):self.go()
    def test_postcheck_lock(self):
        self.s3.list_objects_v2.return_value={"KeyCount":1,"IsTruncated":False}
        with self.assertRaises(ValueError):self.go()
