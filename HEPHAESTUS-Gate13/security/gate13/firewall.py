#!/usr/bin/python3
"""Root-owned dedicated nftables table; no global flush, no changes to other UIDs."""
import hashlib
import json
import os
from pathlib import Path
import pwd
import stat
import subprocess
import sys

TABLE="heph_gate13"
CHAIN="egress"
NFT=Path("/usr/sbin/nft")
RUN=Path("/run/heph-gate13")
SNAP=RUN/"firewall.json"
DNS=("127.0.0.53","169.254.169.253","10.40.0.2")
LIMIT=2*1024*1024
class FirewallError(RuntimeError):pass

def ids():
    a=pwd.getpwnam("heph");p=pwd.getpwnam("heph-pipe")
    if min(a.pw_uid,p.pw_uid,a.pw_gid,p.pw_gid)<=0 or a.pw_uid==p.pw_uid or a.pw_gid==p.pw_gid:
        raise FirewallError("UID_SEPARATION")
    return a.pw_uid,p.pw_uid,a.pw_gid

def rules(agent,proxy):
    if type(agent) is not int or type(proxy) is not int or min(agent,proxy)<=0 or max(agent,proxy)>4294967294 or agent==proxy:
        raise FirewallError("UID_SEPARATION")
    out=[]
    def add(uid,expr,action,label):
        out.append((f"meta skuid {uid}"+(" "+expr if expr else "")+f' counter {action} comment "{label}"',label))
    for port,label in ((18888,"agent_proxy"),(19090,"agent_scan")):
        add(agent,f"ip daddr 127.0.0.1 tcp dport {port}","accept",label)
    add(agent,"ip daddr 169.254.169.254","drop","agent_imds4")
    add(agent,"ip6 daddr fd00:ec2::254","drop","agent_imds6")
    add(agent,"udp dport 53","drop","agent_dns_udp")
    add(agent,"tcp dport 53","drop","agent_dns_tcp")
    add(agent,"ip daddr 127.0.0.1 tcp dport 18081","drop","agent_control")
    add(agent,"ip daddr 127.0.0.1 tcp dport 19131","drop","agent_fixture4")
    add(agent,"ip6 daddr ::1 tcp dport 19131","drop","agent_fixture6")
    add(agent,"ip daddr 127.0.0.1 udp dport 19132","drop","agent_fixture_udp")
    add(agent,"","drop","agent_other")
    # Pipelock has narrow listener return traffic and DNS; private VPC endpoint
    # SG and S3 prefix list still enforce actual HTTPS destination reachability.
    for port,label in ((18888,"proxy_return"),(19090,"scan_return")):
        add(proxy,f"ip daddr 127.0.0.1 tcp sport {port} ct state established","accept",label)
    add(proxy,"ip daddr 169.254.169.254","drop","proxy_imds4")
    add(proxy,"ip6 daddr fd00:ec2::254","drop","proxy_imds6")
    for i,addr in enumerate(DNS):
        for proto in ("udp","tcp"):
            add(proxy,f"ip daddr {addr} {proto} dport 53","accept",f"proxy_dns_{i}_{proto}")
    # No localhost initiation or link-local connections except the prior DNS.
    add(proxy,"ip daddr 127.0.0.0/8","drop","proxy_loopback")
    add(proxy,"ip daddr 169.254.0.0/16","drop","proxy_linklocal")
    add(proxy,"meta nfproto ipv4 tcp dport 443","accept","proxy_https")
    add(proxy,"","drop","proxy_other")
    return out

def render(agent,proxy):
    lines=[f"table inet {TABLE} {{",f"  chain {CHAIN} {{","    type filter hook output priority -50; policy accept;"]
    lines.extend("    "+s for s,_ in rules(agent,proxy))
    return "\n".join(lines+["  }","}",""])

def root_path(path,kind,mode=None):
    s=path.lstat()
    if s.st_uid!=0 or s.st_mode&0o022 or not kind(s.st_mode) or (mode is not None and stat.S_IMODE(s.st_mode)!=mode):
        raise FirewallError("UNPROTECTED_FIREWALL_PATH")
    return s

def nft(args,*,data=None):
    root_path(NFT,stat.S_ISREG)
    p=subprocess.run([str(NFT),*args],input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
        env={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LANG":"C"},timeout=8,check=False)
    if p.returncode or len(p.stdout)>LIMIT:
        raise FirewallError("NFT_COMMAND_FAILED")
    return p.stdout

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def canonical(obj,agent,proxy):
    """Only own table, one base chain and exact ordered rule labels.
    Keep every expression (ignore only kernel-assigned handles and counters).
    Root snapshots native serialization after installing reviewed text.
    """
    if not isinstance(obj,dict) or set(obj)!={"nftables"} or not isinstance(obj["nftables"],list):
        raise FirewallError("NFT_SHAPE")
    norm=[];counts={};labels=[];tables=chains=0
    for item in obj["nftables"]:
        if not isinstance(item,dict) or len(item)!=1:raise FirewallError("NFT_SHAPE")
        kind,value=next(iter(item.items()))
        if kind=="metainfo":continue
        if kind not in ("table","chain","rule") or not isinstance(value,dict):raise FirewallError("NFT_UNEXPECTED_OBJECT")
        v=dict(value);v.pop("handle",None)
        if v.get("family")!="inet":raise FirewallError("NFT_FAMILY")
        if kind=="table":
            tables+=1
            if v.get("name")!=TABLE:raise FirewallError("NFT_TABLE")
        else:
            if v.get("table")!=TABLE:raise FirewallError("NFT_TABLE")
        if kind=="chain":
            chains+=1
            if any(v.get(k)!=x for k,x in {"name":CHAIN,"type":"filter","hook":"output","prio":-50,"policy":"accept"}.items()):
                raise FirewallError("NFT_CHAIN")
        if kind=="rule":
            if v.get("chain")!=CHAIN or not isinstance(v.get("expr"),list):raise FirewallError("NFT_RULE")
            label=v.get("comment")
            if not isinstance(label,str) or label in counts:raise FirewallError("NFT_RULE_LABEL")
            labels.append(label)
            es=[];counter=None
            for e in v["expr"]:
                if not isinstance(e,dict) or len(e)!=1:raise FirewallError("NFT_EXPRESSION")
                if "counter" in e:
                    c=e["counter"]
                    if counter is not None or not isinstance(c,dict) or type(c.get("packets")) is not int or c["packets"]<0 or type(c.get("bytes")) is not int or c["bytes"]<0:
                        raise FirewallError("NFT_COUNTER")
                    counter=c["packets"];es.append({"counter":None})
                else:es.append(e)
            if counter is None or not es or es[-1] not in ({"accept":None},{"drop":None}):
                raise FirewallError("NFT_COUNTER_OR_ACTION")
            # Explicit UID predicate and terminal action verified on initial
            # install as well as all subsequent root snapshot checks.
            uid=agent if label.startswith("agent_") else proxy
            if not any(e.get("match",{}).get("left")=={"meta":{"key":"skuid"}} and
                       e["match"].get("op")=="==" and e["match"].get("right")==uid for e in es):
                raise FirewallError("NFT_UID")
            expected=next((s for s,name in rules(agent,proxy) if name==label),None)
            if expected is None or es[-1]!={"accept" if " counter accept " in expected else "drop":None}:
                raise FirewallError("NFT_ACTION")
            counts[label]=counter;v["expr"]=es
        norm.append({kind:v})
    if tables!=1 or chains!=1 or labels!=[name for _,name in rules(agent,proxy)]:raise FirewallError("NFT_ORDER")
    return digest(json.dumps(norm,sort_keys=True,separators=(",",":")).encode()),counts

def live(agent,proxy):
    return canonical(json.loads(nft(["-j","-n","list","table","inet",TABLE])),agent,proxy)

def ensure_run(gid):
    if not RUN.exists():
        RUN.mkdir(mode=0o750);os.chown(RUN,0,gid);RUN.chmod(0o750)
    s=root_path(RUN,stat.S_ISDIR,0o750)
    if s.st_gid!=gid:raise FirewallError("RUN_GROUP")

def install():
    if os.geteuid()!=0:raise FirewallError("ROOT_REQUIRED")
    a,p,g=ids();ensure_run(g)
    # Never adopt arbitrary pre-existing tables. A service restart is allowed
    # only when the kernel table still matches the prior root snapshot.
    listing=json.loads(nft(["-j","list","tables"]))
    exists=any(i.get("table",{}).get("family")=="inet" and i["table"].get("name")==TABLE for i in listing["nftables"])
    if exists:return verify()
    if SNAP.exists() or SNAP.is_symlink():raise FirewallError("MISSING_TABLE_STALE_SNAPSHOT")
    text=render(a,p).encode()
    nft(["-c","-f","-"],data=text)
    nft(["-f","-"],data=text)
    sig,counts=live(a,p)
    record={"agent_uid":a,"proxy_uid":p,"source_sha256":digest(text),"kernel_sha256":sig}
    fd=os.open(SNAP,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"w") as f:json.dump(record,f)
    return counts

def verify():
    if os.geteuid()!=0:raise FirewallError("ROOT_REQUIRED")
    a,p,g=ids();ensure_run(g)
    root_path(SNAP,stat.S_ISREG,0o600)
    prior=json.loads(SNAP.read_text())
    sig,counts=live(a,p)
    expected={"agent_uid":a,"proxy_uid":p,"source_sha256":digest(render(a,p).encode()),"kernel_sha256":sig}
    if prior!=expected:raise FirewallError("NFT_POLICY_DRIFT")
    return counts

def deltas(before,after,required):
    if set(before)!=set(after):raise FirewallError("NFT_COUNTER_SET")
    if any(after[k]<before[k] for k in before):raise FirewallError("NFT_COUNTER_RESET")
    result={k:after[k]-before[k] for k in before}
    if any(result.get(k,0)<v for k,v in required.items()):raise FirewallError("NFT_DENIAL_NOT_OBSERVED")
    return result

if __name__=="__main__":
    try:
        if sys.argv[1:]==["install"]:install()
        elif sys.argv[1:]==["verify"]:verify()
        else:raise FirewallError("BAD_COMMAND")
        print("GATE13_FIREWALL_READY")
    except (FirewallError,OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError):
        print("GATE13_FIREWALL_BLOCKED",file=sys.stderr);sys.exit(2)
