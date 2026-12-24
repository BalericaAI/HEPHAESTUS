#!/usr/bin/env python3
"""Human-only preparation/rotation; writes local config only, never applies."""
import argparse
import json
from pathlib import Path
import sys
import tarfile
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/"security/iam"))
sys.path.insert(0,str(ROOT/"scripts/validation"))
import gate04_check as g4
import gate03_check as g3
import gate03_policy as policy
from gate02_check import AWS,settings,require,GateError
from schemas.common import Scope
from core.request_boundary import ApprovedTarget
from core.contract_io import parse_contract,canonical_bytes
from tools.aws.discovery import CANONICAL_OWNER

WORK=ROOT/".heph/gate06"
def foundation_target(aws,c):
    # Gate 04 network() already verifies the exact Gate 02 workload.
    rows=aws.ec2("describe-vpcs","--filters","Name=tag:Name,Values=heph-dev-workload")["Vpcs"]
    require(len(rows)==1 and rows[0]["OwnerId"]==aws.account and
            rows[0]["CidrBlock"]=="10.50.0.0/16" and rows[0]["VpcId"]!=c["vpc_id"],"Wrong workload VPC")
    vpc=rows[0]["VpcId"]
    s=aws.ec2("describe-subnets","--filters",f"Name=vpc-id,Values={vpc}")["Subnets"]
    g=aws.ec2("describe-security-groups","--filters",f"Name=vpc-id,Values={vpc}")["SecurityGroups"]
    require(len(s)==2 and len(g)==1 and g[0]["GroupName"]=="default" and
            g[0]["IpPermissions"]==[] and g[0]["IpPermissionsEgress"]==[],"Workload baseline changed")
    return ApprovedTarget(scope=Scope(account_id=aws.account,region=aws.region,environment="dev"),
        workload_vpc_id=vpc,subnet_ids=tuple(sorted(x["SubnetId"] for x in s)),
        security_group_ids=(g[0]["GroupId"],),ami_ids=(c["ami_id"],),ami_owner_id=CANONICAL_OWNER)

def inspect_release(release):
    require(release.is_file() and not release.is_symlink() and 0<release.stat().st_size<=150*1024*1024,"Invalid archive")
    sha=g4.filehash(release)
    require(release.name==sha+".tar.gz","Release filename mismatch")
    with tarfile.open(release,"r:gz") as tar:
        members=[m for m in tar if m.name=="config/gate06.target.json"]
        require(len(members)==1 and members[0].isfile() and 0<members[0].size<=16384,"Release target missing/invalid")
        raw=tar.extractfile(members[0]).read(16385)
    return sha,parse_contract(ApprovedTarget,raw)

def rotation_config(old,sha):
    # Recompile the same sealed roles/model with exactly one changed release digest.
    new=policy.compile_config(old["account"],old["region"],old["profile"],old["reviewer_role_arn"],
        old.get("model_id"),artifact_sha256=sha,inference_profile=old.get("inference_profile"))
    require(not old["test_role_arn"] and old.get("artifact_sha256")!=sha,"Identity must be sealed; use a new digest")
    for k,v in old.items():
        if k not in {"artifact_sha256","policies"}:
            require(new[k]==v,"Non-release identity configuration changed")
    for name in old["policies"]:
        if name!="runtime":
            require(new["policies"][name]==old["policies"][name],"Unexpected role mutation")
        else:
            require(new["policies"][name]["trust"]==old["policies"][name]["trust"],"Runtime trust changed")
    return new

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    sub=ap.add_subparsers(dest="action",required=True)
    sub.add_parser("prepare-target")
    sub.add_parser("pause")
    rotate=sub.add_parser("rotate");rotate.add_argument("--release-file",type=Path,required=True)
    args=ap.parse_args()
    try:
        aws=AWS(*settings());g3.live_identity(aws)
        c,i=g4.config(aws)
        g3.verify_iam(aws,i);g4.release_check(aws,c)
        require(c["launch"]==(args.action!="rotate"),"Unexpected launch flag")
        g4.network(aws,c,args.action!="rotate")
        expected=foundation_target(aws,c)
        WORK.mkdir(parents=True,exist_ok=True)
        if args.action=="prepare-target":
            g3.create_exclusive(WORK/"target.json",canonical_bytes(expected).decode()+"\n")
            print("TARGET_WRITTEN: .heph/gate06/target.json (review before building)")
        elif args.action=="pause":
            old=g4.CFG.read_text()
            g3.create_exclusive(WORK/"runtime.before-pause.json",old)
            g4.rewrite(g4.CFG,old,g3.text(c|{"launch":False}))
            print("LAUNCH_DISABLED_LOCALLY: review plan for exactly one runtime destruction")
        else:
            sha,t=inspect_release(args.release_file)
            require(t==expected,"Embedded target differs from independently verified foundation")
            require(sha!=c["release_sha256"],"New release digest required")
            newc=c|{"release_sha256":sha}
            g4.release_check(aws,newc) # Human must have uploaded exact new archive already.
            newi=rotation_config(i,sha)
            a,b=g3.CONFIG.read_text(),g4.CFG.read_text()
            # Paused runtime, exclusive backups; two local rewrites are not transactional.
            g3.create_exclusive(WORK/"identity.before-rotate.json",a)
            g3.create_exclusive(WORK/"runtime.before-rotate.json",b)
            g4.rewrite(g3.CONFIG,a,g3.text(newi))
            g4.rewrite(g4.CFG,b,g3.text(newc))
            print("ROTATION_CONFIG_WRITTEN: review identity and S3 endpoint plans; launch stays false")
        return 0
    except (GateError,ValueError,OSError,KeyError,TypeError,tarfile.TarError) as e:
        print("ROTATION STOPPED: "+type(e).__name__+"; inspect local state/backups",file=sys.stderr)
        return 1

if __name__=="__main__":sys.exit(main())
