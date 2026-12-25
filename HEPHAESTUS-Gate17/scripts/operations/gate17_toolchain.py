"""Off-host fixed Linux native Terraform and independent plan inspection."""
import io,json,os,stat,subprocess,selectors,signal,time,zipfile,hashlib,base64
from pathlib import Path
from core.contract_io import digest
from core.catalog import LOCK,MODULE,TF_FILES,descriptor,load_verified,protected
from core.plan_validation import validate_plan,decode
from core.planner_toolchain import check_provider,PROVIDER_REL,file_sha,OUTPUT_MAX
from core.planner_session import validate_empty_state
from core.settings import Settings
from core.policy_gate import scan,scope
from agents.terraform_agent import RenderedConfig
from agents.validation_agent import bind_backend,materialize,verify_tree,write,MAX_PLAN
from schemas.catalog import RenderManifest
from security.gate15 import wire as w
from scripts.operations import gate15_ledger as l

TOOLCHAIN=Path("/opt/heph-executor/toolchain")
TF_SHA="64e4f7b9cec2aaf3ea02b3a3ada27041c9193563a5a0a343ef20ab2486b8e100"
COMMANDS={
    "version":(["version","-json"],15,{0}),
    "init-local":(["init","-backend=false","-input=false","-lockfile=readonly","-no-color"],120,{0}),
    "show":(["show","-json","review.tfplan"],45,{0}),
    "init-backend":(["init","-input=false","-lockfile=readonly","-no-color"],60,{0}),
    "apply":(["apply","-input=false","-no-color","-lock-timeout=0s","-parallelism=1","review.tfplan"],600,{0}),
}
def decrypt(cipher,cert,key):
    raw=l.read_file(cipher,24*1024*1024,private=True)
    l.read_file(cert,8192);l.read_file(key,32768,private=True)
    data=base64.b64decode(b"".join(raw.split()),validate=True)
    w.need(0<len(data)<=MAX_PLAN+65536,"ENCRYPTED_SIZE")
    proc=subprocess.run(["/usr/bin/openssl","cms","-decrypt","-binary","-inform","DER","-recip",str(cert),"-inkey",str(key)],
        input=data,capture_output=True,timeout=20,env={"PATH":"/usr/bin:/bin","LANG":"C","OPENSSL_CONF":"/dev/null"})
    w.need(proc.returncode==0 and 0<len(proc.stdout)<=MAX_PLAN,"DECRYPTION_FAILED")
    return proc.stdout

def verify_install(trust,approval,root=TOOLCHAIN,*,require_root=True):
    root=Path(root)
    for p in (root,*root.parents):protected(p,directory=True,require_root=require_root)
    marker=root/"release.sha256";protected(marker,directory=False,require_root=require_root)
    w.eq(marker.read_bytes(),(trust.toolchain_release_sha256+"\n").encode())
    catalog=load_verified(root/"infra/terraform/catalog",root/"config/gate08.catalog-pin.json",require_root=require_root)
    w.eq(catalog.pin,approval.catalog_pin)
    tf=root/"bin/terraform";mirror=root/"provider-mirror";provider=mirror/PROVIDER_REL
    for p in (tf,provider):
        for k in p.parents:protected(k,directory=True,require_root=require_root)
        protected(p,directory=False,require_root=require_root)
    w.eq(file_sha(tf,120*1024*1024),TF_SHA);w.need(os.access(tf,os.X_OK),"TF_EXECUTABLE")
    check_provider(provider,catalog.bytes_for(LOCK))
    files=[]
    for p in mirror.rglob("*"):
        protected(p,directory=p.is_dir(),require_root=require_root)
        if p.is_file():files.append(p.relative_to(mirror).as_posix())
    w.eq(files,[PROVIDER_REL])
    from core.policy_gate import bundle
    w.eq(bundle(root,require_root=require_root),approval.policy_bundle_sha256)
    return catalog

def reconstruct(review,approval,catalog):
    s=review.metadata.selection;p=s.parameters;q=p.requested
    w.eq(catalog.pin,approval.catalog_pin)
    root={"terraform":{"required_version":"= 1.14.8","required_providers":{"aws":{"source":"hashicorp/aws","version":"= 6.66.0"}},"backend":{"s3":{}}},
      "provider":{"aws":{"region":s.scope.region,"allowed_account_ids":[s.scope.account_id]}},
      "module":{"workload":{"source":"./module","name":q.name,"instance_type":q.instance_type,"ebs_size_gb":q.ebs_size_gb,
        "ami_id":p.ami_id,"subnet_id":p.subnet_id,"security_group_id":p.security_group_id}}}
    files={"main.tf.json":(json.dumps(root,sort_keys=True,indent=2,ensure_ascii=True,allow_nan=False)+"\n").encode("ascii"),
           LOCK:catalog.bytes_for(LOCK),**{"module/"+f:catalog.bytes_for(MODULE+f) for f in TF_FILES}}
    m=RenderManifest(schema_version="1.0",module_selection_sha256=digest(s),files=tuple(descriptor(k,v) for k,v in sorted(files.items())))
    r=RenderedConfig(s,m,tuple(sorted(files.items())))
    w.eq(r.config_sha256,review.metadata.receipt.unbound_config_sha256)
    st=Settings(s.scope.account_id,s.scope.region,"executor",approval.release_sha256)
    b=bind_backend(r,st);w.eq(b.manifest,review.metadata.manifest);w.eq(b.config_sha256,review.metadata.artifact.config_sha256)
    return b

def inspect_archive(raw,bound,review):
    w.need(0<len(raw)<=MAX_PLAN,"PLAN_SIZE");w.eq(w.sha(raw),review.metadata.artifact.plan_sha256)
    # Terraform 1.14.8 saved plan ZIP: exact expected configuration snapshot,
    # no extra modules, variable files, symlinks, traversal or archive bomb.
    f=dict(bound.files)
    expected={"tfconfig/m-/main.tf.json":f["main.tf.json"],
              **{"tfconfig/m-workload/"+n:f["module/"+n] for n in TF_FILES},
              ".terraform.lock.hcl":f[LOCK]}
    names=set(expected)|{"tfplan","tfstate","tfstate-prev","tfconfig/modules.json"}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist()
        w.need(len(infos)==len(names) and {i.filename for i in infos}==names,"PLAN_ZIP_SET")
        w.need(all(not i.is_dir() and (i.external_attr>>16)&0o170000 in (0,stat.S_IFREG) and not i.flag_bits&1 and 0<i.file_size<=MAX_PLAN for i in infos)
            and sum(i.file_size for i in infos)<=32*1024*1024,"PLAN_ZIP_BOUNDS")
        for k,v in expected.items():w.eq(z.read(k),v)
        modules=decode(b'{"modules":'+z.read("tfconfig/modules.json")+b'}')["modules"]
        w.eq(modules,[{"Key":"","Dir":"."},{"Key":"workload","Source":"./module","Dir":"module"}])
        before=validate_empty_state(z.read("tfstate-prev"));after=validate_empty_state(z.read("tfstate"))
        w.eq(before,after)
        return before["lineage"]

def environment(work,region,root=TOOLCHAIN):
    work=Path(work);home=work/"home";tmp=work/"tmp";home.mkdir(mode=0o700);tmp.mkdir(mode=0o700)
    rc=home/"terraform.rc"
    write(rc,('disable_checkpoint = true\nprovider_installation {\n  filesystem_mirror {\n    path = "'+str(root/'provider-mirror')+'"\n    include = ["registry.terraform.io/hashicorp/aws"]\n  }\n}\n').encode())
    return {"PATH":"/usr/bin:/bin","HOME":str(home),"TMPDIR":str(tmp),"LANG":"C.UTF-8","TF_IN_AUTOMATION":"1","CHECKPOINT_DISABLE":"1",
       "TF_CLI_CONFIG_FILE":str(rc),"TF_DATA_DIR":str(work/".terraform"),"TF_WORKSPACE":"default","AWS_CONFIG_FILE":"/dev/null",
       "AWS_SHARED_CREDENTIALS_FILE":"/dev/null","AWS_EC2_METADATA_DISABLED":"true","AWS_IGNORE_CONFIGURED_ENDPOINT_URLS":"true",
       "AWS_STS_REGIONAL_ENDPOINTS":"regional","AWS_REGION":region,"AWS_DEFAULT_REGION":region,"AWS_MAX_ATTEMPTS":"1"}

def run(step,work,env,root=TOOLCHAIN,*,limit=None):
    args,maximum,ok=COMMANDS[step];end=time.monotonic()+min(maximum,limit if limit is not None else maximum)
    w.need(end>time.monotonic(),"DEADLINE")
    p=subprocess.Popen([str(root/"bin/terraform"),*args],cwd=work,env=env,stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True,close_fds=True)
    result={p.stdout:bytearray(),p.stderr:bytearray()}
    try:
        with selectors.DefaultSelector() as sel:
            for f in result:sel.register(f,selectors.EVENT_READ)
            while sel.get_map():
                remain=end-time.monotonic();w.need(remain>0,"TF_TIMEOUT")
                for key,_ in sel.select(remain):
                    b=os.read(key.fileobj.fileno(),65536)
                    if not b:sel.unregister(key.fileobj);continue
                    result[key.fileobj].extend(b);w.need(sum(len(v) for v in result.values())<=OUTPUT_MAX,"TF_OUTPUT_LIMIT")
        w.need(p.wait(timeout=max(.01,end-time.monotonic())) in ok,"TF_FAILURE")
        return bytes(result[p.stdout])
    except BaseException:
        # For apply, nonzero/kill/timeout is ambiguous. No cleanup or retry.
        try:os.killpg(p.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        p.wait(timeout=5);raise
    finally:p.stdout.close();p.stderr.close()

class Work:
    def __init__(self,directory,root,review,approval,trust,raw,*,runner=run):
        self.work=Path(directory);self.root=Path(root);self.review=review;self.approval=approval
        self.trust=trust;self.raw=raw;self.runner=runner;self.env={}
    def prepare(self,*,limit):
        cat=verify_install(self.trust,self.approval,self.root)
        self.bound=reconstruct(self.review,self.approval,cat)
        self.lineage=inspect_archive(self.raw,self.bound,self.review)
        materialize(self.work,self.bound);write(self.work/"review.tfplan",self.raw)
        self.env=environment(self.work,self.approval.target.scope.region,self.root)
        start=time.monotonic()
        def local(step):
            return self.runner(step,self.work,self.env,self.root,limit=limit-(time.monotonic()-start))
        v=decode(local("version"));w.eq(v["terraform_version"],"1.14.8");w.eq(v["platform"],"linux_amd64")
        local("init-local");self.recheck()
        raw=local("show");m=self.review.metadata
        w.eq(w.sha(raw),m.receipt.policy.plan_json_sha256)
        w.eq(validate_plan(raw,m.selection,m.artifact.plan_id),m.summary)
        clean,allow,_,pin,_,_=scan(raw,scope(m.selection),self.work/"tmp",root=self.root)
        w.need(clean and allow,"POLICY_RECHECK_DENIED");w.eq(pin,self.approval.policy_bundle_sha256)
        self.recheck()
    def recheck(self):
        verify_tree(self.work,self.bound)
        w.eq(file_sha(self.work/"review.tfplan",MAX_PLAN),self.review.metadata.artifact.plan_sha256)
    def init_backend(self,creds,limit):
        self.env.update(AWS_ACCESS_KEY_ID=creds["AccessKeyId"],AWS_SECRET_ACCESS_KEY=creds["SecretAccessKey"],AWS_SESSION_TOKEN=creds["SessionToken"])
        self.runner("init-backend",self.work,self.env,self.root,limit=limit);self.recheck()
    def apply(self):
        self.recheck()
        self.runner("apply",self.work,self.env,self.root)
    def clear(self):self.env.clear()
