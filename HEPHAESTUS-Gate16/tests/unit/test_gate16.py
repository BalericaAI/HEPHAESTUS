"""Gate16 actual crypto, durable filesystem, real fixture graph; no live AWS."""
import copy
import subprocess
import sys
import boto3
from botocore.stub import Stubber
from botocore.response import StreamingBody
import io
import os
from pathlib import Path
import tempfile
import unittest
from datetime import datetime,timezone,timedelta
from dataclasses import asdict
from types import SimpleNamespace
from unittest.mock import patch,MagicMock
from botocore.exceptions import ClientError
from core.contract_io import digest,canonical_bytes
from core.planner_session import StateFingerprint,STATE_KEY,LOCK_KEY
from schemas.common import stamp
from schemas.approval import *
from scripts.operations import gate16_authority as a,gate16_live as live,gate15_ledger as l
from security.gate15 import capture as c,export as e,wire as w
from security.gate16 import review_export as re
from test_gate15 import START,REVIEW,MACHINE,UID,logs,put,j
import test_gate10 as t10
from test_gate06 import baseline,Fake,A,R,V,G
from test_gate09 import EMPTY,blob

STATE=blob(EMPTY)
FP=StateFingerprint("version-1","etag-1",w.sha(STATE))
class Clock:
    def __init__(self):self.t=datetime.now(timezone.utc).replace(microsecond=0)-timedelta(seconds=8)
    def __call__(self):return self.t
    def tick(self,x=1):self.t+=timedelta(seconds=x)
    def stamp(self):return stamp(self.t)

def keypair(base,name):
    private=base/(name+".pem");put(private,l.command(["genpkey","-algorithm","ED25519"]))
    public=base/(name+".pub.pem");put(public,l.command(["pkey","-in",str(private),"-pubout"]))
    return private,public,l.key_der(public)

def change(model,**kw):
    return type(model).model_validate({**dict(model),**kw},strict=True)

class Gate16Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name);self.clock=Clock()
        self.plan=self.base/"plan";self.plan.mkdir(mode=0o700);self.workflow=self.base/"workflow";self.workflow.mkdir(mode=0o700)
        self.logs=self.base/"logs";self.logs.mkdir(mode=0o700)
        self.ledger=self.base/"evidence";self.ledger.mkdir(mode=0o700)
        self.journal=self.base/"journal";self.journal.mkdir(mode=0o700)
        self.s=t10.Fixture(self.plan);self.s.clock=self.clock();self.s.fp=FP
        self.settings=w.canon({"account":self.s.settings.account,"region":self.s.settings.region,
                               "model":"fixture","release_sha256":self.s.settings.release_sha256})
        with patch.object(t10,"FP",FP):
            report,rc=t10.ex.run(self.s.settings,"workflow-start",raw=t10.REQUEST,root=self.workflow,services=self.s)
        self.assertEqual(rc,0);self.report=report;logs(self.logs/START,report)
        self.capture(START,["workflow-start"]);self.clock.tick()
        seen=[];report,rc=t10.ex.run(self.s.settings,"workflow-resume",thread=report["thread_id"],root=self.workflow,
                                     services=self.s,on_review=lambda:seen.append(True))
        self.assertEqual(rc,0);report["review_executed"]=bool(seen);logs(self.logs/REVIEW,report)
        self.capture(REVIEW,["workflow-resume","--thread",report["thread_id"]])
        with c.directory(self.logs,UID) as fd:ev=e.export(fd,START,REVIEW,UID)
        self.ev=ev;self.epriv,self.epub,self.eder=keypair(self.base,"evidence")
        self.apriv,self.apub,self.ader=keypair(self.base,"approval")
        self.trust=ApprovalTrust(schema_version="HEPH-GATE16-TRUST-1",target=self.s.target,catalog_pin=self.s.catalog.pin,
            release_sha256=self.s.settings.release_sha256,host_sha256=w.sha(MACHINE.strip()),
            policy_bundle_sha256=report["policy_bundle_sha256"],evidence_chain_id="e"*32,evidence_key_sha256=w.sha(self.eder),
            approval_key_sha256=w.sha(self.ader),journal_id="a"*32,approver_id="human-reviewer",
            reviewer_role_arn=f"arn:aws:iam::{A}:role/ApprovedReviewer",reviewer_profile="approved-reviewer")
        self.clock.tick()
        with l.ledger(self.ledger) as fd,patch.object(w,"now",self.clock.stamp):
            self.seq,self.ehead=l.append(fd,self.eder,self.trust.evidence_key_sha256,self.trust.evidence_chain_id,
                 w.ZERO,ev,self.epriv,self.trust.release_sha256,self.trust.host_sha256)
        self.review=self.snap();self.binding=self.bind(self.review);self.head=w.ZERO
    def capture(self,run,argv):
        with c.directory(self.logs/run,UID) as fd,c.directory(self.plan,UID) as store,patch.object(w,"now",self.clock.stamp):
            rec=c.observe(fd,store,run,argv,UID,self.settings,MACHINE,root_uid=UID);c.write_marker(fd,rec)
    def snap(self):
        with c.directory(self.logs,UID) as fd,c.directory(self.plan,UID) as store,patch.object(w,"now",self.clock.stamp):
            obj=re.snapshot(fd,store,START,REVIEW,self.settings,MACHINE,UID,root_uid=UID)
        return a.strict(ReviewSnapshot,w.canon(obj)+b"\n",aliases=True)
    def bind(self,r,trust=None,head=None):
        trust=trust or self.trust;head=head if head is not None else self.ehead
        with l.ledger(self.ledger) as fd:p,seq=a.verified_evidence(fd,self.eder,trust,head)
        return a.bind(r,p,seq,head,trust,now=self.clock)
    def sign(self,decision="APPROVE",**kw):
        return a.sign(self.trust,self.ader,self.review,self.binding,decision,
            kw.pop("confirm",decision+" "+self.binding.plan_sha256),kw.pop("private",self.apriv),now=self.clock,**kw)
    def register(self,m=None):
        m=m or self.sign()
        with l.ledger(self.journal) as fd:self.head,n=a.register(fd,self.trust,self.ader,self.head,m,self.review,self.binding,now=self.clock)
        return m
    def state(self,mid,head=None):
        with l.ledger(self.journal) as fd:hist,n,h=a.history(fd,self.trust,self.ader,head or self.head)
        return hist.records[mid][1],n
    def fresh(self):
        self.clock.tick(2);review=self.snap();return review,self.bind(review)
    def fake_live(self,r,b,t):
        self.clock.tick(1);start=self.clock.stamp();self.clock.tick(1)
        return LiveCheck(started_at=start,checked_at=self.clock.stamp(),state_identity_sha256=b.state_identity_sha256,
              inventory_sha256="c"*64,principal_sha256="d"*64,scope=b.scope,outcome="READ_ONLY_VERIFIED")
    def consume(self,m,r=None,b=None,check=None):
        if r is None:r,b=self.fresh()
        with l.ledger(self.journal) as fd:
            self.head,n,h=a.consume(fd,self.trust,self.ader,self.head,m.payload.mandate_id,r,b,check or self.fake_live,now=self.clock)
        return h
    def make_revoke(self,m,**kw):
        return a.sign_revoke(m,self.trust,self.ader,kw.get("reason","WITHDRAWN"),kw.get("confirm","REVOKE "+m.payload.mandate_id),
                             kw.get("private",self.apriv),now=self.clock)
    def revoke(self,rev):
        with l.ledger(self.journal) as fd:self.head,n=a.revoke(fd,self.trust,self.ader,self.head,rev,now=self.clock)
    def altered(self,fn):
        obj=a.review_obj(self.review);fn(obj)
        return a.strict(ReviewSnapshot,w.canon(obj)+b"\n",aliases=True)
    def test_end_to_end_real_signature_and_single_use(self):
        m=self.register();self.assertEqual(self.state(m.payload.mandate_id),("ACTIVE",1))
        h=self.consume(m);self.assertTrue(h.approval_granted);self.assertFalse(h.deployment_authorized);self.assertFalse(h.apply_permitted)
        self.assertEqual(self.state(m.payload.mandate_id),("CONSUMED",2))
        called=MagicMock(side_effect=AssertionError("no second effect"))
        with self.assertRaises(ValueError):self.consume(m,check=called)
        called.assert_not_called()
    def test_exact_scope_and_content(self):
        b=self.binding;self.assertEqual(b.plan_sha256,self.report["plan_sha256"])
        self.assertEqual(b.scope,self.s.target.scope);self.assertEqual(b.state_identity_sha256,w.sha(w.canon(asdict(FP))))
        self.assertEqual(self.review.metadata.receipt.policy.decision,"PASS")
        r,b2=self.fresh();self.assertEqual(b,b2);self.assertNotEqual(a.review_hash(r),a.review_hash(self.review))
    def test_root_rechecks_binary(self):
        put(next(self.plan.rglob("*.tfplan")),b"modified")
        with self.assertRaises(ValueError):self.snap()
    def test_root_rechecks_receipt(self):
        put(next(self.plan.rglob("receipt.json")),b"{}\n")
        with self.assertRaises(ValueError):self.snap()
    def test_root_rechecks_logs(self):
        put(self.logs/START/"audit.jsonl",b"modified")
        with self.assertRaises(ValueError):self.snap()
    def test_root_rejects_host_change(self):
        with c.directory(self.logs,UID) as fd,c.directory(self.plan,UID) as store,self.assertRaises(ValueError):
            re.snapshot(fd,store,START,REVIEW,self.settings,b"2"*32,UID,root_uid=UID)
    def test_root_rejects_settings_change(self):
        self.settings=w.canon(w.load(self.settings)|{"model":"changed"})
        with self.assertRaises(ValueError):self.snap()
    def test_typed_scope_tamper(self):
        r=self.altered(lambda o:o["metadata"]["module-selection.json"]["parameters"]["requested"].update(ebs_size_gb=50))
        with self.assertRaises(ValueError):self.bind(r)
    def test_tampered_receipt(self):
        r=self.altered(lambda o:o["metadata"]["receipt.json"].update(empty_state_identity_sha256="0"*64))
        with self.assertRaises(ValueError):self.bind(r)
    def test_unexpected_field(self):
        with self.assertRaises(ValueError):self.altered(lambda o:o.update(extra="not permitted"))
    def test_approval_flag_forbidden(self):
        with self.assertRaises(ValueError):self.altered(lambda o:o.update(approval_granted=True))
    def test_noncanonical_snapshot(self):
        with self.assertRaises(ValueError):a.strict(ReviewSnapshot,w.canon(a.review_obj(self.review)),aliases=True)
    def test_evidence_head_required(self):
        with self.assertRaises(ValueError):self.bind(self.review,head=w.ZERO)
    def test_missing_evidence_record(self):
        (self.ledger/"00000001.json").unlink()
        with self.assertRaises(ValueError):self.bind(self.review)
    def test_trust_role_separation(self):
        for role in (f"arn:aws:iam::{A}:role/heph/dev/heph-dev-runtime",f"arn:aws:iam::999999999999:role/Re"):
            with self.subTest(role=role),self.assertRaises(ValueError):change(self.trust,reviewer_role_arn=role)
    def test_distinct_keys(self):
        with self.assertRaises(ValueError):change(self.trust,approval_key_sha256=self.trust.evidence_key_sha256)
        with self.assertRaises(ValueError):a.pinned(self.trust,self.eder,self.eder)
    def test_wrong_release(self):
        with self.assertRaises(ValueError):self.bind(self.review,change(self.trust,release_sha256="1"*64))
    def test_wrong_host(self):
        with self.assertRaises(ValueError):self.bind(self.review,change(self.trust,host_sha256="2"*64))
    def test_wrong_policy_pin(self):
        with self.assertRaises(ValueError):self.bind(self.review,change(self.trust,policy_bundle_sha256="3"*64))
    def test_wrong_catalog_pin(self):
        t=change(self.trust,catalog_pin=change(self.trust.catalog_pin,revision="1"*40))
        with self.assertRaises(ValueError):self.bind(self.review,t)
    def test_unapproved_target(self):
        t=change(self.trust,target=change(self.trust.target,subnet_ids=("subnet-"+"a"*17,)))
        with self.assertRaises(ValueError):self.bind(self.review,t)
    def test_stale_snapshot(self):
        self.clock.tick(MAX_SNAPSHOT_AGE+1)
        with self.assertRaises(ValueError):self.bind(self.review)
    def test_future_snapshot(self):
        r=self.altered(lambda o:o.update(captured_at=stamp(self.clock()+timedelta(seconds=1))))
        with self.assertRaises(ValueError):self.bind(r)
    def test_plan_age_cap(self):
        self.clock.tick(MAX_PLAN_AGE+1)
        with self.assertRaises(ValueError):self.bind(self.snap())
    def test_confirmation_exact(self):
        with self.assertRaises(ValueError):self.sign(confirm="approve")
    def test_ttl_cap(self):
        with self.assertRaises(ValueError):self.sign(ttl=301)
    def test_wrong_private_key(self):
        with self.assertRaises(ValueError):self.sign(private=self.epriv)
    def test_signature_tamper(self):
        m=change(self.sign(),signature_hex="0"*128)
        with self.assertRaises(ValueError):self.register(m)
    def test_payload_tamper(self):
        m=self.sign();m=change(m,payload=change(m.payload,approver_id="impostor"))
        with self.assertRaises(ValueError):self.register(m)
    def test_register_exact_snapshot(self):
        m=self.sign();self.review,self.binding=self.fresh()
        with self.assertRaises(ValueError):self.register(m)
    def test_register_replay_same_envelope(self):
        m=self.register()
        with self.assertRaises(ValueError):self.register(m)
    def test_register_new_nonce_same_plan(self):
        self.register()
        with self.assertRaises(ValueError):self.register(self.sign())
        # Journal replays the signed envelope independently: new identifiers
        # cannot permit another decision on the same binary digest.
        b=change(self.binding,thread_id="wf-"+"0"*32,plan_id="plan-"+"1"*32,
                 request_id="req-"+"2"*32,trace_id="trace-"+"3"*32)
        m=a.sign(self.trust,self.ader,self.review,b,"APPROVE","APPROVE "+b.plan_sha256,self.apriv,now=self.clock)
        with l.ledger(self.journal) as fd,self.assertRaises(ValueError):
            a.append_event(fd,self.trust,self.ader,self.head,"REGISTERED",when=self.clock.stamp(),mandate=m,now=self.clock)
    def test_denial_blocks_consumption(self):
        m=self.register(self.sign("DENY"));self.assertEqual(self.state(m.payload.mandate_id),("DENIED",1))
        called=MagicMock()
        with self.assertRaises(ValueError):self.consume(m,check=called)
        called.assert_not_called()
    def test_signed_revocation(self):
        m=self.register();self.clock.tick();self.revoke(self.make_revoke(m))
        self.assertEqual(self.state(m.payload.mandate_id),("REVOKED",2))
        called=MagicMock()
        with self.assertRaises(ValueError):self.consume(m,check=called)
        called.assert_not_called()
    def test_forged_revocation(self):
        m=self.register();rev=change(self.make_revoke(m),signature_hex="0"*128)
        with self.assertRaises(ValueError):self.revoke(rev)
        self.assertEqual(self.state(m.payload.mandate_id),("ACTIVE",1))
    def test_revoke_after_consumption_blocked(self):
        m=self.register();self.consume(m)
        with self.assertRaises(ValueError):self.revoke(self.make_revoke(m))
    def test_expired_mandate_rejected(self):
        m=self.register(self.sign(ttl=1));called=MagicMock()
        with self.assertRaises(ValueError):self.consume(m,check=called)
        called.assert_not_called()
    def test_expiry_during_live_check(self):
        m=self.register(self.sign(ttl=3))
        with self.assertRaises(ValueError):self.consume(m)
        self.assertEqual(self.state(m.payload.mandate_id),("ACTIVE",1))
    def test_must_refresh_review(self):
        m=self.register();called=MagicMock()
        with self.assertRaises(ValueError):self.consume(m,self.review,self.binding,called)
        called.assert_not_called()
    def test_wrong_state_in_live_result(self):
        m=self.register()
        def bad(r,b,t):return change(self.fake_live(r,b,t),state_identity_sha256="f"*64)
        with self.assertRaises(ValueError):self.consume(m,check=bad)
        self.assertEqual(self.state(m.payload.mandate_id),("ACTIVE",1))
    def test_journal_rollback(self):
        m=self.register();self.consume(m);(self.journal/"00000002.json").unlink()
        with l.ledger(self.journal) as fd,self.assertRaises(ValueError):a.history(fd,self.trust,self.ader,self.head)
    def test_journal_tamper(self):
        self.register();p=self.journal/"00000001.json";obj=w.load(p.read_bytes());obj["mandate"]["signature_hex"]="0"*128;j(p,obj)
        with l.ledger(self.journal) as fd,self.assertRaises(ValueError):a.history(fd,self.trust,self.ader,w.sha(p.read_bytes()))
    def test_wrong_anchor_prevents_append(self):
        m=self.register();self.head=w.ZERO
        with self.assertRaises(ValueError):self.consume(m)
    def test_pending_prevents_journal_acceptance(self):
        put(self.journal/".pending",b"uncertain")
        with self.assertRaises(ValueError):self.register()
    def test_concurrent_journal_lock(self):
        with l.ledger(self.journal),self.assertRaises(BlockingIOError):self.register()
    def test_journal_unexpected_symlink(self):
        m=self.register();p=self.journal/"00000001.json";q=self.base/"old.json";p.rename(q);p.symlink_to(q)
        with l.ledger(self.journal) as fd,self.assertRaises(OSError):a.history(fd,self.trust,self.ader,self.head)

    def clients(self,*,with_instance=False):
        sts=MagicMock();sts.meta=SimpleNamespace(region_name=R,endpoint_url=f"https://sts.{R}.amazonaws.com")
        sts.get_caller_identity.return_value={"Account":A,"Arn":f"arn:aws:sts::{A}:assumed-role/ApprovedReviewer/test"}
        data=baseline(with_instance);data["describe_security_groups"].append({"SecurityGroups":[{"GroupId":G,"VpcId":V,"OwnerId":A,"IpPermissions":[],"IpPermissionsEgress":[]}]})
        ec2=Fake(data);ec2.meta.endpoint_url=f"https://ec2.{R}.amazonaws.com"
        s3=MagicMock();s3.meta=SimpleNamespace(region_name=R,endpoint_url=f"https://s3.{R}.amazonaws.com")
        s3.get_bucket_versioning.return_value={"Status":"Enabled"};s3.list_objects_v2.return_value={"KeyCount":0,"IsTruncated":False}
        s3.get_object.side_effect=lambda **kw: {"Body":io.BytesIO(STATE),"ContentLength":len(STATE),
            "VersionId":FP.version_id,"ETag":FP.etag,"ServerSideEncryption":"AES256"}
        return sts,ec2,s3
    def check(self,sts,ec2,s3):
        return live.current_check(self.review,self.binding,self.trust,sts=sts,ec2=ec2,s3=s3,clock=self.clock)
    def test_live_read_only_implementation(self):
        sts,ec2,s3=self.clients();r=self.check(sts,ec2,s3)
        self.assertEqual(r.outcome,"READ_ONLY_VERIFIED");self.assertEqual(r.state_identity_sha256,self.binding.state_identity_sha256)
        self.assertEqual(s3.get_object.call_count,2);self.assertEqual(s3.list_objects_v2.call_count,3)
        self.assertEqual({x[0] for x in s3.method_calls},{"get_bucket_versioning","list_objects_v2","get_object"})
        self.assertEqual(sts.get_caller_identity.call_count,1)
        self.assertTrue(all(op.startswith("describe_") for op,_ in ec2.calls))
    def test_live_wrong_identity(self):
        sts,ec2,s3=self.clients();sts.get_caller_identity.return_value={"Account":A,"Arn":f"arn:aws:sts::{A}:assumed-role/heph-dev-runtime/test"}
        with self.assertRaises(ValueError):self.check(sts,ec2,s3)
        s3.get_object.assert_not_called()
    def test_live_wrong_endpoint(self):
        sts,ec2,s3=self.clients();s3.meta.endpoint_url="https://example.invalid"
        with self.assertRaises(ValueError):self.check(sts,ec2,s3)
    def test_live_lock(self):
        sts,ec2,s3=self.clients();s3.list_objects_v2.return_value={"KeyCount":1,"Contents":[{"Key":LOCK_KEY}]}
        with self.assertRaises(ValueError):self.check(sts,ec2,s3)
    def test_live_wrong_version(self):
        sts,ec2,s3=self.clients();s3.get_object.side_effect=lambda **kw: {"Body":io.BytesIO(STATE),"ContentLength":len(STATE),
                "VersionId":"drift","ETag":FP.etag,"ServerSideEncryption":"AES256"}
        with self.assertRaises(ValueError):self.check(sts,ec2,s3)
    def test_live_state_changed_between_reads(self):
        sts,ec2,s3=self.clients();n=[0]
        def read(**kw):
            n[0]+=1
            return {"Body":io.BytesIO(STATE),"ContentLength":len(STATE),"VersionId":FP.version_id if n[0]==1 else "changed",
                    "ETag":FP.etag,"ServerSideEncryption":"AES256"}
        s3.get_object.side_effect=read
        with self.assertRaises(ValueError):self.check(sts,ec2,s3)
    def test_live_versioning_suspended(self):
        sts,ec2,s3=self.clients();s3.get_bucket_versioning.return_value={"Status":"Suspended"}
        with self.assertRaises(ValueError):self.check(sts,ec2,s3)
    def test_live_workload_not_empty(self):
        sts,ec2,s3=self.clients(with_instance=True)
        with self.assertRaises(ValueError):self.check(sts,ec2,s3)
    def test_live_changed_egress(self):
        sts,ec2,s3=self.clients();ec2.data["describe_security_groups"][1]["SecurityGroups"][0]["IpPermissionsEgress"]=[{"IpProtocol":"-1"}]
        with self.assertRaises(ValueError):self.check(sts,ec2,s3)
    def test_live_inventory_denial(self):
        sts,ec2,s3=self.clients();ec2.data["describe_images"]=[ClientError({"Error":{"Code":"AccessDenied"}},"DescribeImages")]
        with self.assertRaises(ValueError):self.check(sts,ec2,s3)
    def test_actual_cli_sign_register_and_revoke(self):
        trustfile=self.base/"trust.json";put(trustfile,a.dump(self.trust))
        reviewfile=self.base/"review.json";put(reviewfile,w.canon(a.review_obj(self.review))+b"\n")
        mandatefile=self.base/"mandate.json";revfile=self.base/"revoke.json"
        root=Path(__file__).resolve().parents[2]
        def run(action,*argv):
            cmd=[sys.executable,str(root/"scripts/operations/gate16_mandate.py"),action,
                "--trust",str(trustfile),"--trust-sha256",digest(self.trust),
                "--evidence-public-key",str(self.epub),"--approval-public-key",str(self.apub),*map(str,argv)]
            r=subprocess.run(cmd,capture_output=True,timeout=20)
            self.assertEqual(r.returncode,0,r.stderr);return w.load(r.stdout)
        evidence=["--evidence-ledger",self.ledger,"--evidence-head",self.ehead,"--review",reviewfile]
        journal=lambda head:["--journal",self.journal,"--journal-head",head]
        p=run("preview",*evidence);self.assertEqual(p["binding"]["plan_sha256"],self.binding.plan_sha256)
        signed=run("sign",*evidence,"--private-key",self.apriv,"--decision","APPROVE","--confirm","APPROVE "+self.binding.plan_sha256,"--output",mandatefile)
        reg=run("register",*evidence,*journal(w.ZERO),"--mandate",mandatefile)
        status=run("status",*journal(reg["head_sha256"]));self.assertEqual(status["mandates"][0]["state"],"ACTIVE")
        run("sign-revoke","--mandate",mandatefile,"--reason","WITHDRAWN","--private-key",self.apriv,
            "--confirm","REVOKE "+signed["mandate_id"],"--output",revfile)
        revoked=run("revoke",*journal(reg["head_sha256"]),"--revocation",revfile)
        self.assertEqual(run("status",*journal(revoked["head_sha256"]))["mandates"][0]["state"],"REVOKED")
    def test_consume_with_actual_read_only_check_implementation(self):
        m=self.register()
        def live_port(r,b,t):
            sts,ec2,s3=self.clients()
            return live.current_check(r,b,t,sts=sts,ec2=ec2,s3=s3,clock=self.clock)
        h=self.consume(m,check=live_port)
        self.assertEqual(h.live.outcome,"READ_ONLY_VERIFIED");self.assertFalse(h.deployment_authorized)
    def test_actual_botocore_read_shapes(self):
        from tools.aws import discovery as d
        clients={service:boto3.client(service,region_name=R,endpoint_url=f"https://{service}.{R}.amazonaws.com",
                  aws_access_key_id="FIXTURE",aws_secret_access_key="FIXTURE",aws_session_token="FIXTURE")
                 for service in ("sts","ec2","s3")}
        sts,ec2,s3=map(clients.get,("sts","ec2","s3"))
        from contextlib import ExitStack
        with ExitStack() as stack:
            ss,es,bs=[stack.enter_context(Stubber(c)) for c in (sts,ec2,s3)]
            ss.add_response("get_caller_identity",{"Account":A,"Arn":f"arn:aws:sts::{A}:assumed-role/ApprovedReviewer/test","UserId":"AROAEXAMPLE:test"},{})
            owner={"Bucket":f"heph-dev-tfstate-{A}-{R}","ExpectedBucketOwner":A}
            bs.add_response("get_bucket_versioning",{"Status":"Enabled"},owner)
            lockargs=owner|{"Prefix":LOCK_KEY,"MaxKeys":1};stateargs=owner|{"Key":STATE_KEY}
            def lock():bs.add_response("list_objects_v2",{"KeyCount":0,"IsTruncated":False},lockargs)
            def state():bs.add_response("get_object",{"Body":StreamingBody(io.BytesIO(STATE),len(STATE)),
                "ContentLength":len(STATE),"VersionId":FP.version_id,"ETag":FP.etag,"ServerSideEncryption":"AES256"},stateargs)
            lock();state()
            data=baseline()
            for op in d.OPS:
                if op=="describe_volumes":continue
                filters=[d.filt("vpc-id",[V])];kw={"MaxResults":100}
                if op=="describe_instances":filters.append(d.filt("instance-state-name",["pending","running","stopping","stopped","shutting-down"]))
                if op=="describe_images":filters=[d.filt("image-id",self.trust.target.ami_ids)];kw["Owners"]=[self.trust.target.ami_owner_id]
                es.add_response(op,data[op][0],{"Filters":filters,**kw})
            es.add_response("describe_security_groups",{"SecurityGroups":[{"GroupId":G,"VpcId":V,"OwnerId":A,"IpPermissions":[],"IpPermissionsEgress":[]}]},{"GroupIds":[G]})
            lock();state();lock()
            self.assertEqual(self.check(sts,ec2,s3).outcome,"READ_ONLY_VERIFIED")
            for s in (ss,es,bs):s.assert_no_pending_responses()
    def test_live_overrides_rejected_without_session(self):
        with patch.dict(os.environ,{"AWS_ACCESS_KEY_ID":"synthetic"}),patch.object(live.boto3,"Session") as session,self.assertRaises(ValueError):
            live.live_check(self.review,self.binding,self.trust)
        session.assert_not_called()
if __name__=="__main__":unittest.main()
