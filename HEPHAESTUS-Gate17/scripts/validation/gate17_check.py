#!/usr/bin/env python3
"""Offline Gate17 validation. Optional native local terraform_data fixture only."""
import argparse,json,os,subprocess,sys,tempfile,unittest,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from scripts.operations import gate17_toolchain as tc
from core.planner_toolchain import file_sha
from security.gate15 import wire as w

def native(root):
    tf=root/"bin/terraform";w.eq(file_sha(tf,120*1024*1024),tc.TF_SHA)
    with tempfile.TemporaryDirectory(prefix="heph17-native-") as d:
        work=Path(d);(work/"module").mkdir()
        (work/"main.tf").write_text('terraform { required_version = "= 1.14.8" }\nmodule "workload" { source = "./module" }\n')
        (work/"module/main.tf").write_text('resource "terraform_data" "this" {}\n')
        env=tc.environment(work,"us-east-1",root)
        tc.run("init-local",work,env,root)
        command=[str(tf),"plan","-input=false","-no-color","-out=review.tfplan"]
        subprocess.run(command,cwd=work,env=env,stdin=subprocess.DEVNULL,capture_output=True,check=True,timeout=30)
        with zipfile.ZipFile(work/"review.tfplan") as z:
            w.eq(set(z.namelist()),{"tfplan","tfstate","tfstate-prev","tfconfig/m-/main.tf",
                  "tfconfig/m-workload/main.tf","tfconfig/modules.json",".terraform.lock.hcl"})
        tc.run("apply",work,env,root)
        state=json.loads((work/"terraform.tfstate").read_text())
        w.eq(len(state["resources"]),1);w.eq(state["resources"][0]["type"],"terraform_data")
        p=subprocess.run([str(tf),*tc.COMMANDS["apply"][0]],cwd=work,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=30)
        w.need(p.returncode!=0 and b"Saved plan is stale" in p.stderr,"NATIVE_STALE_PLAN")
        return True
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--native-root",type=Path);x=p.parse_args()
    try:
        suite=unittest.defaultTestLoader.discover(str(ROOT/"tests/unit"),pattern="test_gate17.py")
        r=unittest.TextTestRunner(verbosity=2).run(suite)
        if not r.wasSuccessful() or r.testsRun<46:return 2
        native_pass=native(x.native_root.resolve()) if x.native_root else False
        print(json.dumps({"status":"GATE17_OFFLINE_EXECUTION_PASS","tests":r.testsRun,
          "actual_ed25519":True,"actual_cms_encryption":True,"native_local_saved_plan_apply":native_pass,
          "native_local_stale_replay_rejected":native_pass,"aws_provider_live_apply":False,"live_aws":False}))
        return 0
    except Exception:
        print("GATE17_OFFLINE_CHECK_BLOCKED",file=sys.stderr);return 2
if __name__=="__main__":sys.exit(main())
