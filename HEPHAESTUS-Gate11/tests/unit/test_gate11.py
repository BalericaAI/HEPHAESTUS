"""Offline gate tests: trusted launch admission, audit correlation and policy contract."""
import importlib.util
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch
from scripts.operations import agentsh_release as release

ROOT=Path(__file__).resolve().parents[2]
S=ROOT/"security/agentsh"
spec=importlib.util.spec_from_file_location("heph_guard",S/"launch.py")
guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard)
P=json.loads((S/"policies/heph-gate11.yaml").read_bytes())
C=json.loads((S/"server.yaml").read_bytes())

class GuardTests(unittest.TestCase):
    def test_admission(self):
        for x in guard.SIMPLE: self.assertTrue(guard.valid_args([x]))
        for x in guard.THREAD:self.assertTrue(guard.valid_args([x,"--thread","wf-"+"a"*32]))
        for x in ([],["apply"],["workflow-approve"],["workflow-resume","--thread","../x"],
                  ["workflow-start","--details"],["plan","-destroy"],["--policy","default"],["gate11-check","--raw"]):
            self.assertFalse(guard.valid_args(x),x)
    def test_capability_fail_closed(self):
        good={"platform":"linux","capabilities":{"landlock":True,"seccomp_user_notify":True,"capabilities_drop":True}}
        self.assertTrue(guard.capable(good))
        for x in good["capabilities"]:
            bad=json.loads(json.dumps(good));bad["capabilities"][x]=False
            self.assertFalse(guard.capable(bad))
        self.assertFalse(guard.capable({"platform":"linux","security_mode":"minimal"}))
    def test_probe_contract(self):
        r={"session_id":"probe-id","checks":dict.fromkeys(guard.PROBE_KEYS,True)}
        self.assertTrue(guard.validate_probe(r))
        r["checks"]["forbidden_read_denied"]=1;self.assertFalse(guard.validate_probe(r))
        r["checks"]["forbidden_read_denied"]=False;self.assertFalse(guard.validate_probe(r))
    def test_audit_same_session_and_real_effective_deny(self):
        base={"session_id":"probe","policy":{"decision":"deny","effective_decision":"deny"}}
        events=[base|{"type":"execve","filename":str(guard.R/"bin/terraform"),"argv":["terraform","apply","-help"]},
                base|{"type":"file_open","source":"seccomp","path":str(guard.B/"forbidden/canary")},
                base|{"type":"unix_socket_op","path":str(guard.G/"control.sock")}]
        self.assertEqual(guard.audit_observed(events,"probe"),{"terraform_args","file","socket"})
        self.assertEqual(guard.audit_observed(events,"wrong"),set())
        events[0]["policy"]={"decision":"deny","effective_decision":"allow"}
        self.assertEqual(guard.audit_observed(events,"probe"),{"file","socket"})
    def test_no_fake_audit_type(self):
        r={"session_id":"probe","policy":{"decision":"deny"},"type":"command_policy",
           "filename":str(guard.R/"bin/terraform"),"argv":["terraform","apply","-help"]}
        self.assertEqual(guard.audit_observed([r],"probe"),set())
    def test_config_strict(self):
        self.assertEqual(C["security"]["mode"],"landlock-only")
        self.assertTrue(C["security"]["strict"]);self.assertFalse(C["sandbox"]["allow_degraded"])
        self.assertEqual(C["sandbox"]["seccomp"]["mode"],"enforce")
        self.assertTrue(C["sandbox"]["seccomp"]["file_monitor"]["enforce_without_fuse"])
        self.assertFalse(C["sandbox"]["seccomp"]["file_monitor"]["write_only_opens"])
        self.assertEqual(C["sandbox"]["seccomp"]["execve"]["on_truncated"],"deny")
        self.assertTrue(C["sandbox"]["wrap_env_policy"]["enabled"])
    def test_no_authorization_or_proxy(self):
        self.assertEqual(C["auth"]["type"],"api_key")
        self.assertFalse(C["approvals"]["enabled"])
        self.assertEqual(C["proxy"]["mode"],"disabled")
        self.assertFalse(C["sandbox"]["network"]["ebpf"]["enabled"])
        self.assertEqual(C["policies"]["allowed"],["heph-gate11"])
    def test_fixed_terraform_command_patterns_match_existing_contract(self):
        from core.planner_toolchain import COMMANDS
        patterns=P["command_rules"][0]["args_patterns"]
        matched=lambda args:any(re.fullmatch(x," ".join(args)) for x in patterns)
        for args,_,_ in COMMANDS.values():self.assertTrue(matched(args),args)
        for x in (["apply","-help"],["destroy"],["init","-upgrade"],["plan","-destroy"],["show","-json","other.tfplan"]):
            self.assertFalse(matched(x),x)
    def test_deny_sensitive_files_before_allow(self):
        self.assertEqual(P["file_rules"][0]["decision"],"deny")
        self.assertIn("/var/lib/heph/gate11/guard/**",P["file_rules"][0]["paths"])
        self.assertEqual(P["file_rules"][-1]["decision"],"deny")
        self.assertEqual(P["command_rules"][-1]["decision"],"deny")
    def test_key_denied_in_input_environment(self):
        self.assertIn("AGENTSH_API_KEY",P["env_policy"]["deny"])
        self.assertNotIn("AWS_*",P["env_policy"]["allow"])
    def test_bad_release_archive(self):
        with tempfile.TemporaryDirectory() as t:
            f=Path(t)/"fake.tar.gz";f.write_bytes(b"untrusted")
            with self.assertRaises(ValueError):release.unpack(f)
    def test_read_audit_reject_symlink(self):
        with tempfile.TemporaryDirectory() as t:
            f=Path(t)/"audit";f.symlink_to("/etc/passwd")
            with self.assertRaises(OSError):guard.read_audit(f,0)
    def test_root_only_launch(self):
        with patch.object(guard.os,"geteuid",return_value=1000):
            with self.assertRaisesRegex(guard.Stop,"OPERATOR_SUDO_REQUIRED"):guard.main(["gate11-check"])
    def test_guard_never_run_for_unapproved_argv(self):
        with patch.object(guard.os,"geteuid",return_value=0),patch.object(guard,"supervise") as s:
            with self.assertRaisesRegex(guard.Stop,"UNAPPROVED_COMMAND"):guard.main(["apply"])
            s.assert_not_called()
if __name__=="__main__":unittest.main()
