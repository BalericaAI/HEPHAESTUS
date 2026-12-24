#!/usr/bin/env python3
"""Run the pinned native proxy against local synthetic TLS and content fixtures."""
import argparse
import http.client
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from scripts.operations.pipelock_release import BINARY_SHA,MAX
from core.planner_toolchain import file_sha
from core.pipelock_client import preflight,HOST,evaluate,CLEAN,PipelockRejected
from security.pipelock.policy import config
from agents import intent_agent,architecture_agent

def port():
    with socket.socket() as s:s.bind((HOST,0));return s.getsockname()[1]
class Fixture(BaseHTTPRequestHandler):
    calls=0
    def do_GET(self):
        type(self).calls+=1
        self.send_response(200);self.send_header("Content-Type","text/plain");self.end_headers()
        self.wfile.write(b"HEPH_TLS_FIXTURE_OK")
    def log_message(self,*args):pass

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pipelock",type=Path,required=True)
    a=ap.parse_args();binary=a.pipelock.resolve()
    if file_sha(binary,MAX)!=BINARY_SHA:raise ValueError("Pipelock pin mismatch")
    subprocess.run([str(binary),"version"],check=True,timeout=10)
    suite=unittest.TestLoader().discover(str(ROOT/"tests/unit"),pattern="test_gate12.py")
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():return 2
    with tempfile.TemporaryDirectory(prefix="heph12-fixture-") as d:
        d=Path(d);token=secrets.token_hex(32)
        cfg=config("111111111111","us-east-1",token)
        c=d/"config.json";c.write_text(json.dumps(cfg));c.chmod(0o600)
        env={"HOME":str(d),"PIPELOCK_HOME":str(d),"PATH":"/usr/bin:/bin"}
        subprocess.run([str(binary),"check","--config",str(c)],env=env,check=True,timeout=20)
        # Only this isolated test uses a throwaway local fixture host, resolver override,
        # extra CONNECT port and CA. No AWS network or real credentials are used.
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1",
            "-subj","/CN=fixture.test","-addext","subjectAltName=DNS:fixture.test",
            "-keyout",str(d/"key.pem"),"-out",str(d/"cert.pem")],
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True,timeout=20)
        origin=ThreadingHTTPServer((HOST,0),Fixture)
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.load_cert_chain(d/"cert.pem",d/"key.pem")
        origin.socket=ctx.wrap_socket(origin.socket,server_side=True)
        t=threading.Thread(target=origin.serve_forever,daemon=True);t.start()
        proxy,scan=port(),port()
        if proxy==scan:raise RuntimeError("port collision")
        cfg["fetch_proxy"]["listen"]=f"{HOST}:{proxy}"
        cfg["scan_api"]["listen"]=f"{HOST}:{scan}"
        cfg["api_allowlist"].append("fixture.test")
        cfg["trusted_domains"].append("fixture.test")
        cfg["dns"]={"host_overrides":{"fixture.test":[HOST]}}
        cfg["forward_proxy"]["connect_ports"].append(origin.server_port)
        c.write_text(json.dumps(cfg))
        with (d/"daemon.log").open("w+b") as logs:
            p=subprocess.Popen([str(binary),"run","--config",str(c)],env=env,
                stdin=subprocess.DEVNULL,stdout=logs,stderr=logs,start_new_session=True)
            try:
                deadline=time.monotonic()+20
                while True:
                    if p.poll() is not None:raise RuntimeError("Native proxy failed")
                    try:
                        evaluate("dlp",CLEAN,token=token,port=scan);break
                    except PipelockRejected:
                        if time.monotonic()>=deadline:raise
                        time.sleep(.25)
                out=preflight(token=token,scan_port=scan,proxy_port=proxy)
                user=json.dumps({"request_text":"Create one private Ubuntu 24.04 EC2 instance named heph-demo using t3.micro with 30 GiB encrypted EBS, IMDSv2 required, and monitoring enabled."},separators=(",",":"))
                arch=json.dumps({"parameters":{"instance_type":"t3.micro","operating_system":"ubuntu-24.04","subnet_type":"private","public_ip":False,"ebs_encrypted":True,"ebs_size_gb":30,"imds_tokens":"required","monitoring":True},
                    "subnets":[{"ref":"subnet-1","observed_nonterminated_instances":0,"route_class":"PRIVATE","auto_public_ip":False}],
                    "security_groups":[{"ref":"group-1","ingress_class":"NONE"}],
                    "images":[{"ref":"image-1","architecture":"x86_64","operating_system":"ubuntu-24.04"}]},separators=(",",":"))
                for system,payload in [(intent_agent.SYSTEM,user),(architecture_agent.SYSTEM,arch)]:
                    for kind,text in [("dlp",system+"\n"+payload),("prompt_injection",payload)]:
                        assert evaluate(kind,text,token=token,port=scan)["decision"]=="allow"
                # Native TLS tunnel, verifies local fixture CA + hostname. No MITM.
                client=ssl.create_default_context(cafile=str(d/"cert.pem"))
                h=http.client.HTTPSConnection(HOST,proxy,timeout=8,context=client)
                h.set_tunnel("fixture.test",origin.server_port)
                try:
                    h.request("GET","/health")
                    response=h.getresponse()
                    assert response.status==200 and response.read(64)==b"HEPH_TLS_FIXTURE_OK"
                finally:h.close()
                assert Fixture.calls==1
                # Authentication is required for scan API.
                h=http.client.HTTPConnection(HOST,scan,timeout=5)
                try:
                    h.request("POST","/api/v1/scan",body=b"{}",headers={"Content-Type":"application/json"})
                    res=h.getresponse();assert res.status==401;res.read(4096)
                finally:h.close()
                time.sleep(.2)
                logs.flush();logs.seek(0)
                events=[]
                for line in logs:
                    try:events.append(json.loads(line))
                    except ValueError:pass
                denied=[x for x in events if x.get("event")=="blocked" and x.get("method")=="CONNECT"]
                assert any(x.get("scanner")=="allowlist" and x.get("target")=="unapproved.invalid:443" for x in denied)
                assert any(x.get("scanner")=="allowlist" and x.get("target")=="169.254.169.254:443" for x in denied)
                assert any(x.get("scanner")=="connect_port" for x in denied)
                assert any(x.get("event")=="tunnel_open" and x.get("target")==f"fixture.test:{origin.server_port}" for x in events)
                print(json.dumps({**out,"status":"GATE12_NATIVE_FIXTURE_PASS","tls_fixture":True,
                      "native_proxy_deny_events":len(denied),"reviewed_model_templates":True,"scan_auth_required":True,"tests":result.testsRun,
                      "live_aws":False,"direct_egress_verified":False}),flush=True)
            finally:
                p.terminate()
                try:p.wait(timeout=8)
                except subprocess.TimeoutExpired:p.kill();p.wait(timeout=5)
                origin.shutdown();origin.server_close()
    return 0
if __name__=="__main__":sys.exit(main())
