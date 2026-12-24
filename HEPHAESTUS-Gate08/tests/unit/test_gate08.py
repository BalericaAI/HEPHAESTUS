"""Offline catalog, renderer, provenance, negative and end-to-end tests."""
from datetime import timedelta
from dataclasses import replace
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from core.catalog import (scan,sha,verify_files,load_verified,MANIFEST,MODULE,
    FILES,PATHS,LOCK,descriptor,module_digest)
from core.contract_io import canonical_bytes,digest,parse_contract,ContractRejected
from core.request_boundary import CatalogPin,bind_design
from schemas.catalog import CatalogManifest
from schemas.common import stamp
from schemas.workflow_state import WorkflowState
from core.workflow_contract import advance
from agents.terraform_agent import render,verify_render
from core import catalog_flow
from scripts.operations.catalog_revision import reviewed_catalog,PREFIX
from scripts.validation.gate05_demo import build_fixture,NOW
from test_gate07 import Model,response,idecision,choice,run,REQUEST,CFG
from test_gate06 import ctx,NOW as LIVE_NOW

ROOT=Path(__file__).resolve().parents[2]
C=ROOT/PREFIX

def checked(found=None):
    found=scan(C,require_root=False) if found is None else found
    m=parse_contract(CatalogManifest,found[MANIFEST])
    return verify_files(found,CatalogPin(revision="a"*40,catalog_sha256=sha(found[MANIFEST]),module_sha256=m.module_sha256))

def ref():
    target,_,states=build_fixture()
    st=states[2]
    return target,st.request,st.inventory,st.desired_state

def render_fixture(catalog=None,now=NOW):
    target,r,i,d=ref()
    return render(r,i,d,target=target,catalog=catalog or checked(),now=now)

def forged_manifest(found):
    entries=tuple(descriptor(k,found[k]) for k in FILES)
    m=CatalogManifest(schema_version="1.0",module_id="aws.ec2.private",
        module_version="0.1.0",files=entries,module_sha256=module_digest(entries))
    return found|{MANIFEST:canonical_bytes(m)+b"\n"}

class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.found=scan(C,require_root=False);self.catalog=checked(self.found)

    def test_verified_exact_catalog(self):
        self.assertEqual(tuple(k for k,v in self.catalog.files),PATHS)
        self.assertEqual(len(FILES),8)
        self.assertEqual(self.catalog.pin.catalog_sha256,sha(self.found[MANIFEST]))

    def test_tampered_module(self):
        with self.assertRaisesRegex(ContractRejected,"CATALOG_CONTENT_MISMATCH"):
            verify_files(self.found|{MODULE+"main.tf":self.found[MODULE+"main.tf"]+b"\n"},self.catalog.pin)

    def test_tampered_lock(self):
        with self.assertRaises(ContractRejected):
            verify_files(self.found|{LOCK:b"evil-provider"},self.catalog.pin)

    def test_tampered_manifest(self):
        with self.assertRaisesRegex(ContractRejected,"CATALOG_MANIFEST_MISMATCH"):
            verify_files(self.found|{MANIFEST:self.found[MANIFEST]+b"\n"},self.catalog.pin)

    def test_rehashed_unapproved_content(self):
        forged=forged_manifest(self.found|{MODULE+"main.tf":b"unapproved\n"})
        with self.assertRaisesRegex(ContractRejected,"CATALOG_MANIFEST_MISMATCH"):
            verify_files(forged,self.catalog.pin)

    def test_missing_file(self):
        f=self.found.copy();f.pop(MODULE+"main.tf")
        with self.assertRaisesRegex(ContractRejected,"CATALOG_FILE_SET"):
            verify_files(f,self.catalog.pin)

    def test_extra_file_and_override(self):
        for k in (MODULE+"override.tf",MODULE+"evil.auto.tfvars", "elsewhere.tf"):
            with self.assertRaises(ContractRejected):
                verify_files(self.found|{k:b"bad"},self.catalog.pin)

    def test_duplicate_manifest_entry(self):
        m=json.loads(self.found[MANIFEST]);m["files"].append(m["files"][0])
        raw=json.dumps(m).encode()
        with self.assertRaises(ContractRejected):
            verify_files(self.found|{MANIFEST:raw},self.catalog.pin.model_copy(update={"catalog_sha256":sha(raw)}))

    def test_constrained_metadata(self):
        raw=json.loads(self.found[MODULE+"metadata.json"]);raw["version"]="0.2.0"
        with self.assertRaises(ContractRejected):
            checked(forged_manifest(self.found|{MODULE+"metadata.json":json.dumps(raw).encode()}))

    def test_constrained_policy(self):
        raw=json.loads(self.found[MODULE+"constraints.json"]);raw["public_ip"]=True
        with self.assertRaises(ContractRejected):
            checked(forged_manifest(self.found|{MODULE+"constraints.json":json.dumps(raw).encode()}))

    def test_boolean_number_not_false(self):
        raw=json.loads(self.found[MODULE+"constraints.json"]);raw["public_ip"]=0
        with self.assertRaises(ContractRejected):
            checked(forged_manifest(self.found|{MODULE+"constraints.json":json.dumps(raw).encode()}))

    def test_catalog_symlink(self):
        with tempfile.TemporaryDirectory() as t:
            d=Path(t)/"catalog";shutil.copytree(C,d)
            f=d/MODULE/"main.tf";f.unlink();f.symlink_to(C/MODULE/"main.tf")
            with self.assertRaisesRegex(ContractRejected,"CATALOG_UNSAFE_PATH"):
                scan(d,require_root=False)

    def test_extra_directory_or_hidden_file(self):
        with tempfile.TemporaryDirectory() as t:
            d=Path(t)/"catalog";shutil.copytree(C,d)
            (d/".terraform").mkdir()
            with self.assertRaisesRegex(ContractRejected,"CATALOG_UNEXPECTED_FILE"):
                scan(d,require_root=False)

    def test_pin_file(self):
        with tempfile.TemporaryDirectory() as t:
            d=Path(t)/"catalog";shutil.copytree(C,d);pin=Path(t)/"pin.json"
            pin.write_bytes(canonical_bytes(self.catalog.pin))
            self.assertEqual(load_verified(d,pin,require_root=False),self.catalog)
            pin.write_text("{}")
            with self.assertRaises(ContractRejected):load_verified(d,pin,require_root=False)

    def test_git_reviewed_blob_revision(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t).resolve();d=p/PREFIX;d.parent.mkdir(parents=True)
            shutil.copytree(C,d)
            def git(*a):return subprocess.run(["git","-C",str(p),*a],check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20).stdout
            git("init","-q");git("add","infra");git("-c","user.name=Fixture","-c","user.email=fixture@example.invalid","commit","-qm","Reviewed fixture")
            commit=git("rev-parse","HEAD").decode().strip()
            c=reviewed_catalog(p,commit);self.assertEqual(c.pin.revision,commit)
            with self.assertRaises(ContractRejected):reviewed_catalog(p,"HEAD")
            # Alter and rehash catalog: still fails selected commit comparison.
            new=forged_manifest(self.found|{MODULE+"main.tf":b"changed source"})
            for k,v in new.items():(d/k).write_bytes(v)
            with self.assertRaisesRegex(ContractRejected,"CATALOG_GIT_CONTENT"):reviewed_catalog(p,commit)

class RenderTests(unittest.TestCase):
    def setUp(self):
        self.target,self.req,self.inv,self.des=ref();self.catalog=checked()
    def go(self,r=None,i=None,d=None,now=NOW):
        return render(r or self.req,i or self.inv,d or self.des,target=self.target,catalog=self.catalog,now=now)
    def test_six_files_and_fixed_source(self):
        r=self.go();files=dict(r.files);root=json.loads(files["main.tf.json"])
        self.assertEqual(set(files),{"main.tf.json",LOCK,*["module/"+f for f in ("main.tf","outputs.tf","variables.tf","versions.tf")]})
        self.assertEqual(root["module"]["workload"]["source"],"./module")
        self.assertEqual(set(root["module"]["workload"]),{"source","name","instance_type","ebs_size_gb","ami_id","subnet_id","security_group_id"})
        self.assertEqual(root["terraform"]["backend"],{"s3":{}})
        self.assertEqual(root["terraform"]["required_providers"],{"aws":{"source":"hashicorp/aws","version":"= 6.66.0"}})
        self.assertEqual(root["provider"],{"aws":{"region":self.req.scope.region,"allowed_account_ids":[self.req.scope.account_id]}})
        self.assertNotIn("resource",root)
        self.assertEqual(files["module/main.tf"],self.catalog.bytes_for(MODULE+"main.tf"))

    def test_renders_exact_selected_values(self):
        z=self.go();s=z.selection;r=json.loads(dict(z.files)["main.tf.json"])["module"]["workload"]
        self.assertEqual(s.desired_state_sha256,digest(self.des))
        self.assertEqual(s.parameters.requested,self.req.parameters)
        for k in ("ami_id","subnet_id","security_group_id"):
            self.assertEqual(r[k],getattr(self.des.design,k))
        for k in ("name","instance_type","ebs_size_gb"):
            self.assertEqual(r[k],getattr(self.req.parameters,k))
        self.assertEqual(s.catalog_revision,self.catalog.pin.revision)

    def test_manifest_hashes_each_exact_file(self):
        z=self.go();self.assertEqual(z.manifest.module_selection_sha256,digest(z.selection))
        self.assertEqual(z.config_sha256,digest(z.manifest))
        for f in z.manifest.files:self.assertEqual(f,descriptor(f.path,dict(z.files)[f.path]))

    def test_deterministic_same_history(self):
        a,b=self.go(),self.go()
        self.assertEqual(a,b);self.assertEqual(a.config_sha256,b.config_sha256)

    def test_tamper_render_file_detected(self):
        z=self.go();f=dict(z.files);f["main.tf.json"]=b"{}"
        changed=replace(z,files=tuple(sorted(f.items())))
        with self.assertRaisesRegex(ContractRejected,"CONFIG_MISMATCH"):
            verify_render(changed,self.req,self.inv,self.des,target=self.target,catalog=self.catalog,now=NOW)

    def test_stale_discovery(self):
        with self.assertRaisesRegex(ContractRejected,"NEEDS_DISCOVERY"):
            self.go(now=NOW+timedelta(seconds=301))

    def test_incomplete_inventory(self):
        # Alter completeness using valid failed form rather than smuggling records.
        # Structural validation or contract rejection both fail closed.
        from pydantic import ValidationError
        i=self.inv.model_copy(update={"completeness":"PARTIAL"})
        with self.assertRaises((ValidationError,ContractRejected)):self.go(i=i)

    def test_wrong_desired_request_digest(self):
        with self.assertRaisesRegex(ContractRejected,"DESIRED_STATE_MISMATCH"):
            self.go(d=self.des.model_copy(update={"request_sha256":"9"*64}))

    def test_changed_intent_params(self):
        d=self.des.model_copy(update={"parameters":self.des.parameters.model_copy(update={"ebs_size_gb":50})})
        with self.assertRaisesRegex(ContractRejected,"DESIRED_STATE_MISMATCH"):self.go(d=d)

    def test_unapproved_subnet(self):
        d=self.des.model_copy(update={"design":self.des.design.model_copy(update={"subnet_id":"subnet-"+"9"*17})})
        with self.assertRaisesRegex(ContractRejected,"UNAPPROVED_REFERENCE"):self.go(d=d)

    def test_module_name_more_constrained_than_gate05(self):
        r=self.req.model_copy(update={"parameters":self.req.parameters.model_copy(update={"name":"customer-prod"})})
        d=bind_design(canonical_bytes(self.des.design),request=r,inventory=self.inv,target=self.target,now=NOW)
        with self.assertRaisesRegex(ContractRejected,"MODULE_NAME_CONSTRAINT"):self.go(r=r,d=d)

    def test_scope_mismatch(self):
        r=self.req.model_copy(update={"scope":self.req.scope.model_copy(update={"account_id":"999999999999"})})
        with self.assertRaisesRegex(ContractRejected,"SCOPE_MISMATCH"):self.go(r=r)

    def test_workflow_transition(self):
        z=self.go()
        b=dict(schema_version="1.0",request_id=self.req.request_id,trace_id=self.req.trace_id,
               scope=self.req.scope,request=self.req,inventory=self.inv,desired_state=self.des,updated_at=stamp(NOW))
        a=WorkflowState(**b,status="DESIGN_PROPOSED")
        m=WorkflowState(**b,status="MODULE_SELECTED",module_selection=z.selection)
        c=WorkflowState(**b,status="CONFIG_GENERATED",module_selection=z.selection,config_sha256=z.config_sha256)
        self.assertEqual(advance(a,m,target=self.target,pin=self.catalog.pin,now=NOW),m)
        self.assertEqual(advance(m,c,target=self.target,pin=self.catalog.pin,now=NOW),c)
        self.assertIsNone(c.plan)

    def test_fixed_safety_in_module(self):
        text=self.catalog.bytes_for(MODULE+"main.tf").decode()
        for exact in ('resource "aws_instance" "this"','associate_public_ip_address = false','monitoring                  = true',
                      'http_tokens                 = "required"','volume_type           = "gp3"','encrypted             = true'):
            self.assertIn(exact,text)
        for forbidden in ('provisioner "', 'data "', 'user_data', 'iam_instance_profile', 'key_name', 'local-exec', 'remote-exec'):
            self.assertNotIn(forbidden,text)
        self.assertEqual(text.count('resource "'),1)

class FlowTests(unittest.TestCase):
    def test_corrupt_catalog_before_model(self):
        with patch.object(catalog_flow,"load_verified",side_effect=ContractRejected("CATALOG_CONTENT_MISMATCH")),patch.object(catalog_flow,"run_reason") as reason:
            r,rc=catalog_flow.run_render(CFG,REQUEST)
            self.assertEqual(rc,2);self.assertEqual(r["model_budget"]["attempted_calls"],0)
            reason.assert_not_called()

    def test_positive_full_gate07_fixture_then_render(self):
        m=Model(response(idecision()),response(choice()))
        base,rc,*_=run(m,details=True);self.assertEqual(rc,0)
        _,target=ctx()
        with patch.object(catalog_flow,"load_verified",return_value=checked()),patch.object(catalog_flow,"run_reason",return_value=(base,rc)),patch.object(catalog_flow,"load_target",return_value=target):
            r,rc=catalog_flow.run_render(CFG,REQUEST,now=lambda:LIVE_NOW)
            self.assertEqual(rc,0);self.assertEqual(r["status"],"CONFIG_GENERATED")
            self.assertEqual(r["stages"],["INTENT_VALIDATED","DISCOVERED","DESIGN_PROPOSED","MODULE_SELECTED","CONFIG_GENERATED"])
            self.assertEqual(r["model_budget"]["attempted_calls"],2)
            self.assertNotIn("root_configuration",r);self.assertNotIn("inventory",r)
            for k in ("deployment_authorized","approval_granted","plan_created","terraform_executed","backend_bound"):self.assertFalse(r[k])
            detail,rc=catalog_flow.run_render(CFG,REQUEST,details=True,now=lambda:LIVE_NOW)
            self.assertEqual(rc,0);self.assertEqual(detail["config_sha256"],r["config_sha256"])
            self.assertIn("module_selection",detail);self.assertIn("root_configuration",detail)
    def test_ambiguous_stops(self):
        with patch.object(catalog_flow,"load_verified",return_value=checked()),patch.object(catalog_flow,"load_target") as load:
            r,rc=catalog_flow.run_render(CFG,b"build anything")
            self.assertEqual(rc,2);self.assertEqual(r["status"],"CLARIFICATION_REQUIRED")
            self.assertEqual(r["model_budget"]["attempted_calls"],0);load.assert_not_called()
    def test_stale_after_reason(self):
        m=Model(response(idecision()),response(choice()))
        base,rc,*_=run(m,details=True);_,target=ctx()
        with patch.object(catalog_flow,"load_verified",return_value=checked()),patch.object(catalog_flow,"run_reason",return_value=(base,rc)),patch.object(catalog_flow,"load_target",return_value=target):
            r,rc=catalog_flow.run_render(CFG,REQUEST,now=lambda:LIVE_NOW+timedelta(seconds=301))
            self.assertEqual(rc,2);self.assertEqual(r["status"],"NEEDS_DISCOVERY")
            self.assertNotIn("config_sha256",r)
    def test_catalog_report_no_cloud(self):
        r=catalog_flow.catalog_report(checked())
        self.assertEqual(r["status"],"CATALOG_VERIFIED")
        self.assertFalse(r["deployment_authorized"])

if __name__=="__main__":unittest.main()
