#!/usr/bin/env python3
"""Human operator only: create the initial empty managed state exactly once."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
from uuid import uuid4
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts/validation"),str(ROOT/"security/iam")]
from gate02_check import AWS,settings,require,verify_bucket
import gate04_check as g4
import gate03_check as g3
from core.planner_session import STATE_KEY,LOCK_KEY,validate_empty_state

def seed(aws,confirm):
    # The control plane must match independently approved earlier seals.
    g3.live_identity(aws);verify_bucket(aws)
    c,i=g4.config(aws);g3.verify_iam(aws,i);g4.release_check(aws,c)
    g4.network(aws,c,True)
    result=aws.s3("list-objects-v2","--prefix",STATE_KEY)
    require(not result.get("IsTruncated") and not result.get("NextContinuationToken"),"Unexpected state prefix pagination")
    keys={o["Key"] for o in result.get("Contents",[])}
    require(keys<= {STATE_KEY}, "Existing lock or unexpected managed-state object; stop")
    with tempfile.TemporaryDirectory(prefix="heph9-state-") as temp:
        path=Path(temp)/"empty.tfstate"
        existing=STATE_KEY in keys
        if not existing:
            require(confirm,"Empty state absent. Human must explicitly confirm first-time seed.")
            # No current object is not proof it never existed: reject historical
            # state versions/delete markers rather than re-seeding a deleted state.
            history=aws.s3("list-object-versions","--prefix",STATE_KEY)
            require(not history.get("IsTruncated") and not any(x.get("Key")==STATE_KEY
                for k in ("Versions","DeleteMarkers") for x in history.get(k,[])),
                "Historical managed state found; stop and review recovery")
            # Standard Terraform version-4 empty state, independently generated lineage.
            raw=(json.dumps({"version":4,"terraform_version":"1.14.8","serial":0,
                "lineage":str(uuid4()),"outputs":{},"resources":[],"check_results":None},indent=2)+"\n").encode()
            validate_empty_state(raw)
            path.write_bytes(raw);path.chmod(0o600)
            # Conditional put: never overwrite a concurrent/existing state.
            aws.s3("put-object","--key",STATE_KEY,"--body",str(path),
                "--server-side-encryption","AES256","--content-type","application/json","--if-none-match","*")
            path.unlink()
        head=aws.s3("head-object","--key",STATE_KEY)
        require(0<head.get("ContentLength",0)<=65536 and head.get("ServerSideEncryption")=="AES256"
            and head.get("VersionId") not in (None,"","null"),"Unexpected state protection/size")
        data=aws.s3("get-object","--key",STATE_KEY,"--if-match",head["ETag"],str(path))
        require(data.get("VersionId")==head["VersionId"] and data.get("ETag")==head["ETag"],"State changed during read")
        validate_empty_state(path.read_bytes())
    print("GATE09_EMPTY_STATE_VERIFIED; "+("existing state unchanged" if existing else "initial empty state created by human"))
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--confirm-new-empty-state",action="store_true")
    a=p.parse_args()
    try:seed(AWS(*settings()),a.confirm_new_empty_state);return 0
    except Exception as exc:print("STATE SEED STOPPED: "+type(exc).__name__,file=sys.stderr);return 1
if __name__=="__main__":sys.exit(main())
