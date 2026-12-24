"""Credential-free Gate 04 contract and bootloader tests."""
from pathlib import Path
import importlib.util,json,sys,tempfile,tarfile,io,unittest
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"security/iam"),str(ROOT/"scripts/validation")]
import gate03_policy as p
from gate04_policy import artifact_bucket,artifact_key,profile_contract
from core.settings import load
from integrations.bedrock.client import heartbeat
from test_gate03 import decision
spec=importlib.util.spec_from_file_location("boot",ROOT/"infra/terraform/modules/runtime/bootstrap.py")
boot=importlib.util.module_from_spec(spec);spec.loader.exec_module(boot)
ACCOUNT="123456789012";REGION="us-east-1";REVIEWER=f"arn:aws:iam::{ACCOUNT}:role/reviewer";SHA="a"*64
PROFILE={"arn":f"arn:aws:bedrock:{REGION}:{ACCOUNT}:inference-profile/us.synthetic.model",
         "models":[f"arn:aws:bedrock:{r}::foundation-model/synthetic.model" for r in ("us-east-1","us-west-2")],
         "approved_regions":["us-east-1","us-west-2"]}

class Gate04Tests(unittest.TestCase):
    def test_artifact_exact_read_only(self):
        c=p.compile_config(ACCOUNT,REGION,"heph-dev",REVIEWER,"synthetic.model",artifact_sha256=SHA)
        b=c["policies"]["runtime"]["boundary"]
        obj=f"arn:aws:s3:::{artifact_bucket(ACCOUNT,REGION)}/{artifact_key(SHA)}"
        ctx={"aws:RequestedRegion":REGION,"s3:ResourceAccount":ACCOUNT}
        self.assertEqual(decision(b,"s3:GetObject",obj,ctx),"allowed")
        for action,res,con in (("s3:PutObject",obj,ctx),("s3:GetObject",obj+".other",ctx),
                               ("s3:GetObject",obj,ctx|{"s3:ResourceAccount":"999999999999"}),
                               ("s3:GetObject",f"arn:aws:s3:::heph-dev-tfstate-{ACCOUNT}-{REGION}/dev/identity/terraform.tfstate",ctx)):
            self.assertEqual(decision(b,action,res,con),"explicitDeny")
    def test_geographic_profile_exact_and_no_direct_destination(self):
        c=p.compile_config(ACCOUNT,REGION,"heph-dev",REVIEWER,artifact_sha256=SHA,inference_profile=PROFILE)
        b=c["policies"]["runtime"]["boundary"]
        arn,models,regions=profile_contract(ACCOUNT,REGION,PROFILE)
        self.assertEqual(decision(b,"bedrock:InvokeModel",arn,{"aws:RequestedRegion":REGION}),"allowed")
        for model in models:
            ctx={"aws:RequestedRegion":model.split(":")[3]}
            self.assertEqual(decision(b,"bedrock:InvokeModel",model,ctx),"explicitDeny")
            self.assertEqual(decision(b,"bedrock:InvokeModel",model,ctx|{"bedrock:InferenceProfileArn":arn}),"allowed")
            self.assertEqual(decision(b,"bedrock:InvokeModel",model,ctx|{"bedrock:InferenceProfileArn":arn,"aws:RequestedRegion":"eu-west-1"}),"explicitDeny")
        self.assertEqual(decision(b,"sts:AssumeRole",p.role_arn(ACCOUNT,"deployment"),{"aws:RequestedRegion":REGION}),"explicitDeny")
    def test_reject_global_profile_and_unapproved_destinations(self):
        for profile in (PROFILE|{"arn":PROFILE["arn"].replace("us.synthetic","global.synthetic")},
                        PROFILE|{"approved_regions":["us-east-1"]}):
            with self.assertRaises(ValueError):profile_contract(ACCOUNT,REGION,profile)
    def test_previous_role_contracts_unchanged(self):
        original=p.compile_config(ACCOUNT,REGION,"heph-dev",REVIEWER)
        updated=p.compile_config(ACCOUNT,REGION,"heph-dev",REVIEWER,artifact_sha256=SHA,inference_profile=PROFILE)
        for key in ("planner","discovery","verifier","deployment"):
            self.assertEqual(original["policies"][key],updated["policies"][key])
        self.assertEqual(original["policies"]["runtime"]["trust"],updated["policies"]["runtime"]["trust"])
    def test_settings_tamper_and_no_wildcards(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/"settings.json";c=dict(account=ACCOUNT,region=REGION,model="synthetic.model",release_sha256=SHA)
            f.write_text(json.dumps(c));f.chmod(0o644)
            self.assertEqual(load(f,require_root=False).model,c["model"])
            f.chmod(0o666)
            with self.assertRaises(ValueError):load(f,require_root=False)
            f.chmod(0o644);f.write_text(json.dumps(c|{"model":"*"}))
            with self.assertRaises(ValueError):load(f,require_root=False)
    def test_heartbeat_one_bounded_request_no_model_output_execution(self):
        class Fake:
            def __init__(self):self.calls=[]
            def converse(self,**kw):
                self.calls.append(kw)
                return {"output":{"message":{"content":[{"text":"HEPHAESTUS ONLINE"}]}},"usage":{"inputTokens":12,"outputTokens":4}}
        f=Fake();r=heartbeat(f,"synthetic.model")
        self.assertEqual(r["status"],"ONLINE");self.assertTrue(r["expected_phrase"])
        self.assertEqual(len(f.calls),1);self.assertEqual(f.calls[0]["inferenceConfig"],{"maxTokens":64})
        self.assertNotIn("toolConfig",f.calls[0])
    def test_reject_archive_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);a=d/"bad.tar.gz";out=d/"out";out.mkdir()
            with tarfile.open(a,"w:gz") as t:
                m=tarfile.TarInfo("../escape");m.size=1;t.addfile(m,io.BytesIO(b"x"))
            with self.assertRaises(RuntimeError):boot.extract(a,out)
            self.assertFalse((d/"escape").exists())
    def test_signature_exact_scope(self):
        creds={"AccessKeyId":"SYNTHETIC","SecretAccessKey":"not-a-real-secret","Token":"test-token"}
        host=f"heph-dev-runtime-{ACCOUNT}-{REGION}.s3.{REGION}.amazonaws.com";path=f"/releases/{SHA}.tar.gz"
        dt=datetime(2026,1,1,tzinfo=timezone.utc);h=boot.signed_headers(host,path,REGION,ACCOUNT,creds,dt)
        self.assertIn("/20260101/us-east-1/s3/aws4_request",h["Authorization"])
        self.assertIn("x-amz-expected-bucket-owner",h["Authorization"])
        self.assertNotIn("not-a-real-secret",str(h))
        self.assertNotEqual(h["Authorization"],boot.signed_headers(host,path+".other",REGION,ACCOUNT,creds,dt)["Authorization"])
if __name__=="__main__":unittest.main()
