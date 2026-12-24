#!/usr/bin/env python3
"""Offline fixture checker; explicit local binary, isolated Checkov vendor and test-only path."""
import argparse
import copy
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from core.policy_gate import process,scan,opa_result,OPA_ARGS
from security.gate14.selftest import run,fixture

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--opa",required=True,type=Path)
    p.add_argument("--checkov-vendor",required=True,type=Path)
    a=p.parse_args()
    suite=unittest.TestLoader().discover(str(ROOT/"tests/unit"),pattern="test_gate14.py")
    r=unittest.TextTestRunner(verbosity=2).run(suite)
    if not r.wasSuccessful():return 2
    # Temporary source tree and immutable input paths in this developer-only test.
    with tempfile.TemporaryDirectory(prefix="gate14-native-") as tmp:
        work=Path(tmp);runtime=work/"runtime";runtime.mkdir()
        (runtime/"bin").mkdir();shutil.copy2(a.opa,runtime/"bin/opa")
        shutil.copytree(ROOT/"security/gate14",runtime/"security/gate14",ignore=shutil.ignore_patterns("__pycache__"))
        (runtime/"runtime").mkdir()
        shutil.copyfile(ROOT/"runtime/gate14-checkov.lock",runtime/"runtime/gate14-checkov.lock")
        (runtime/"policy-vendor").symlink_to(a.checkov_vendor.resolve(),target_is_directory=True)
        def runner(argv,d,timeout):
            if argv[0]=="/usr/bin/python3":argv=[sys.executable,*argv[1:]]
            return process(argv,d,timeout)
        result=run(work,root=runtime,require_root=False,runner=runner)
        print(json.dumps(result,sort_keys=True),flush=True)
        # Exercise all four Checkov controls individually with real plan scans.
        for field,inner,value,code in (
            ("root_block_device","encrypted",False,"HEPH-004-STORAGE"),
            ("metadata_options","http_tokens","optional","HEPH-005-IMDS"),
            ("monitoring",None,False,"HEPH-006-MONITORING")):
            plan,expected=fixture()
            for a in (plan["resource_changes"][0]["change"]["after"],
                      plan["planned_values"]["root_module"]["child_modules"][0]["resources"][0]["values"]):
                if inner is None:a[field]=value
                else:a[field][0][inner]=value
            clean,allow,codes,*_=scan(json.dumps(plan).encode(),expected,work,root=runtime,require_root=False,runner=runner)
            if (clean,allow,codes)!=(False,False,(code,)):raise RuntimeError("Native negative case")
            print(json.dumps({"native_case":field,"checkov_allow":clean,"opa_allow":allow,"opa_codes":codes}),flush=True)
        # Additional exact enterprise Rego decisions: run real OPA independently of Checkov.
        def change(plan):return plan["resource_changes"][0]["change"]
        mutations=[
            ("replace",lambda p:change(p).update(actions=["delete","create"]),"HEPH-001-PLAN-SCOPE"),
            ("unknown_ip",lambda p:change(p)["after_unknown"].update(associate_public_ip_address=True),"HEPH-003-NETWORK"),
            ("unknown_encryption",lambda p:change(p)["after_unknown"].update(root_block_device=[{"encrypted":True}]),"HEPH-004-STORAGE"),
            ("metadata_hop",lambda p:change(p)["after"]["metadata_options"][0].update(http_put_response_hop_limit=2),"HEPH-005-IMDS"),
            ("userdata",lambda p:change(p)["after"].update(user_data="synthetic-not-executable"),"HEPH-007-FORBIDDEN-FIELD"),
            ("unknown_profile",lambda p:change(p)["after_unknown"].update(iam_instance_profile=True),"HEPH-007-FORBIDDEN-FIELD"),
            ("tags",lambda p:change(p)["after"].update(tags={}),"HEPH-008-TAGS"),
            ("extra_resource",lambda p:p["resource_changes"].append(copy.deepcopy(p["resource_changes"][0])),"HEPH-001-PLAN-SCOPE"),
        ]
        for name,mutate,code in mutations:
            plan,expected=fixture();mutate(plan)
            with tempfile.TemporaryDirectory(dir=work) as d:
                d=Path(d);(d/"gate14-input.json").write_text(json.dumps({"plan":plan,"expected":expected}))
                argv=[str(runtime/"bin/opa"),*OPA_ARGS];argv[6]=str(runtime/"security/gate14/policy.rego")
                rc,raw=runner(argv,d,15);allow,codes=opa_result(rc,raw)
                if allow or code not in codes:raise RuntimeError("Rego negative case")
                print(json.dumps({"native_opa_case":name,"allow":allow,"codes":codes}),flush=True)
    return 0
if __name__=="__main__":sys.exit(main())
