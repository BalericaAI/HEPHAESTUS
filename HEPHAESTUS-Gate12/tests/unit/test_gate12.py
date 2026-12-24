"""Gate 12 application contract, fixed routing, policy and fail-closed tests."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock,patch
from core import pipelock_client as client
from security.pipelock.policy import config,hosts
from scripts.operations.pipelock_release import unpack
from integrations.bedrock.reasoning_client import BudgetedReasoner,ReasoningRejected
from integrations.bedrock.client import heartbeat
from core import planner_toolchain
from core.settings import Settings
ROOT=Path(__file__).resolve().parents[2]
S=Settings("111111111111","us-east-1","test-model","a"*64)
TOKEN="a"*64

class Gate12Tests(unittest.TestCase):
    def test_hosts_exact_and_bucket_scope(self):
        allow,private=hosts(S.account,S.region)
        self.assertEqual(len(allow),7)
        self.assertTrue(all("*" not in a for a in allow))
        self.assertSetEqual(set(private),{"ec2.us-east-1.amazonaws.com","sts.us-east-1.amazonaws.com","bedrock-runtime.us-east-1.amazonaws.com"})
        self.assertIn("heph-dev-tfstate-111111111111-us-east-1.s3.us-east-1.amazonaws.com",allow)
        self.assertFalse(any(x.startswith("heph-dev-runtime") for x in allow))
        self.assertNotIn("s3.amazonaws.com",hosts(S.account,"us-west-2")[0])
    def test_invalid_account_region_token(self):
        for args in [("000000000000","us-east-1",TOKEN),("111111111111","cn-north-1",TOKEN),("111111111111","us-east-1","x")]:
            with self.assertRaises(ValueError):config(*args)
    def test_enforced_policy(self):
        c=config(S.account,S.region,TOKEN)
        self.assertEqual(c["mode"],"strict");self.assertTrue(c["enforce"])
        self.assertEqual(c["forward_proxy"]["connect_ports"],[443])
        self.assertTrue(c["forward_proxy"]["sni_require_tls"])
        self.assertFalse(c["tls_interception"]["enabled"])
        self.assertFalse(c["dlp"]["scan_env"])
        self.assertTrue(c["response_scanning"]["enabled"])
        self.assertEqual(c["response_scanning"]["action"],"block")
        self.assertEqual(c["scan_api"]["listen"],"127.0.0.1:19090")
        self.assertEqual(c["scan_api"]["kinds"],{"url":False,"dlp":True,"prompt_injection":True,"tool_call":False})
        self.assertNotIn("dns",c)
    def test_route_is_explicit_not_ambient(self):
        with patch.object(client,"active",return_value=True):
            self.assertEqual(client.proxy_config(),{"proxies":{"https":client.PROXY}})
            self.assertEqual(client.terraform_proxy(),{"HTTPS_PROXY":client.PROXY,"HTTP_PROXY":client.PROXY,"NO_PROXY":""})
        with patch.object(client,"active",return_value=False):
            self.assertEqual(client.proxy_config(),{})
    def test_tf_environment_contains_only_fixed_proxy(self):
        with tempfile.TemporaryDirectory() as d,patch.object(client,"active",return_value=True),patch.dict("os.environ",{"HTTPS_PROXY":"http://evil.invalid:8888"},clear=False):
            env=planner_toolchain.environment(Path(d),S,{"AccessKeyId":"synthetic","SecretAccessKey":"synthetic","SessionToken":"synthetic"})
            self.assertEqual(env["HTTPS_PROXY"],client.PROXY)
            self.assertEqual(env["AWS_EC2_METADATA_DISABLED"],"true")
            self.assertEqual(env["NO_PROXY"],"")
    def response(self,**overrides):
        conn=MagicMock()
        def request(*a,**kw):
            rid=json.loads(kw["body"])["context"]["request_id"]
            body={"status":"completed","kind":"dlp","request_id":rid,"engine_version":"3.9.0","scan_id":"scan-"+"a"*16,"decision":"allow"}
            body.update(overrides)
            conn.getresponse.return_value.status=200
            conn.getresponse.return_value.read.return_value=json.dumps(body).encode()
        conn.request.side_effect=request
        return conn
    def test_correlated_complete_verdict(self):
        with patch.object(client.http.client,"HTTPConnection",return_value=self.response()):
            self.assertEqual(client.evaluate("dlp","safe",token=TOKEN)["decision"],"allow")
    def test_bad_verdicts_fail_closed(self):
        for bad in [{"status":"error"},{"request_id":"wrong"},{"engine_version":"3.8.0"},{"scan_id":"fake"},{"decision":"unknown"},{"errors":[{}]}]:
            with self.subTest(bad=bad),patch.object(client.http.client,"HTTPConnection",return_value=self.response(**bad)):
                with self.assertRaises(client.PipelockRejected):client.evaluate("dlp","safe",token=TOKEN)
    def test_require_rejects_warn_and_deny(self):
        for v in ["warn","deny"]:
            with patch.object(client,"evaluate",return_value={"decision":v}):
                with self.assertRaisesRegex(client.PipelockRejected,"PIPELOCK_CONTENT_BLOCKED"):client.require("dlp","safe")
    def test_injection_incomplete_is_not_allow(self):
        for a in [None,{"checker":"basic","status":"partial"},{"checker":"basic","status":"off"}]:
            with patch.object(client.http.client,"HTTPConnection",return_value=self.response(kind="prompt_injection",assessment=a)):
                with self.assertRaisesRegex(client.PipelockRejected,"PIPELOCK_ASSESSMENT_INCOMPLETE"):client.evaluate("prompt_injection","safe",token=TOKEN)
    def test_unavailable_no_fallback(self):
        with patch.object(client.http.client,"HTTPConnection",side_effect=OSError):
            with self.assertRaisesRegex(client.PipelockRejected,"PIPELOCK_SCAN_UNAVAILABLE"):client.evaluate("dlp","safe",token=TOKEN)
    def test_input_bounded(self):
        for t in ["","x"*65537]:
            with self.assertRaises(client.PipelockRejected):client.evaluate("dlp",t,token=TOKEN)
    def test_pre_model_dlp_and_injection(self):
        with patch.object(client,"active",return_value=True),patch.object(client,"require") as r:
            client.before_model("operator","user")
            self.assertEqual([x.args for x in r.call_args_list],[("dlp","operator\nuser"),("prompt_injection","user")])
    def test_model_not_called_when_scan_denies(self):
        m=MagicMock();r=BudgetedReasoner(m,S.model)
        with patch("integrations.bedrock.reasoning_client.before_model",side_effect=client.PipelockRejected("PIPELOCK_CONTENT_BLOCKED")):
            with self.assertRaises(ReasoningRejected):r.call("intent","system",{})
            m.converse.assert_not_called();self.assertEqual(r.attempts,[])
    def test_post_model_denied_before_contract(self):
        m=MagicMock();m.converse.return_value={"usage":{"inputTokens":2,"outputTokens":2},"stopReason":"end_turn",
             "output":{"message":{"role":"assistant","content":[{"text":"{}"}]}}}
        r=BudgetedReasoner(m,S.model)
        with patch("integrations.bedrock.reasoning_client.after_model",side_effect=client.PipelockRejected("PIPELOCK_CONTENT_BLOCKED")),patch("integrations.bedrock.reasoning_client.parse_contract") as parse:
            with self.assertRaises(ReasoningRejected):r.call("intent","system",{})
            m.converse.assert_called_once();parse.assert_not_called()
    def test_heartbeat_scan(self):
        m=MagicMock()
        with patch("integrations.bedrock.client.before_model",side_effect=client.PipelockRejected("PIPELOCK_CONTENT_BLOCKED")):
            with self.assertRaises(client.PipelockRejected):heartbeat(m,S.model)
            m.converse.assert_not_called()
    def test_token_is_read_only_under_agentsh(self):
        p=json.loads((ROOT/"security/agentsh/policies/heph-gate11.yaml").read_text())
        self.assertIn("/etc/heph/pipelock/**",p["file_rules"][0]["paths"])
        allowed=next(x for x in p["file_rules"] if "/etc/heph/pipelock-scan-token" in x["paths"])
        self.assertEqual(allowed["decision"],"allow");self.assertNotIn("*",allowed["operations"])
        self.assertNotIn("write",allowed["operations"])
    def test_service_nonroot_loopback_and_hardening(self):
        s=(ROOT/"security/pipelock/heph-pipelock.service").read_text()
        for x in ["User=heph-pipe","Group=heph-pipe","ProtectSystem=strict","NoNewPrivileges=yes","IPAddressDeny=169.254.169.254/32"]:
            self.assertIn(x,s)
    def test_bad_release_archive(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"bad.tar";p.write_bytes(b"bad")
            with self.assertRaises(ValueError):unpack(p)
if __name__=="__main__":unittest.main()
