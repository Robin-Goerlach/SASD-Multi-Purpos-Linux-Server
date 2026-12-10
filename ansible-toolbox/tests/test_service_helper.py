"""H14 standalone helper, strict report and disabled dispatch tests."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from unittest.mock import Mock, patch
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import (apt_target as trust, inventory, remote, service_apply as apply,
                        service_bundle as bundle, service_helper as helper,
                        service_model as model, service_privileged as privileged,
                        service_target as target)
from test_service_recovery import state, UNIT, CONSTRAINTS, KEY, native
from test_service_target import GRANT, BASE

OBS = model.decode(state(),UNIT)
ACTIVE = model.decode(state(ActiveState="active",SubState="running",MainPID="12",Result="success"),UNIT)
BUDGET = {"attempts_used":0,"attempts_remaining":2,"cooldown_seconds":300,
          "wait_seconds":0,"eligible":True,"reason":"budget_available"}


def report(observation=OBS,budget=BUDGET):
    d=model.assess(observation,CONSTRAINTS)["decision"]
    decision="blocked" if d=="candidate" and not budget["eligible"] else d
    return {"schema_version":1,"helper_version":helper.VERSION,"operation":"service-recovery-check",
            "changed":False,"apply_enabled":False,"approval_granted":False,
            "verification_passed":None,"caller_identity_verified":True,"caller_account":"ops",
            "helper_sha256":hashlib.sha256(bundle.build()).hexdigest(),
            "status":"planned" if decision=="candidate" else decision,"exit_code":0,
            "data":{"decision":decision,"unit":UNIT,"action":"start-failed",
                    "target_policy_sha256":"a"*64,"observation":dict(observation),
                    "budget":dict(budget),"state_decision":d,"target_policy_current":True,
                    "host_lock_obtained":True,"configuration_verified":False,
                    "dependencies_verified":False}}


class HelperTests(unittest.TestCase):
    def test_bundle_reproducible_stdlib_only_and_reject_apply(self):
        raw=bundle.build()
        self.assertEqual(raw,bundle.build())
        self.assertTrue(raw.startswith(b"#!/usr/bin/python3 -IS\n"))
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            self.assertEqual(set(archive.namelist()),{"__main__.py",*(
                "sasd_admin/"+name for name in bundle.MODULES)})
            self.assertNotIn("sasd_admin/service_apply.py",archive.namelist())
            self.assertNotIn("sasd_admin/remote.py",archive.namelist())
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/"helper"
            path.write_bytes(raw)
            for args in (["--apply"],["--check-delegated",UNIT],[]):
                p=subprocess.run([sys.executable,"-IS",str(path),*args],
                                 capture_output=True,text=True,timeout=10)
                self.assertEqual(p.returncode,3,p.stderr)
                result=json.loads(p.stdout)
                self.assertFalse(result["apply_enabled"])
                self.assertFalse(result["changed"])
        self.assertEqual(helper.show_argv(UNIT)[-2:],["--",UNIT])
        with self.assertRaises(trust.Blocked):
            helper.show_argv("ssh.service")

    def test_helper_checks_policy_lock_budget_without_reservation(self):
        ledger=Mock()
        ledger.inspect.return_value=BUDGET
        events=[]
        @contextmanager
        def lock(unit):
            self.assertEqual(unit,UNIT)
            events.append("enter")
            yield ledger
            events.append("exit")
        def observe(unit):
            self.assertEqual(events,["enter"])
            return OBS
        with patch.object(target,"read_clock",return_value=BASE), \
             patch.object(target,"load_local_grant",return_value=(GRANT,"a"*64)), \
             patch.object(target,"revalidate_grant",return_value=GRANT) as recheck, \
             patch.object(target,"locked_ledger",side_effect=lock), \
             patch.object(helper,"bounded_show",side_effect=observe):
            result=helper.check(("ops",1001))
            self.assertEqual(result["decision"],"candidate")
            self.assertFalse(result["configuration_verified"])
            self.assertEqual(recheck.call_count,2)
            ledger.inspect.assert_called_once_with(GRANT,BASE)
            ledger.reserve.assert_not_called()
            ledger.finish.assert_not_called()
            self.assertEqual(events,["enter","exit"])

    def test_budget_and_state_decisions(self):
        blocked={**BUDGET,"attempts_used":1,"attempts_remaining":1,
                 "wait_seconds":1,"eligible":False,"reason":"cooldown_active"}
        for observation,budget,expected in ((OBS,BUDGET,"candidate"),(ACTIVE,BUDGET,"not_needed"),
                                            (OBS,blocked,"blocked"),(ACTIVE,blocked,"not_needed")):
            r=privileged.interpret(json.dumps(report(observation,budget)),{"user":"ops"},CONSTRAINTS)
            self.assertEqual(r["data"]["decision"],expected)
            self.assertEqual(r["exit_code"],7 if expected=="blocked" else 0)
            self.assertFalse(r["data"]["approval_granted"])
            self.assertIsNone(r["data"]["verification_passed"])

    def test_forged_inconsistent_and_stale_reports(self):
        for key,value in (("schema_version",True),("helper_sha256","b"*64),
                          ("caller_account","root"),("caller_identity_verified",False),
                          ("apply_enabled",True),("exit_code",False),("status","ok")):
            with self.subTest(key=key),self.assertRaises(remote.RemoteError):
                privileged.interpret(json.dumps({**report(),key:value}),{"user":"ops"},CONSTRAINTS)
        for key,value in (("unit","nginx.service"),("action","restart"),
                          ("target_policy_current",False),("configuration_verified",True),
                          ("state_decision","not_needed"),("host_lock_obtained",False),
                          ("observation",{**OBS,"MainPID":False}),
                          ("budget",{**BUDGET,"eligible":False}),
                          ("budget",{**BUDGET,"attempts_remaining":4}),
                          ("budget",{**BUDGET,"reason":"cooldown_active"})):
            r=report()
            r["data"][key]=value
            with self.subTest(key=key),self.assertRaises(remote.RemoteError):
                privileged.interpret(json.dumps(r),{"user":"ops"},CONSTRAINTS)
        with self.assertRaises(remote.RemoteError):
            privileged.interpret('{"schema_version":1,"schema_version":1}',{"user":"ops"},CONSTRAINTS)

    def test_fixed_pinned_delegation_and_native_errors(self):
        module,args=remote.operation_spec(helper.OPERATION)
        self.assertEqual(module,"ansible.builtin.command")
        self.assertEqual(args["argv"][-5:],["/usr/bin/sudo","-n","--",helper.INSTALLED,"--check-delegated"])
        with self.assertRaises(inventory.InventoryError):
            remote.operation_spec(helper.OPERATION,unit=UNIT)
        with patch.object(remote,"executable",side_effect=AssertionError("no dispatch")):
            with self.assertRaises(inventory.InventoryError):
                remote.ansible_probe({},helper.OPERATION,30)
        with patch.object(remote,"ansible_probe",return_value=native(json.dumps(report()))) as probe:
            r=privileged.run({"user":"ops"},CONSTRAINTS,30,host_key=KEY)
            self.assertTrue(r["data"]["helper_digest_matched"])
            probe.assert_called_once_with({"user":"ops"},helper.OPERATION,30,host_key=KEY)
        for outcome,expected in ((native("",124),6),(native("",6),6),
                                 (native("",1),7),(native(json.dumps(report()),stderr="warning"),7)):
            with patch.object(remote,"ansible_probe",return_value=outcome):
                self.assertEqual(privileged.run({},CONSTRAINTS,30,host_key=KEY)["exit_code"],expected)


class AttemptTests(unittest.TestCase):
    def test_native_start_is_unreleased(self):
        with patch.object(subprocess,"run",side_effect=AssertionError("no systemd")):
            with self.assertRaisesRegex(trust.Blocked,"apply_not_released"):
                apply.native_start(UNIT)

    def exercise(self, observations=(OBS,OBS), review=True, rc=0, reserve_error=None):
        ledger=Mock()
        ledger.reserve.return_value="a"*32
        if reserve_error:
            ledger.reserve.side_effect=reserve_error
        events=[]
        def dispatch(unit):
            ledger.reserve.assert_called_once()
            self.assertEqual(unit,UNIT)
            events.append("dispatch")
            if isinstance(rc,Exception):
                raise rc
            return rc
        result=apply.execute_attempt(ledger,GRANT,clock=lambda:BASE,
            revalidate=lambda:events.append("policy"),review=lambda:review,
            observe=Mock(side_effect=observations),dispatch=dispatch)
        return result,ledger,events

    def test_order_and_success_is_not_verification(self):
        result,ledger,events=self.exercise()
        self.assertEqual(events,["policy","policy","policy","dispatch"])
        self.assertTrue(result["attempt_reserved"])
        self.assertTrue(result["dispatch_attempted"])
        self.assertTrue(result["native_completed"])
        self.assertIsNone(result["changed"])
        self.assertIsNone(result["verification_passed"])
        self.assertEqual(result["decision"],"awaiting_independent_verification")
        ledger.finish.assert_not_called()

    def test_no_dispatch_for_unsafe_changed_or_unreserved_state(self):
        for kwargs in ({"review":False},{"observations":(ACTIVE,)},
                       {"observations":(OBS,ACTIVE)},{"reserve_error":OSError("disk")}):
            result,ledger,events=self.exercise(**kwargs)
            self.assertNotIn("dispatch",events)
            self.assertFalse(result["dispatch_attempted"])
            if kwargs.get("observations")== (OBS,ACTIVE):
                ledger.finish.assert_called_once_with("a"*32,"unknown",BASE)

    def test_native_failure_or_unknown_consumes_reservation(self):
        for rc,expected in ((1,"failed"),(TimeoutError(),"unknown"),(False,"unknown")):
            result,ledger,events=self.exercise(rc=rc)
            self.assertTrue(result["dispatch_attempted"])
            ledger.finish.assert_called_once_with("a"*32,expected,BASE)
            self.assertIsNone(result["verification_passed"])


if __name__=="__main__":
    unittest.main()
