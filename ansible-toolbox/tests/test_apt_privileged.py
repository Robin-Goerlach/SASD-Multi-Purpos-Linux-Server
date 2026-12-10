"""Delegated check-only contract; no real sudo, SSH or package mutation."""
import base64
import contextlib
import copy
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import apt_privileged as privileged, apt_preflight as apt, apt_target as target
from sasd_admin import host_pin, inventory, maintenance_policy, playbookctl, remote

ROOT=Path(__file__).resolve().parents[1]
KEY=base64.b64encode(host_pin.WIRE_PREFIX+b"x"*32).decode("ascii")
CONSTRAINTS={"mount":"/","trigger_max_available_bytes":100,"required_min_available_bytes":200}
OBS={"state":"observed","root_available_bytes":100,"root_filesystem":"ext4",
     "standard_cache":True,"same_root_mount":True,"writable_mount":True,
     "trusted_cache_directory":True,"package_count":2,"package_allocated_bytes":4096,
     "unexpected_entries":0,"partial_inspected":False}
GRANT={"policy_matched":True,"approval_granted":False,"execution_enabled":False,
       "privileges_verified":False,"preconditions_verified":False,"verification_passed":None,
       "constraints":CONSTRAINTS,"_host_key":KEY,"host_key_verified":False}

def report():
    return {"schema_version":1,"helper_version":privileged.HELPER_VERSION,
            "operation":"apt-cache-check","changed":False,"apply_enabled":False,
            "approval_granted":False,"verification_passed":None,"caller_identity_verified":True,
            "caller_account":"ops","helper_sha256":privileged.expected_digest(),
            "status":"planned","exit_code":0,"data":{"decision":"candidate",
            "target_policy_current":True,"account_exists":True,"native_locks_obtained_during_check":True,
            "partial_empty_at_check":True,"observation":dict(OBS),
            "required_min_available_bytes":250,"trigger_max_available_bytes":120}}

class PrivilegedTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/"hosts.yml"
        self.path.write_bytes(inventory.serialize({"hosts":{"lab01":{"ansible_host":"192.0.2.10",
            "ansible_user":"ops"},"outside":{"ansible_user":"ops"}},
            "children":{"sasd_targets":{"hosts":{"lab01":None}}}},{}))

    def test_exact_caller_and_no_apply(self):
        self.assertEqual(target.delegated_identity({"SUDO_USER":"ops","SUDO_UID":"1001"}),("ops",1001))
        for env in ({},{"SUDO_USER":"root","SUDO_UID":"0"},{"SUDO_USER":"ops","SUDO_UID":"01"},
                    {"SUDO_USER":"ops","SUDO_UID":"4294967295"},{"SUDO_USER":"*","SUDO_UID":"1"},
                    {"SUDO_USER":"ops","SUDO_UID":"+1"}):
            with self.assertRaises(target.Blocked):
                target.delegated_identity(env)
        grant={"account":"ops","uid":1001,"not_before_utc":"2026-12-10T00:00:00Z",
               "expires_at_utc":"2026-12-11T00:00:00Z","trigger_max_available_bytes":100,
               "required_min_available_bytes":200}
        raw=json.dumps({"schema_version":1,"grant":grant}).encode()
        passwd=b"root:x:0:0::/root:/bin/sh\nops:x:1001:1001::/home/ops:/bin/sh\n_apt:x:42:0::/:/bin/false\n"
        for caller in (("other",1001),("ops",1002)):
            with patch.object(target,"read_trusted",side_effect=[raw,passwd]), \
                 patch.object(target,"observe",side_effect=AssertionError("not allowed")):
                with self.assertRaisesRegex(target.Blocked,"delegated_account_mismatch"):
                    target.check(datetime(2026,12,10,12,tzinfo=timezone.utc),caller)
        with self.assertRaisesRegex(target.Blocked,"unexpected_helper_location"):
            target.installed_digest()
        module,spec=remote.operation_spec("maintenance.apt-privileged-check")
        self.assertEqual(module,"ansible.builtin.command")
        self.assertEqual(spec["argv"][5:],["/usr/bin/sudo","-n","--",
                         "/usr/local/libexec/sasd/apt-cache-check","--check-delegated"])
        with patch.object(remote,"executable",side_effect=AssertionError("no dispatch")):
            with self.assertRaises(inventory.InventoryError):
                remote.ansible_probe({"user":"ops"},"maintenance.apt-privileged-check",30)

    def test_intersection_and_strict_report(self):
        result=privileged.interpret(json.dumps(report()),{"user":"ops"},CONSTRAINTS)
        self.assertEqual(result["status"],"planned")
        self.assertEqual(result["data"]["effective_constraints"],
            {"mount":"/","trigger_max_available_bytes":100,"required_min_available_bytes":250})
        self.assertTrue(result["data"]["caller_identity_verified"])
        self.assertFalse(result["data"]["apply_enabled"])
        self.assertFalse(result["data"]["approval_granted"])
        modified=report()
        modified["data"]["observation"]["root_available_bytes"]=110
        self.assertEqual(privileged.interpret(json.dumps(modified),{"user":"ops"},CONSTRAINTS)["status"],"not_needed")
        for field,value in (("helper_sha256","a"*64),("caller_account","other"),
                            ("caller_identity_verified",False),("changed",True),
                            ("apply_enabled",True),("approval_granted",True),
                            ("exit_code",True),("status","ok"),("helper_version","0.31.1")):
            modified=report()
            modified[field]=value
            with self.subTest(field=field),self.assertRaises(remote.RemoteError):
                privileged.interpret(json.dumps(modified),{"user":"ops"},CONSTRAINTS)
        for field,value in (("native_locks_obtained_during_check",False),
                            ("partial_empty_at_check",False),("trigger_max_available_bytes",250),
                            ("required_min_available_bytes",True),("decision","not_needed")):
            modified=report()
            modified["data"][field]=value
            with self.subTest(field=field),self.assertRaises(remote.RemoteError):
                privileged.interpret(json.dumps(modified),{"user":"ops"},CONSTRAINTS)

    def call(self,*args):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code=playbookctl.main(["--source-root",str(ROOT),*args,"--format","json"])
        data=json.loads(out.getvalue())
        self.assertEqual(code,data["exit_code"])
        self.assertFalse(data["changed"])
        self.assertFalse(data["execution_enabled"])
        return data

    def test_policy_gate_and_transport(self):
        args=["privileged-precheck",apt.ID,"lab01","-i",str(self.path),"--confirm-privileged-precheck"]
        with patch.object(maintenance_policy,"load",return_value=([],"a"*64)), \
             patch.object(maintenance_policy,"evaluate",side_effect=lambda *a:dict(GRANT)), \
             patch.object(remote,"ansible_probe",return_value={"exit_code":0,"data":{"stdout":json.dumps(report()),"stderr":""}}) as probe:
            result=self.call(*args)
            self.assertEqual(result["status"],"planned",result)
            self.assertTrue(result["data"]["privileged_check_completed"])
            self.assertTrue(result["target_contacted"])
            self.assertFalse(result["data"]["approval_granted"])
            self.assertNotIn(KEY,json.dumps(result))
            self.assertEqual(probe.call_args.args[1],"maintenance.apt-privileged-check")
            self.assertEqual(probe.call_args.kwargs["host_key"],KEY)
            probe.assert_called_once()
            probe.reset_mock()
            self.assertEqual(self.call(*args,"--timeout","0")["exit_code"],3)
            probe.assert_not_called()
        with patch.object(maintenance_policy,"load",side_effect=[([],"a"*64),([],"b"*64)]), \
             patch.object(maintenance_policy,"evaluate",side_effect=lambda *a:dict(GRANT)), \
             patch.object(remote,"ansible_probe",side_effect=AssertionError("no dispatch")):
            result=self.call(*args)
            self.assertEqual(result["exit_code"],3)
            self.assertFalse(result["dispatch_attempted"])
        with patch.object(remote,"ansible_probe",return_value={"exit_code":7,"data":{"stdout":"PRIVATE","stderr":"PRIVATE"}}):
            result=privileged.run({"user":"ops"},CONSTRAINTS,45,host_key=KEY)
            self.assertEqual(result["exit_code"],7)
            self.assertNotIn("PRIVATE",json.dumps(result))
            self.assertFalse(result["data"]["privileged_check_completed"])

if __name__=="__main__":
    unittest.main()
