"""No live AWS or firewall modification: structure, admission and lifecycle checks."""
from datetime import datetime,timezone,timedelta
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch,Mock
from core import session
from core import runtime_credentials as creds
from security.gate13 import firewall as fw, enforcement as e, credentials as c, operator, probe
ROOT=Path(__file__).resolve().parents[2]
A,P=1101,1102
def native():
    obj=[{"metainfo":{"version":"test"}},{"table":{"family":"inet","name":fw.TABLE,"handle":1}},
        {"chain":{"family":"inet","table":fw.TABLE,"name":fw.CHAIN,"type":"filter","hook":"output","prio":-50,"policy":"accept","handle":2}}]
    for i,(rule,label) in enumerate(fw.rules(A,P)):
        obj.append({"rule":{"family":"inet","table":fw.TABLE,"chain":fw.CHAIN,"handle":i+3,"comment":label,
            "expr":[{"match":{"left":{"meta":{"key":"skuid"}},"op":"==","right":A if label.startswith("agent_") else P}},
                    {"counter":{"packets":0,"bytes":0}},{"accept" if " counter accept " in rule else "drop":None}]}})
    return {"nftables":obj}
class FirewallTests(unittest.TestCase):
    def test_default_deny_each_uid(self):
        r=dict((label,rule) for rule,label in fw.rules(A,P))
        self.assertEqual(r["agent_other"],'meta skuid 1101 counter drop comment "agent_other"')
        self.assertEqual(r["proxy_other"],'meta skuid 1102 counter drop comment "proxy_other"')
        self.assertEqual([k for k,v in r.items() if k.startswith("agent_") and " counter accept " in v],["agent_proxy","agent_scan"])
    def test_only_dedicated_table(self):
        t=fw.render(A,P);self.assertIn("hook output priority -50; policy accept",t)
        self.assertNotIn("flush",t);self.assertNotIn("delete",t)
    def test_uid_validation(self):
        for a,p in ((0,P),(A,A),(True,P),(-1,P),(A,2**32)):
            with self.assertRaises(fw.FirewallError):fw.render(a,p)
    def test_proxy_metadata_and_localhost_precede_https(self):
        labels=[label for _,label in fw.rules(A,P)]
        for k in ("proxy_imds4","proxy_imds6","proxy_loopback","proxy_linklocal"):
            self.assertLess(labels.index(k),labels.index("proxy_https"))
    def test_dns_is_limited(self):
        t=fw.render(A,P)
        for ip in fw.DNS:self.assertIn(f"meta skuid {P} ip daddr {ip} udp dport 53 counter accept",t)
        self.assertNotIn(f"meta skuid {A} udp dport 53 counter accept",t)
    def test_counter_and_handle_normalization(self):
        x=native();first,counts=fw.canonical(x,A,P)
        x["nftables"][3]["rule"]["expr"][1]["counter"]={"packets":99,"bytes":100}
        x["nftables"][3]["rule"]["handle"]=999
        second,after=fw.canonical(x,A,P)
        self.assertEqual(first,second);self.assertEqual(after["agent_proxy"],99)
    def test_digest_changes_on_predicate_change(self):
        x=native();a,_=fw.canonical(x,A,P)
        x["nftables"][3]["rule"]["expr"].insert(1,{"match":{"left":{"payload":{"protocol":"tcp","field":"dport"}},"op":"==","right":123}})
        self.assertNotEqual(a,fw.canonical(x,A,P)[0])
    def test_wrong_uid_rejected(self):
        x=native();x["nftables"][3]["rule"]["expr"][0]["match"]["right"]=0
        with self.assertRaises(fw.FirewallError):fw.canonical(x,A,P)
    def test_missing_rule_rejected(self):
        x=native();x["nftables"].pop()
        with self.assertRaises(fw.FirewallError):fw.canonical(x,A,P)
    def test_downstream_rule_change_rejected(self):
        x=native();x["nftables"][-1]["rule"]["expr"][-1]={"accept":None}
        with self.assertRaises(fw.FirewallError):fw.canonical(x,A,P)
    def test_no_counter_no_pass(self):
        with self.assertRaises(fw.FirewallError):fw.deltas({"x":7},{"x":7},{"x":1})
        with self.assertRaises(fw.FirewallError):fw.deltas({"x":7},{"x":5},{})
        self.assertEqual(fw.deltas({"x":7},{"x":9},{"x":1}),{"x":2})
class CredentialTests(unittest.TestCase):
    def valid(self):
        return {"AccessKeyId":"ASIA"+"A"*16,"SecretAccessKey":"A"*40,"Token":"synthetic-not-a-secret",
                "Expiration":(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()}
    def test_valid(self):self.assertEqual(creds.validate(self.valid())["Token"],"synthetic-not-a-secret")
    def test_short_lifetime(self):
        x=self.valid();x["Expiration"]=(datetime.now(timezone.utc)+timedelta(minutes=5)).isoformat()
        with self.assertRaises(ValueError):creds.validate(x)
    def test_no_ambient_provider(self):
        settings=Mock(region="us-east-1")
        fake=Mock();fake.get_credentials.return_value.method="explicit"
        with patch.dict("os.environ",{},clear=True),patch.object(session,"broker_active",return_value=True),patch.object(session,"read_runtime",return_value=self.valid()),patch.object(session.boto3,"Session",return_value=fake) as b,patch.object(session,"client"),patch.object(session,"assert_role_session"):
            self.assertIs(session.session(settings),fake)
            self.assertEqual(b.call_args.kwargs["aws_session_token"],"synthetic-not-a-secret")
    def test_no_fallback_on_missing_stage(self):
        with patch.dict("os.environ",{},clear=True),patch.object(session,"broker_active",return_value=True),patch.object(session,"read_runtime",side_effect=FileNotFoundError),patch.object(session.boto3,"Session") as b:
            with self.assertRaises(FileNotFoundError):session.session(Mock(region="us-east-1"))
            b.assert_not_called()
    def test_stage_stale_file_rejects(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"creds";p.touch()
            with patch.object(c,"CREDENTIAL",p),patch.object(c,"get") as g:
                with self.assertRaises(c.CredentialError):
                    with c.stage(1000,False):pass
                g.assert_not_called()
    def test_probe_does_not_fetch_credentials(self):
        with tempfile.TemporaryDirectory() as d,patch.object(c,"CREDENTIAL",Path(d)/"creds"),patch.object(c,"get") as g:
            with c.stage(1000,False):pass
            g.assert_not_called()
    def test_root_only_imds(self):
        with patch.object(c.os,"geteuid",return_value=1000),patch.object(c,"fetch") as f:
            with self.assertRaises(c.CredentialError):c.get()
            f.assert_not_called()
class LifecycleTests(unittest.TestCase):
    def test_operator_command_boundary(self):
        for a in (["apply"],["approve"],["gate13-check","--skip"],["workflow-resume","--thread","../abc"]):self.assertFalse(operator.valid(a))
        self.assertTrue(operator.valid(["gate13-check"]))
    def test_dedicated_cgroup(self):
        with patch.object(e.os,"geteuid",return_value=0),patch.object(e.Path,"read_text",return_value="0::/user.slice/mock"):
            with self.assertRaisesRegex(e.EnforcementError,"DEDICATED_CGROUP_REQUIRED"):e.unit_context()
    def test_probe_schema_rejects_missing_or_false(self):
        self.assertFalse(e.true_shape({},e.AGENT_KEYS))
        self.assertFalse(e.true_shape({k:1 for k in e.AGENT_KEYS},e.AGENT_KEYS))
        self.assertTrue(e.true_shape({k:True for k in e.AGENT_KEYS},e.AGENT_KEYS))
    def test_admission_loss_before_subprocess(self):
        with tempfile.TemporaryDirectory() as d,patch.object(e,"pidfd_alive",return_value=False),patch.object(e.subprocess,"Popen") as pop:
            with self.assertRaisesRegex(e.EnforcementError,"BOUNDARY_LOST"):
                e.watch(["mock"],env={},child={},guard=Mock(poll=Mock(return_value=None)),proxy_fd=3,reportdir=Path(d),request=b"")
            pop.assert_not_called()
    def test_midrun_loss_kills_process_group(self):
        proc=Mock(pid=123,stdin=Mock(),poll=Mock(return_value=None))
        with tempfile.TemporaryDirectory() as d,patch.object(e,"pidfd_alive",side_effect=[True,False]),patch.object(e.fw,"verify"),patch.object(e.subprocess,"Popen",return_value=proc),patch.object(e.os,"killpg") as kill:
            with self.assertRaisesRegex(e.EnforcementError,"BOUNDARY_LOST"):
                e.watch(["mock"],env={},child={},guard=Mock(poll=Mock(return_value=None)),proxy_fd=3,reportdir=Path(d),request=b"")
            kill.assert_called_once();proc.wait.assert_called_once()
    def test_firewall_drift_blocks_before_spawn(self):
        with tempfile.TemporaryDirectory() as d,patch.object(e,"pidfd_alive",return_value=True),patch.object(e.fw,"verify",side_effect=fw.FirewallError("NFT_POLICY_DRIFT")),patch.object(e.subprocess,"Popen") as pop:
            with self.assertRaises(fw.FirewallError):
                e.watch(["mock"],env={},child={},guard=Mock(poll=Mock(return_value=None)),proxy_fd=3,reportdir=Path(d),request=b"")
            pop.assert_not_called()
    def test_cloud_stage_not_called_when_admission_blocks(self):
        from contextlib import nullcontext
        with patch.object(e,"proxy_identity",return_value=nullcontext(3)),patch.object(e,"admission",side_effect=e.EnforcementError("PROBE")),patch.object(e,"stage") as stage:
            with self.assertRaises(e.EnforcementError):e.execute(["workflow-start"],None,[],[],{}, {},None,None,10)
            stage.assert_not_called()
    def test_service_order(self):
        proxy=(ROOT/"security/pipelock/heph-pipelock.service").read_text()
        cloud=(ROOT/"infra/terraform/modules/runtime/cloud-init.sh.tftpl").read_text()
        self.assertIn("Requires=heph-gate13-firewall.service",proxy)
        self.assertLess(cloud.index("gate13/install.py"),cloud.index("pipelock/install.py"))
        self.assertIn("gate13/operator.py",cloud)
if __name__=="__main__":unittest.main()
