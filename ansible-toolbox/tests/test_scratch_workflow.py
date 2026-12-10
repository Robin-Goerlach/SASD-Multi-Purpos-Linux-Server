"""Scratch readiness and fixed transport tests, no real SSH or sudo."""
import base64
import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import scratch_workflow as scratch, scratch_target, scratch_bundle
from sasd_admin import apt_postcheck, host_pin, inventory, maintenance_policy, playbookctl, remote

ROOT=Path(__file__).resolve().parents[1]
KEY=base64.b64encode(host_pin.WIRE_PREFIX+b"x"*32).decode("ascii")
LIMITS={"mount":"/","trigger_max_available_bytes":100,"required_min_available_bytes":200}
TARGET_LIMITS={"mount":"/","trigger_max_available_bytes":80,"required_min_available_bytes":250}
GRANT={"policy_matched":True,"constraints":LIMITS,"_host_key":KEY,
       "approval_granted":False,"execution_enabled":False,"host_key_verified":False}

def report():
    return {"schema_version":1,"helper_version":scratch_target.VERSION,"operation":"scratch-check",
            "changed":False,"apply_enabled":False,"approval_granted":False,
            "verification_passed":None,"caller_identity_verified":True,"caller_account":"ops",
            "helper_sha256":hashlib.sha256(scratch_bundle.build()).hexdigest(),
            "status":"planned","exit_code":0,
            "data":{"decision":"candidate","active_count":1,"recent_discard_count":1,
                    "eligible_count":2,"eligible_allocated_bytes":4096,"root_available_bytes":70,
                    "effective_constraints":dict(TARGET_LIMITS),"changed":False,"apply_enabled":False,
                    "approval_granted":False,"verification_passed":None,"caller_identity_verified":False}}

def measure(value,minimum):
    if value is None:
        return {"available_bytes":None,"verification_passed":None,"exit_code":4}
    return {"available_bytes":value,"verification_passed":value>=minimum,
            "exit_code":0 if value>=minimum else 7,"host_key_verified":True,
            "mount":"/","required_min_available_bytes":minimum}

def delegated():
    return scratch.interpret(json.dumps(report()),{"user":"ops"},LIMITS)

class ScratchWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/"hosts.yml"
        self.path.write_bytes(inventory.serialize({"hosts":{"lab01":{"ansible_host":"192.0.2.10",
            "ansible_user":"ops"}},"children":{"sasd_targets":{"hosts":{"lab01":None}}}},{}))

    def test_strict_helper_report(self):
        result=delegated()
        self.assertEqual(result["data"]["effective_constraints"],TARGET_LIMITS)
        self.assertTrue(result["data"]["helper_digest_matched"])
        self.assertFalse(result["data"]["approval_granted"])
        for field,value in (("helper_sha256","a"*64),("caller_account","other"),
                            ("caller_identity_verified",False),("changed",True),
                            ("apply_enabled",True),("exit_code",True),("status","ok")):
            data=report()
            data[field]=value
            with self.subTest(field=field),self.assertRaises(remote.RemoteError):
                scratch.interpret(json.dumps(data),{"user":"ops"},LIMITS)
        for field,value in (("active_count",True),("eligible_count",0),("eligible_count",4095),
                            ("root_available_bytes",81),("eligible_allocated_bytes",0),
                            ("decision","not_needed"),("extra","PRIVATE")):
            data=report()
            data["data"][field]=value
            with self.subTest(field=field),self.assertRaises(remote.RemoteError):
                scratch.interpret(json.dumps(data),{"user":"ops"},LIMITS)
        data=report()
        data["data"]["effective_constraints"]["trigger_max_available_bytes"]=250
        with self.assertRaises(remote.RemoteError):
            scratch.interpret(json.dumps(data),{"user":"ops"},LIMITS)

    def test_fixed_transport_and_failure(self):
        module,spec=remote.operation_spec("maintenance.scratch-privileged-check")
        self.assertEqual(module,"ansible.builtin.command")
        self.assertEqual(spec["argv"][5:],["/usr/bin/sudo","-n","--",
                                          "/usr/local/libexec/sasd/scratch-check","--check-delegated"])
        with patch.object(remote,"executable",side_effect=AssertionError("no dispatch")):
            with self.assertRaises(inventory.InventoryError):
                remote.ansible_probe({},"maintenance.scratch-privileged-check",30)
        with patch.object(remote,"ansible_probe",return_value={"exit_code":7,"data":{"stderr":"PRIVATE"}}):
            result=scratch.privileged({},LIMITS,45,host_key=KEY)
            self.assertEqual(result["exit_code"],7)
            self.assertNotIn("PRIVATE",json.dumps(result))

    def test_combined_readiness(self):
        for first,last,expected,calls in ((70,70,"candidate_only",2),
                                         (101,70,"above_controller_trigger",1),
                                         (70,81,"above_effective_trigger",2),
                                         (70,None,"baseline_unavailable",2)):
            with patch.object(apt_postcheck,"run",side_effect=[measure(first,200),measure(last,250)]) as probe, \
                 patch.object(scratch,"privileged",return_value=delegated()) as helper:
                result=scratch.check({"user":"ops"},LIMITS,120,host_key=KEY,revalidate=lambda:None)
            self.assertEqual(result["data"]["decision"],expected,result)
            self.assertEqual(probe.call_count,calls)
            self.assertEqual(helper.call_count,calls-1)
            self.assertFalse(result["data"]["mutation_attempted"])
            self.assertIsNone(result["data"]["verification_passed"])
        calls=[]
        def revoke():
            calls.append(1)
            if len(calls)>1:
                raise inventory.InventoryError("revoked")
        with patch.object(apt_postcheck,"run",return_value=measure(70,200)), \
             patch.object(scratch,"privileged",side_effect=AssertionError("must not dispatch")):
            result=scratch.check({},LIMITS,120,host_key=KEY,revalidate=revoke)
        self.assertEqual(result["status"],"denied")

    def call(self,*args):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code=playbookctl.main(["--source-root",str(ROOT),*args,"--format","json"])
        result=json.loads(out.getvalue())
        self.assertEqual(code,result["exit_code"])
        self.assertFalse(result["changed"])
        self.assertFalse(result["execution_enabled"])
        return result

    def test_cli_routes_scratch_not_apt(self):
        suffix=[scratch.ID,"lab01","-i",str(self.path)]
        with patch.object(maintenance_policy,"load",return_value=([],"a"*64)), \
             patch.object(maintenance_policy,"evaluate",side_effect=lambda *a:dict(GRANT)), \
             patch.object(scratch,"privileged",return_value=delegated()) as helper, \
             patch.object(apt_postcheck,"run",side_effect=[measure(70,200),measure(70,250)]):
            result=self.call("maintenance-check",*suffix,"--confirm-maintenance-check")
            self.assertEqual(result["data"]["decision"],"candidate_only")
            self.assertTrue(result["target_contacted"])
            self.assertNotIn(KEY,json.dumps(result))
            result=self.call("privileged-precheck",*suffix,"--confirm-privileged-precheck")
            self.assertTrue(result["data"]["privileged_check_completed"])
            self.assertEqual(helper.call_count,2)
            result=self.call("precheck",*suffix,"--confirm-precheck")
            self.assertEqual(result["exit_code"],3)
            self.assertFalse(result["dispatch_attempted"])
            result=self.call("run",*suffix,"--confirm-diagnostic")
            self.assertEqual(result["exit_code"],3)
            self.assertEqual(helper.call_count,2)

if __name__=="__main__":
    unittest.main()
