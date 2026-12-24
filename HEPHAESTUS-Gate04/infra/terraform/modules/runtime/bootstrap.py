"""Fixed-purpose S3 bootloader: IMDSv2 + SigV4 + digest verification."""
import hashlib,hmac,json,re,tarfile,tempfile,time,urllib.request
from datetime import datetime,timezone
from pathlib import Path
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise RuntimeError("Unexpected redirect")
OPENER=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
IMDS="http://169.254.169.254"
def request(url,headers=None,method="GET"):
    return OPENER.open(urllib.request.Request(url,headers=headers or {},method=method),timeout=30)
def credentials():
    with request(IMDS+"/latest/api/token",{"X-aws-ec2-metadata-token-ttl-seconds":"120"},"PUT") as r:token=r.read(4096).decode()
    headers={"X-aws-ec2-metadata-token":token}
    with request(IMDS+"/latest/meta-data/iam/security-credentials/",headers) as r:role=r.read(256).decode().strip()
    if role!="heph-dev-runtime":raise RuntimeError("Unexpected instance role")
    with request(IMDS+"/latest/meta-data/iam/security-credentials/"+role,headers) as r:c=json.loads(r.read(16384))
    if c.get("Code")!="Success":raise RuntimeError("IMDS credentials unavailable")
    return c
def signed_headers(host,path,region,account,creds,now):
    stamp=now.strftime("%Y%m%dT%H%M%SZ");day=stamp[:8];payload=hashlib.sha256(b"").hexdigest()
    headers={"host":host,"x-amz-content-sha256":payload,"x-amz-date":stamp,"x-amz-expected-bucket-owner":account,"x-amz-security-token":creds["Token"]}
    names=";".join(sorted(headers));canonical="".join(f"{k}:{headers[k]}\n" for k in sorted(headers))
    req=f"GET\n{path}\n\n{canonical}\n{names}\n{payload}";scope=f"{day}/{region}/s3/aws4_request"
    msg="AWS4-HMAC-SHA256\n"+stamp+"\n"+scope+"\n"+hashlib.sha256(req.encode()).hexdigest()
    key=("AWS4"+creds["SecretAccessKey"]).encode()
    for part in (day,region,"s3","aws4_request"):key=hmac.new(key,part.encode(),hashlib.sha256).digest()
    sig=hmac.new(key,msg.encode(),hashlib.sha256).hexdigest()
    headers["Authorization"]=f"AWS4-HMAC-SHA256 Credential={creds['AccessKeyId']}/{scope}, SignedHeaders={names}, Signature={sig}"
    return headers
def download(config,dest):
    account,region,sha=(config[x] for x in ("account","region","release_sha256"))
    if not re.fullmatch("[0-9]{12}",account) or not re.fullmatch("[a-z]{2}-[a-z]+-[0-9]+",region) or not re.fullmatch("[0-9a-f]{64}",sha):raise RuntimeError("Invalid release config")
    host=f"heph-dev-runtime-{account}-{region}.s3.{region}.amazonaws.com";path=f"/releases/{sha}.tar.gz"
    h=hashlib.sha256();count=0
    with request("https://"+host+path,signed_headers(host,path,region,account,credentials(),datetime.now(timezone.utc))) as r,dest.open("wb") as f:
        while chunk:=r.read(1024*1024):
            count+=len(chunk)
            if count>150*1024*1024:raise RuntimeError("Release too large")
            h.update(chunk);f.write(chunk)
    if h.hexdigest()!=sha:raise RuntimeError("Release digest mismatch")
def extract(archive,dest):
    with tarfile.open(archive,"r:gz") as t:
        total=0;seen=set()
        for x in t.getmembers():
            p=Path(x.name)
            if p.is_absolute() or ".." in p.parts or x.name in seen or not (x.isfile() or x.isdir()):raise RuntimeError("Unsafe archive member")
            seen.add(x.name);total+=x.size
            if total>512*1024*1024:raise RuntimeError("Expanded archive too large")
        t.extractall(dest,filter="data")
    for p in dest.rglob("*"):p.chmod(0o755 if p.is_dir() or p.relative_to(dest).as_posix()=="bin/terraform" else 0o644)
def main():
    cfg=json.loads(Path("/etc/heph/settings.json").read_text())
    target=Path("/opt/heph/runtime");target.parent.mkdir(mode=0o755,parents=True,exist_ok=True)
    if target.exists():raise RuntimeError("Existing release; replace instance instead")
    with tempfile.TemporaryDirectory(dir=target.parent,prefix=".install-") as temp:
        d=Path(temp);release=d/"release.tar.gz";staged=d/"runtime";staged.mkdir(mode=0o755)
        for attempt in range(6):
            try:download(cfg,release);break
            except Exception:
                if attempt==5:raise RuntimeError("Release download or digest verification failed") from None
                time.sleep(10*(attempt+1))
        extract(release,staged)
        if not (staged/"heph.py").is_file() or not (staged/"bin/terraform").is_file():raise RuntimeError("Incomplete release")
        staged.rename(target)
    print("HEPH bootstrap release verified and installed")
if __name__=="__main__":main()
