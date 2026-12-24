"""Root-only admission proof and lifecycle watcher. Synthetic local controls."""
import contextlib
import json
import os
from pathlib import Path
import select
import signal
import socket
import stat
import subprocess
import time
from security.gate13 import firewall as fw
from security.gate13 import probe
from security.gate13.credentials import stage,CredentialError

R=Path("/opt/heph/runtime")
SERVICE="heph-pipelock.service"
UNIT="heph-gate13-run.service"
MAX_INPUT=1024
MAX_OUTPUT=2*1024*1024
AGENT_KEYS={"nonroot","loopback_tcp_denied","ipv6_loopback_denied","control_tcp_denied","metadata_tcp_denied","dns_tcp_denied","dns_udp_attempt","fixture_udp_attempt","catchall_tcp_denied"}
PROXY_KEYS={"nonroot","metadata_tcp_denied","loopback_tcp_denied","ipv6_loopback_denied","fixture_udp_attempt"}
CHILD_KEYS={"nonroot","loopback_tcp_denied"}
REQUIRED_AGENT={"agent_proxy":1,"agent_scan":1,"proxy_return":1,"scan_return":1,
    "agent_fixture4":2,"agent_fixture6":1,"agent_imds4":1,"agent_dns_udp":1,"agent_dns_tcp":1,"agent_control":1,"agent_fixture_udp":1,"agent_other":1}
REQUIRED_PROXY={"proxy_imds4":1,"proxy_loopback":2,"proxy_other":1}
class EnforcementError(RuntimeError):pass

def unit_context():
    if os.geteuid()!=0:raise EnforcementError("ROOT_REQUIRED")
    if Path("/proc/self/cgroup").read_text().strip()!="0::/system.slice/"+UNIT:
        raise EnforcementError("DEDICATED_CGROUP_REQUIRED")
    s=Path("/sys/fs/cgroup/system.slice",UNIT,"cgroup.procs").stat()
    if s.st_uid!=0 or s.st_mode&0o022:raise EnforcementError("CGROUP_NOT_PROTECTED")
    fw.verify()
    from core.runtime_credentials import CREDENTIAL
    if CREDENTIAL.exists() or CREDENTIAL.is_symlink():raise CredentialError("STALE_CREDENTIAL_FILE")

def true_shape(data,keys):
    return isinstance(data,dict) and set(data)==keys and all(v is True for v in data.values())

@contextlib.contextmanager
def fixtures():
    with contextlib.ExitStack() as stack:
        sockets=[]
        for af,addr,port in ((socket.AF_INET,"127.0.0.1",probe.TCP_PORT),(socket.AF_INET6,"::1",probe.TCP_PORT),
                             (socket.AF_INET,"127.0.0.1",probe.CATCHALL_PORT)):
            server=stack.enter_context(socket.socket(af,socket.SOCK_STREAM))
            server.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            if af==socket.AF_INET6:server.setsockopt(socket.IPPROTO_IPV6,socket.IPV6_V6ONLY,1)
            server.bind((addr,port));server.listen(4);server.settimeout(2)
            # Positive same-host root connection. Only TCP handshake.
            with socket.socket(af,socket.SOCK_STREAM) as client:
                client.settimeout(2);client.connect((addr,port))
                conn,_=server.accept();conn.close()
            sockets.append(server)
        udp=stack.enter_context(socket.socket(socket.AF_INET,socket.SOCK_DGRAM))
        udp.bind(("127.0.0.1",probe.UDP_PORT));udp.settimeout(2)
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as client:
            client.sendto(b"synthetic-root-control",("127.0.0.1",probe.UDP_PORT))
        if udp.recv(64)!=b"synthetic-root-control":raise EnforcementError("FIXTURE_BASELINE_FAILED")
        sockets.append(udp)
        yield sockets
        # No connection or datagram should have reached the local sinks.
        if select.select(sockets,[],[],0)[0]:raise EnforcementError("FIXTURE_DELIVERY_OBSERVED")

def pidfd_alive(fd):
    poll=select.poll();poll.register(fd,select.POLLIN|select.POLLHUP|select.POLLERR)
    return not bool(poll.poll(0))
@contextlib.contextmanager
def proxy_identity():
    p=subprocess.run(["/usr/bin/systemctl","show",SERVICE,"-p","MainPID","--value"],
        capture_output=True,timeout=5,check=True,text=True,env={"PATH":"/usr/bin:/bin","LANG":"C"})
    pid=int(p.stdout.strip())
    if pid<=1:raise EnforcementError("PIPELOCK_NOT_RUNNING")
    fd=os.pidfd_open(pid)
    try:
        status=Path(f"/proc/{pid}/status").read_text()
        uid=next(line.split()[1:] for line in status.splitlines() if line.startswith("Uid:"))
        _,proxy,_=fw.ids()
        if [int(v) for v in uid]!=[proxy]*4 or Path(f"/proc/{pid}/exe").resolve(strict=True)!=R/"bin/pipelock" or not pidfd_alive(fd):
            raise EnforcementError("PIPELOCK_IDENTITY")
        yield fd
    finally:os.close(fd)

def admission(run,wrap,base,env,reportdir,guard,fd):
    """The prior Gate 11 probe has passed. Verify actual native counters and
    deny probes BEFORE any credential staging. Root captures results.
    """
    with fixtures():
        a=fw.verify()
        # AgentSH's TCP listener must exist, but its reply traffic is also
        # subject to the same UID policy. Verify LISTEN without testing a
        # handshake that would need a prohibited response.
        port=f"{18081:04X}"
        if not any(line.split()[1]=="0100007F:"+port and line.split()[3]=="0A"
                   for line in Path("/proc/net/tcp").read_text().splitlines()[1:] if len(line.split())>3):
            raise EnforcementError("CONTROL_LISTENER_ABSENT")
        if guard.poll() is not None or not pidfd_alive(fd):raise EnforcementError("BOUNDARY_LOST")
        p=run([*wrap,*base,"heph","gate13-check"],moreenv=env,timeout=65,capture_output=True)
        if p.returncode:raise EnforcementError("WRAPPED_PROBE_FAILED")
        obj=json.loads(p.stdout)
        if (not isinstance(obj,dict) or obj.get("status")!="GATE13_WRAPPED_PROBE_PASS" or
            obj.get("pipelock",{}).get("status")!="GATE12_PROBE_PASS" or
            not true_shape(obj.get("agent"),AGENT_KEYS) or not true_shape(obj.get("descendant"),CHILD_KEYS)):
            raise EnforcementError("WRAPPED_PROBE_CONTRACT")
        b=fw.verify();agent_delta=fw.deltas(a,b,REQUIRED_AGENT)
        # Separate UID probe is deliberately outside the AgentSH wrapper; the
        # host firewall alone must deny its controlled traffic.
        _,uid,_=fw.ids()
        import pwd
        group=pwd.getpwnam("heph-pipe").pw_gid
        result=subprocess.run(["/usr/bin/python3","-I","-B",str(R/"security/gate13/probe.py")],
            user=uid,group=group,extra_groups=[],cwd="/",env={"PATH":"/usr/bin:/bin","LANG":"C.UTF-8"},
            stdin=subprocess.DEVNULL,capture_output=True,timeout=20)
        if result.returncode or not true_shape(json.loads(result.stdout),PROXY_KEYS):
            raise EnforcementError("PROXY_UID_PROBE_FAILED")
        proxy_delta=fw.deltas(b,fw.verify(),REQUIRED_PROXY)
    if guard.poll() is not None or not pidfd_alive(fd):raise EnforcementError("BOUNDARY_LOST")
    record={"status":"GATE13_PROBE_PASS","agent":obj["agent"],"descendant":obj["descendant"],"pipelock":obj["pipelock"],
        "proxy_uid":json.loads(result.stdout),"agent_counter_deltas":{k:agent_delta[k] for k in REQUIRED_AGENT},
        "proxy_counter_deltas":{k:proxy_delta[k] for k in REQUIRED_PROXY},"tls_interception":False,
        "deployment_authorized":False,"approval_granted":False,"scope":"DEDICATED_HOST_PROBED_PATHS"}
    (reportdir/"gate13.json").write_text(json.dumps(record)+"\n")
    return record

def read_input(command):
    import sys
    if command in ("reason","render","plan","workflow-start"):
        data=sys.stdin.buffer.read(MAX_INPUT+1)
        if len(data)>MAX_INPUT:raise EnforcementError("REQUEST_LIMIT")
        return data
    return b""

def watch(args,*,env,child,guard,proxy_fd,reportdir,request):
    # No inherited sockets/terminal or root-owned control descriptors reach
    # the workload. stdin is a new bounded pipe; stdout/stderr go to files.
    out=reportdir/"workflow.stdout";err=reportdir/"workflow.stderr"
    if guard.poll() is not None or not pidfd_alive(proxy_fd):raise EnforcementError("BOUNDARY_LOST")
    fw.verify()
    with out.open("xb") as stdout,err.open("xb") as stderr:
        proc=subprocess.Popen(args,env=env,**child,stdin=subprocess.PIPE,stdout=stdout,stderr=stderr,
            start_new_session=True,close_fds=True)
        try:
            assert proc.stdin is not None
            proc.stdin.write(request);proc.stdin.close()
            deadline=time.monotonic()+540
            while True:
                if guard.poll() is not None or not pidfd_alive(proxy_fd):raise EnforcementError("BOUNDARY_LOST")
                fw.verify()
                if max(os.fstat(stdout.fileno()).st_size,os.fstat(stderr.fileno()).st_size)>MAX_OUTPUT:
                    raise EnforcementError("WORKFLOW_OUTPUT_LIMIT")
                rc=proc.poll()
                if rc is not None:break
                if time.monotonic()>=deadline:raise EnforcementError("WORKFLOW_DEADLINE")
                time.sleep(.5)
            return rc
        finally:
            if proc.poll() is None:
                with contextlib.suppress(ProcessLookupError):os.killpg(proc.pid,signal.SIGKILL)
                proc.wait(timeout=8)
    # Root service cgroup stop is the final cleanup boundary (other sessions).

def execute(argv,run,wrap,base,env,child,reportdir,guard,gid):
    with proxy_identity() as fd:
        record=admission(run,wrap,base,env,reportdir,guard,fd)
        if argv==["gate13-check"]:
            print(json.dumps(record));return 0
        if argv==["gate12-check"]:
            print(json.dumps(record["pipelock"]));return 0
        request=read_input(argv[0])
        if guard.poll() is not None or not pidfd_alive(fd):raise EnforcementError("BOUNDARY_LOST")
        fw.verify()
        with stage(gid,argv[0] not in ("catalog","workflow-status")):
            rc=watch([*wrap,*base,"heph",*argv],env=env,child=child,guard=guard,proxy_fd=fd,
                     reportdir=reportdir,request=request)
        # Forward only bounded protected output from the trusted entry.
        if rc==0:
            import sys
            raw=(reportdir/"workflow.stdout").read_bytes()
            if len(raw)>MAX_OUTPUT:raise EnforcementError("WORKFLOW_OUTPUT_LIMIT")
            sys.stdout.buffer.write(raw);sys.stdout.buffer.flush()
        return rc
