"""Fixed Linux Terraform toolchain, provider archive pin and bounded process runner."""
import hashlib
import json
import os
from pathlib import Path
import selectors
import signal
import stat
import subprocess
import time
from core.contract_io import ContractRejected
from core.catalog import protected,LOCK

TF=Path("/opt/heph/runtime/bin/terraform")
MIRROR=Path("/opt/heph/runtime/provider-mirror")
PROVIDER_NAME="terraform-provider-aws_6.66.0_linux_amd64.zip"
PROVIDER_REL="registry.terraform.io/hashicorp/aws/"+PROVIDER_NAME
PROVIDER_SHA="156fe7164a3d26ef6b35734c43e99fb198df90575ed897d1182b8e930b8cd523"
PROVIDER_MAX=320*1024*1024
RELEASE_MAX=400*1024*1024
OUTPUT_MAX=16*1024*1024
CLI_RC=Path("/opt/heph/runtime/config/gate09.terraform.rc")
CLI_BYTES=b'''disable_checkpoint = true
provider_installation {
  filesystem_mirror {
    path = "/opt/heph/runtime/provider-mirror"
    include = ["registry.terraform.io/hashicorp/aws"]
  }
}
'''
COMMANDS={
    "version":(["version","-json"],15,{0}),
    "init":(["init","-input=false","-lockfile=readonly","-no-color"],120,{0}),
    "validate":(["validate","-json"],60,{0}),
    "plan":(["plan","-input=false","-no-color","-detailed-exitcode",
             "-lock-timeout=10s","-out=review.tfplan"],120,{2}),
    "show":(["show","-json","review.tfplan"],45,{0}),
}
def file_sha(path,maximum):
    s=path.lstat()
    if not stat.S_ISREG(s.st_mode) or not 0<s.st_size<=maximum:raise ContractRejected("FILE_SIZE_OR_KIND")
    h=hashlib.sha256();n=0
    with path.open("rb") as f:
        while b:=f.read(1024*1024):
            n+=len(b)
            if n>maximum:raise ContractRejected("FILE_SIZE_OR_KIND")
            h.update(b)
    if n!=s.st_size:raise ContractRejected("FILE_SIZE_OR_KIND")
    return h.hexdigest()

def check_provider(path,lock):
    if ('"zh:'+PROVIDER_SHA+'"').encode() not in lock or file_sha(Path(path),PROVIDER_MAX)!=PROVIDER_SHA:
        raise ContractRejected("PROVIDER_HASH_MISMATCH")

def verify_toolchain(catalog):
    for p in (TF,CLI_RC,MIRROR/PROVIDER_REL):
        for ancestor in p.parents:protected(ancestor,directory=True,require_root=True)
        protected(p,directory=False,require_root=True)
    if CLI_RC.read_bytes()!=CLI_BYTES or not os.access(TF,os.X_OK):
        raise ContractRejected("TOOLCHAIN_CONFIGURATION_MISMATCH")
    check_provider(MIRROR/PROVIDER_REL,catalog.bytes_for(LOCK))
    # Only the reviewed packed provider may be discoverable.
    files=[]
    for p in MIRROR.rglob("*"):
        if p.is_symlink():raise ContractRejected("PROVIDER_MIRROR_MISMATCH")
        if p.is_file():files.append(p.relative_to(MIRROR).as_posix())
        elif not p.is_dir():raise ContractRejected("PROVIDER_MIRROR_MISMATCH")
        protected(p,directory=p.is_dir(),require_root=True)
    if files!=[PROVIDER_REL]:raise ContractRejected("PROVIDER_MIRROR_MISMATCH")

def environment(work,settings,credentials):
    # No inherited TF_VARs, TF_CLI_ARGS, cache, proxies, profiles, token helpers,
    # endpoint overrides or runtime credentials. AWS temporary planner only.
    work=Path(work)
    home=work/"home";tmp=work/"tmp"
    home.mkdir(mode=0o700);tmp.mkdir(mode=0o700)
    return {"PATH":"/usr/bin:/bin","HOME":str(home),"TMPDIR":str(tmp),
        "LANG":"C.UTF-8","TF_IN_AUTOMATION":"1","CHECKPOINT_DISABLE":"1",
        "TF_CLI_CONFIG_FILE":str(CLI_RC),"TF_DATA_DIR":str(work/".terraform"),
        "TF_WORKSPACE":"default","AWS_CONFIG_FILE":"/dev/null","AWS_SHARED_CREDENTIALS_FILE":"/dev/null",
        "AWS_EC2_METADATA_DISABLED":"true","AWS_IGNORE_CONFIGURED_ENDPOINT_URLS":"true",
        "AWS_STS_REGIONAL_ENDPOINTS":"regional","AWS_REGION":settings.region,
        "AWS_DEFAULT_REGION":settings.region,"AWS_MAX_ATTEMPTS":"1",
        "AWS_ACCESS_KEY_ID":credentials["AccessKeyId"],"AWS_SECRET_ACCESS_KEY":credentials["SecretAccessKey"],
        "AWS_SESSION_TOKEN":credentials["SessionToken"]}

def run(step,work,env,*,deadline=None):
    if step not in COMMANDS:raise ContractRejected("UNAPPROVED_TERRAFORM_COMMAND")
    args,limit,ok=COMMANDS[step]
    end=min(time.monotonic()+limit,deadline) if deadline is not None else time.monotonic()+limit
    if end<=time.monotonic():raise ContractRejected("PLANNER_DEADLINE")
    p=subprocess.Popen([str(TF),*args],cwd=work,env=env,stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
    result={p.stdout:bytearray(),p.stderr:bytearray()}
    try:
        with selectors.DefaultSelector() as sel:
            for f in result:sel.register(f,selectors.EVENT_READ)
            while sel.get_map():
                remain=end-time.monotonic()
                if remain<=0:raise ContractRejected("TERRAFORM_TIMEOUT")
                for key,_ in sel.select(remain):
                    b=os.read(key.fileobj.fileno(),65536)
                    if not b:sel.unregister(key.fileobj);continue
                    result[key.fileobj].extend(b)
                    if sum(len(x) for x in result.values())>OUTPUT_MAX:
                        raise ContractRejected("TERRAFORM_OUTPUT_LIMIT")
            rc=p.wait(timeout=max(.01,end-time.monotonic()))
        if rc not in ok:
            # Never print raw stdout/stderr (can contain state, plan or secrets).
            raise ContractRejected("TERRAFORM_"+step.upper()+"_FAILED")
        return bytes(result[p.stdout])
    except BaseException:
        try:os.killpg(p.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        p.wait(timeout=5)
        raise
    finally:p.stdout.close();p.stderr.close()
