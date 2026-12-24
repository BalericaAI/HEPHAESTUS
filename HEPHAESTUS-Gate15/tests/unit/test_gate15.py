"""Real LangGraph/checkpoint & canonical plan publication, mocked cloud/TF;
actual OpenSSL Ed25519, filesystem and chain checks. Never AWS."""
import copy
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from test_gate10 import Fixture,ex,REQUEST
from security.gate13.enforcement import REQUIRED_AGENT,REQUIRED_PROXY
from security.gate15 import capture as c, export as e, wire as w
from scripts.operations import gate15_ledger as l

UID=os.getuid()
MACHINE=b"1"*32+b"\n"
START="run-"+"a"*32
REVIEW="run-"+"c"*32

def put(path,raw):path.write_bytes(raw);path.chmod(0o600)
def j(path,obj):put(path,w.canon(obj)+b"\n")
def logs(path,report):
    path.mkdir(mode=0o700)
    j(path/"capabilities.json",{"fixture":True})
    j(path/"probe.json",{"fixture":True})
    j(path/"decision.json",{"status":"GATE11_PROBE_PASS","approval_granted":False,"deployment_authorized":False,
                            "denials_observed":["file","socket","terraform_args"]})
    j(path/"gate13.json",{"status":"GATE13_PROBE_PASS","approval_granted":False,"deployment_authorized":False,
                          "tls_interception":False,"agent_counter_deltas":REQUIRED_AGENT,"proxy_counter_deltas":REQUIRED_PROXY})
    put(path/"audit.jsonl",b'{"fixture":true}\n')
    put(path/"server.log",b"synthetic log\n")
    put(path/"workflow.stderr",b"fixture sensitive never exported\n")
    j(path/"workflow.stdout",report)

class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name);self.plan=self.base/"plan";self.plan.mkdir(mode=0o700)
        self.workflow=self.base/"workflow";self.workflow.mkdir(mode=0o700)
        self.log=self.base/"logs";self.log.mkdir(mode=0o700)
        self.s=Fixture(self.plan)
        self.settings=w.canon({"account":self.s.settings.account,"region":self.s.settings.region,
                              "model":"fixture","release_sha256":self.s.settings.release_sha256})
        report,rc=ex.run(self.s.settings,"workflow-start",raw=REQUEST,root=self.workflow,services=self.s)
        self.assertEqual(rc,0);self.start=report
        logs(self.log/START,report)
    def observe(self,run,argv):
        with c.directory(self.log/run,UID) as fd,c.directory(self.plan,UID) as store:
            return c.observe(fd,store,run,argv,UID,self.settings,MACHINE,root_uid=UID)
    def record(self,run,argv):
        r=self.observe(run,argv)
        with c.directory(self.log/run,UID) as fd:c.write_marker(fd,r)
        return r
    def resume(self):
        seen=[]
        r,rc=ex.run(self.s.settings,"workflow-resume",thread=self.start["thread_id"],root=self.workflow,services=self.s,on_review=lambda:seen.append(True))
        self.assertEqual(rc,0);r["review_executed"]=bool(seen);logs(self.log/REVIEW,r);return r
    def pair(self):
        self.record(START,["workflow-start"]);self.resume()
        self.record(REVIEW,["workflow-resume","--thread",self.start["thread_id"]])
        with c.directory(self.log,UID) as fd:return e.export(fd,START,REVIEW,UID)
    def test_real_workflow_pair_and_redaction(self):
        ev=self.pair();raw=w.canon(ev)
        self.assertNotIn(b"fixture sensitive",raw);self.assertNotIn(self.s.settings.account.encode(),raw)
        self.assertNotIn(b"fixture-plan",raw);self.assertEqual(self.s.reviews,1)
        self.assertEqual(ev["start"]["claims"],ev["review"]["claims"])
        self.assertEqual(ev["start"]["files"],ev["review"]["files"])
        self.assertEqual(ev["start"]["files"]["plan"],self.start["plan_sha256"])
        self.assertFalse(ev["deployment_authorized"])
    def test_actual_pair_to_signed_chain(self):
        ev=self.pair()
        private=self.base/"private.pem";private.write_bytes(l.command(["genpkey","-algorithm","ED25519"]));private.chmod(0o600)
        public=self.base/"public.pem";public.write_bytes(l.command(["pkey","-in",str(private),"-pubout"]))
        der=l.key_der(public);pin=w.sha(der);chain="d"*32
        ledger=self.base/"ledger";ledger.mkdir(mode=0o700)
        with l.ledger(ledger) as fd:
            n,h=l.append(fd,der,pin,chain,w.ZERO,ev,private,ev["start"]["release_sha256"],ev["start"]["host_sha256"])
            self.assertEqual(l.verify(fd,der,pin,chain,h)[:2],(1,h))
        stored=w.load((ledger/"00000001.json").read_bytes())
        self.assertEqual(stored["payload"]["evidence"],ev)
        self.assertFalse(stored["payload"]["evidence"]["approval_granted"])
    def test_preserves_raw_log_digest(self):
        ev=self.pair();f=self.log/REVIEW/"workflow.stderr"
        self.assertEqual(ev["review"]["logs"]["workflow.stderr"],{"sha256":w.sha(f.read_bytes()),"bytes":f.stat().st_size})
    def test_duplicate_capture_marker_denied(self):
        self.record(START,["workflow-start"])
        with self.assertRaises(FileExistsError):self.record(START,["workflow-start"])
    def test_plan_bytes_changed(self):
        p=next(self.plan.rglob("*.tfplan"));put(p,b"changed")
        with self.assertRaises(w.EvidenceError):self.observe(START,["workflow-start"])
    def test_metadata_changed(self):
        p=next(self.plan.rglob("receipt.json"));j(p,{"changed":True})
        with self.assertRaises(w.EvidenceError):self.observe(START,["workflow-start"])
    def test_symlink_plan(self):
        p=next(self.plan.rglob("*.tfplan"));p.unlink();p.symlink_to("/etc/passwd")
        with self.assertRaises(OSError):self.observe(START,["workflow-start"])
    def test_hardlink_plan(self):
        p=next(self.plan.rglob("*.tfplan"));os.link(p,self.base/"duplicate")
        with self.assertRaises(w.EvidenceError):self.observe(START,["workflow-start"])
    def test_symlink_plan_dir(self):
        p=next(self.plan.rglob("*.tfplan")).parent
        dest=self.base/"other";p.rename(dest);p.symlink_to(dest)
        with self.assertRaises(OSError):self.observe(START,["workflow-start"])
    def test_extra_file(self):
        p=next(self.plan.rglob("*.tfplan")).parent;put(p/"extra",b"bad")
        with self.assertRaises(w.EvidenceError):self.observe(START,["workflow-start"])
    def test_wrong_release(self):
        o=w.load(self.settings);o["release_sha256"]="a"*64;self.settings=w.canon(o)
        with self.assertRaises(w.EvidenceError):self.observe(START,["workflow-start"])
    def test_counter_minimum(self):
        p=self.log/START/"gate13.json";o=w.load(p.read_bytes());o["agent_counter_deltas"]["agent_proxy"]=0;j(p,o)
        with self.assertRaises(w.EvidenceError):self.observe(START,["workflow-start"])
    def test_no_approval(self):
        p=self.log/START/"workflow.stdout";o=w.load(p.read_bytes());o["approval_granted"]=True;j(p,o)
        with self.assertRaises(w.EvidenceError):self.observe(START,["workflow-start"])
    def test_noninteger_counts(self):
        p=self.log/START/"workflow.stdout";o=w.load(p.read_bytes());o["counts"]["create"]=True;j(p,o)
        with self.assertRaises(w.EvidenceError):self.observe(START,["workflow-start"])
    def test_replay_is_not_fresh_review(self):
        self.resume()
        called=[]
        report,rc=ex.run(self.s.settings,"workflow-resume",thread=self.start["thread_id"],root=self.workflow,services=self.s,on_review=lambda:called.append(True))
        self.assertEqual(rc,0);self.assertFalse(called);self.assertEqual(self.s.reviews,1)
        report["review_executed"]=False;j(self.log/REVIEW/"workflow.stdout",report)
        with self.assertRaises(w.EvidenceError):self.observe(REVIEW,["workflow-resume","--thread",self.start["thread_id"]])
    def test_wrong_review_thread(self):
        self.resume()
        with self.assertRaises(w.EvidenceError):self.observe(REVIEW,["workflow-resume","--thread","wf-"+"e"*32])
    def test_missing_marker(self):
        self.record(START,["workflow-start"]);self.resume()
        with c.directory(self.log,UID) as fd,self.assertRaises(FileNotFoundError):e.export(fd,START,REVIEW,UID)
    def test_tampered_log(self):
        self.pair();put(self.log/START/"audit.jsonl",b"changed")
        with c.directory(self.log,UID) as fd,self.assertRaises(w.EvidenceError):e.export(fd,START,REVIEW,UID)
    def test_run_id_traversal(self):
        with c.directory(self.log,UID) as fd,self.assertRaises(w.EvidenceError):e.export(fd,"../../etc",REVIEW,UID)
    def test_unprotected_log(self):
        (self.log/START/"workflow.stdout").chmod(0o644)
        with self.assertRaises(w.EvidenceError):self.observe(START,["workflow-start"])
    def test_missing_audit(self):
        (self.log/START/"audit.jsonl").unlink()
        with self.assertRaises(FileNotFoundError):self.observe(START,["workflow-start"])
    def test_malformed_json_duplicate(self):
        put(self.log/START/"workflow.stdout",b'{"status":"PLAN_VALIDATED","status":"AWAITING_APPROVAL"}')
        with self.assertRaises(w.EvidenceError):self.observe(START,["workflow-start"])
    def test_failed_review_no_callback(self):
        next(self.plan.rglob("*.tfplan")).write_bytes(b"tamper")
        called=[]
        r,rc=ex.run(self.s.settings,"workflow-resume",thread=self.start["thread_id"],root=self.workflow,services=self.s,on_review=lambda:called.append(True))
        self.assertNotEqual(rc,0);self.assertFalse(called)

def fixture_ev(n=1):
    token=f"{n:032x}"
    claims={k:("a"*64 if p==w.HEX else p.split("[")[0]+token) for k,p in w.CLAIMS.items()}
    run={"schema":"HEPH-GATE15-RUN-1","run_id":"run-"+f"{n*2:032x}","command":"workflow-start",
         "observed_at":"2026-01-01T00:00:00Z","host_sha256":"b"*64,"release_sha256":"c"*64,"settings_sha256":"d"*64,
         "claims":claims,"files":{k:"a"*64 for k in (*w.PLAN_FILES,"plan")},
         "logs":{k:{"sha256":"e"*64,"bytes":1} for k in w.LOG_LIMITS},"state_identity_sha256":"f"*64,
         "authority":"NO_APPROVAL_NO_DEPLOYMENT","provenance":"ROOT_CAPTURE_OF_LOCAL_CLAIMS_NOT_REMOTE_ATTESTATION"}
    review=copy.deepcopy(run);review["command"]="workflow-resume";review["run_id"]="run-"+f"{n*2+1:032x}"
    return w.evidence({"schema":"HEPH-GATE15-EVIDENCE-1","start":run,"review":review,"approval_granted":False,"deployment_authorized":False})

class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name);self.dir=self.base/"ledger";self.dir.mkdir(mode=0o700)
        self.private=self.base/"private.pem";self.public=self.base/"public.pem"
        self.private.write_bytes(l.command(["genpkey","-algorithm","ED25519"]));self.private.chmod(0o600)
        self.public.write_bytes(l.command(["pkey","-in",str(self.private),"-pubout"]))
        self.der=l.key_der(self.public);self.pin=w.sha(self.der);self.chain="f"*32
    def append(self,ev,head=w.ZERO,**override):
        with l.ledger(self.dir) as fd:return l.append(fd,self.der,self.pin,self.chain,head,ev,self.private,
                                        override.get("release","c"*64),override.get("host","b"*64))
    def verify(self,head,*,pin=None,chain=None):
        with l.ledger(self.dir) as fd:return l.verify(fd,self.der,pin or self.pin,chain or self.chain,head)
    def change(self,n,f):
        p=self.dir/f"{n:08d}.json";o=w.load(p.read_bytes());f(o);j(p,o)
    def test_real_ed25519_two_entries(self):
        n,h=self.append(fixture_ev());self.assertEqual(n,1)
        n,h=self.append(fixture_ev(2),h);self.assertEqual(self.verify(h)[:2],(2,h))
        p=self.dir/"00000002.json";self.assertEqual(w.sha(p.read_bytes()),h)
        self.assertEqual(w.load(p.read_bytes())["payload"]["previous_sha256"],w.sha((self.dir/"00000001.json").read_bytes()))
    def test_signature_tamper_even_with_new_head(self):
        _,h=self.append(fixture_ev());self.change(1,lambda o:o["payload"].update(sealed_at="2026-12-01T00:00:01Z"))
        with self.assertRaises(w.EvidenceError):self.verify(w.sha((self.dir/"00000001.json").read_bytes()))
    def test_truncated_tail_detected(self):
        _,h=self.append(fixture_ev());_,last=self.append(fixture_ev(2),h);(self.dir/"00000002.json").unlink()
        with self.assertRaises(w.EvidenceError):self.verify(last)
    def test_deleted_prefix(self):
        _,h=self.append(fixture_ev());_,last=self.append(fixture_ev(2),h);(self.dir/"00000001.json").unlink()
        with self.assertRaises(w.EvidenceError):self.verify(last)
    def test_reorder(self):
        _,h=self.append(fixture_ev());_,last=self.append(fixture_ev(2),h)
        a,b=(self.dir/f"{i:08d}.json" for i in (1,2));a.rename(self.base/"tmp");b.rename(a);(self.base/"tmp").rename(b)
        with self.assertRaises(w.EvidenceError):self.verify(last)
    def test_duplicate_workflow(self):
        _,h=self.append(fixture_ev())
        with self.assertRaises(w.EvidenceError):self.append(fixture_ev(),h)
        self.assertEqual(self.verify(h)[0],1)
    def test_replay_changed_run_id(self):
        _,h=self.append(fixture_ev());ev=fixture_ev()
        ev["start"]["run_id"]="run-"+"e"*32;ev["review"]["run_id"]="run-"+"f"*32
        with self.assertRaises(w.EvidenceError):self.append(ev,h)
    def test_wrong_key_pin(self):
        _,h=self.append(fixture_ev())
        with self.assertRaises(w.EvidenceError):self.verify(h,pin="0"*64)
    def test_wrong_chain_id(self):
        _,h=self.append(fixture_ev())
        with self.assertRaises(w.EvidenceError):self.verify(h,chain="a"*32)
    def test_wrong_release_pin(self):
        with self.assertRaises(w.EvidenceError):self.append(fixture_ev(),release="a"*64)
    def test_wrong_host_pin(self):
        with self.assertRaises(w.EvidenceError):self.append(fixture_ev(),host="a"*64)
    def test_wrong_private_key(self):
        self.private.write_bytes(l.command(["genpkey","-algorithm","ED25519"]))
        with self.assertRaises(w.EvidenceError):self.append(fixture_ev())
        self.assertEqual(self.verify(w.ZERO)[0],0)
    def test_does_not_accept_other_key_type(self):
        other=self.base/"other.pem"
        private=l.command(["genpkey","-algorithm","X25519"])
        other.write_bytes(l.command(["pkey","-pubout"],input=private))
        with self.assertRaises(w.EvidenceError):l.key_der(other)
    def test_tampered_signature(self):
        _,h=self.append(fixture_ev());self.change(1,lambda o:o.update(signature_hex="0"*128))
        with self.assertRaises(w.EvidenceError):self.verify(w.sha((self.dir/"00000001.json").read_bytes()))
    def test_unknown_field(self):
        ev=fixture_ev();ev["start"]["secret"]="not allowed"
        with self.assertRaises(w.EvidenceError):self.append(ev)
    def test_changed_plan_between_phases(self):
        ev=fixture_ev();ev["review"]["claims"]["plan_sha256"]="d"*64;ev["review"]["files"]["plan"]="d"*64
        with self.assertRaises(w.EvidenceError):self.append(ev)
    def test_approval_cannot_be_sealed(self):
        ev=fixture_ev();ev["approval_granted"]=True
        with self.assertRaises(w.EvidenceError):self.append(ev)
    def test_pending_crash_stops(self):
        put(self.dir/".pending",b"incomplete")
        with self.assertRaises(w.EvidenceError):self.verify(w.ZERO)
    def test_wrong_head_blocks_append(self):
        _,h=self.append(fixture_ev())
        with self.assertRaises(w.EvidenceError):self.append(fixture_ev(2))
        self.assertEqual(self.verify(h)[0],1)
    def test_concurrent_lock(self):
        with l.ledger(self.dir),self.assertRaises(BlockingIOError):self.verify(w.ZERO)
    def test_record_symlink_rejected(self):
        _,h=self.append(fixture_ev());p=self.dir/"00000001.json";dest=self.base/"outside";p.rename(dest);p.symlink_to(dest)
        with self.assertRaises(OSError):self.verify(h)
    def test_noncanonical_record(self):
        _,h=self.append(fixture_ev());p=self.dir/"00000001.json";put(p,p.read_bytes()+b"\n")
        with self.assertRaises(w.EvidenceError):self.verify(w.sha(p.read_bytes()))
    def test_key_permissions(self):
        self.private.chmod(0o644)
        with self.assertRaises(w.EvidenceError):self.append(fixture_ev())
    def test_no_privileged_key_or_signer_in_runtime_sources(self):
        from scripts.operations.build_gate15_release import FILES
        self.assertNotIn("scripts/operations/gate15_ledger.py",FILES)
        self.assertTrue(all(not f.endswith(".pem") for f in FILES))

if __name__=="__main__":unittest.main()
