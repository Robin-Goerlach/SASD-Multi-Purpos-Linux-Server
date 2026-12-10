"""Independent H14 state/HTTP stability fixtures; no real target contacted."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import inventory, remote, service_postcheck as post, service_recovery
from test_service_recovery import state, UNIT, CONSTRAINTS, KEY, native

INVOCATION = "a"*32
TARGET = {"address":"192.0.2.10","user":"ops","port":22}


def healthy(**changes):
    base = {"ActiveState":"active","SubState":"running","MainPID":"42","Result":"success"}
    extra = {"InvocationID":INVOCATION,"ActiveEnterTimestampMonotonic":"100",
             "ExecMainStartTimestampMonotonic":"90"}
    for key,value in changes.items():
        (extra if key in extra else base)[key]=value
    return state(**base)+"\n"+"\n".join(f"{key}={value}" for key,value in extra.items())


def http(status=200, **changes):
    return json.dumps({"exit_code":0,"status":"ok",
                       "data":{"http_status":status,"tls_verified":False,**changes}})


class Clock:
    def __init__(self):
        self.now=100
    def __call__(self):
        return self.now
    def sleep(self, seconds):
        self.now+=seconds


class PostcheckTests(unittest.TestCase):
    def exercise(self, responses, *, timeout=120, revalidate=None, clock=None, sleep=None):
        clock=clock or Clock()
        revalidate=revalidate or Mock()
        with patch.object(remote,"ansible_probe",side_effect=responses) as probe:
            result=post.run(TARGET,CONSTRAINTS,timeout,host_key=KEY,revalidate=revalidate,
                            clock=clock,sleep=sleep or clock.sleep)
        return result,probe,revalidate

    def test_three_pinned_bracketed_rounds_with_elapsed_window(self):
        responses=[native(healthy()),native(http()),native(healthy())]*3
        r,probe,revalidate=self.exercise(responses)
        self.assertEqual(r["exit_code"],0)
        data=r["data"]
        self.assertTrue(data["verification_passed"])
        self.assertTrue(data["state_passed"])
        self.assertTrue(data["functional_passed"])
        self.assertTrue(data["stability_passed"])
        self.assertEqual(data["observed_window_ms"],10000)
        self.assertEqual(data["samples_completed"],3)
        self.assertEqual(revalidate.call_count,19)
        self.assertEqual([x.args[1] for x in probe.call_args_list],
                         [post.STATE_OPERATION,post.FUNCTION_OPERATION,post.STATE_OPERATION]*3)
        self.assertTrue(all(x.args[0]==TARGET and x.kwargs=={"host_key":KEY}
                            for x in probe.call_args_list))
        for key in ("native_start_attempted","repair_attributed","attempt_ledger_changed",
                    "approval_granted","execution_enabled","apply_enabled"):
            self.assertIs(data[key],False)

    def test_non_success_status_and_failed_state(self):
        r,p,_=self.exercise([native(healthy()),native(http(503)),native(healthy())])
        self.assertFalse(r["data"]["functional_passed"])
        self.assertFalse(r["data"]["verification_passed"])
        self.assertEqual(p.call_count,3)
        r,p,_=self.exercise([native(healthy(ActiveState="failed",SubState="failed",MainPID="0",Result="exit-code"))])
        self.assertFalse(r["data"]["state_passed"])
        self.assertEqual(p.call_count,1)
        r,p,_=self.exercise([native(healthy()),native(http()),native(healthy(
            ActiveState="failed",SubState="failed",MainPID="0",Result="exit-code"))])
        self.assertFalse(r["data"]["state_passed"])
        self.assertEqual(p.call_count,3)

    def test_instance_changes_inside_or_between_rounds(self):
        for changes in ({"InvocationID":"b"*32},{"MainPID":"43"},
                        {"ActiveEnterTimestampMonotonic":"101"},
                        {"ExecMainStartTimestampMonotonic":"91"}):
            for responses,count in (([native(healthy()),native(http()),native(healthy(**changes))],3),
                    ([native(healthy()),native(http()),native(healthy()),native(healthy(**changes))],4)):
                with self.subTest(changes=changes,count=count):
                    r,p,_=self.exercise(responses)
                    self.assertFalse(r["data"]["stability_passed"])
                    self.assertFalse(r["data"]["verification_passed"])
                    self.assertEqual(p.call_count,count)

    def test_missing_or_malformed_identity_is_unknown(self):
        for raw in (healthy(InvocationID=""),healthy(InvocationID="0"*32),
                    healthy(InvocationID="invalid"),healthy(ActiveEnterTimestampMonotonic="0"),
                    healthy(ExecMainStartTimestampMonotonic="101"),
                    healthy()+"\nInvocationID="+INVOCATION,
                    healthy().replace("InvocationID="+INVOCATION+"\n",""),
                    healthy(Id="other.service"),healthy()+"\nExecStart=secret"):
            with self.subTest(raw=raw[-100:]):
                r,_,_=self.exercise([native(raw)])
                self.assertIsNone(r["data"]["verification_passed"])
                self.assertNotEqual(r["exit_code"],0)

    def test_transport_timeout_warning_and_bad_http_not_success(self):
        for response,code in ((native("",124),6),(native("",6),6),(native("",1),7),
                              (native(healthy(),stderr="warning"),7)):
            r,_,_=self.exercise([response])
            self.assertEqual(r["exit_code"],code)
            self.assertIsNone(r["data"]["verification_passed"])
        for raw in (http(True),http(200,tls_verified=True),http(200,extra="private"),"{}",
                    '{"exit_code":0,"exit_code":0,"status":"ok","data":{}}'):
            r,p,_=self.exercise([native(healthy()),native(raw)])
            self.assertIsNone(r["data"]["verification_passed"])
            self.assertEqual(p.call_count,2)

    def test_policy_change_and_deadline_and_early_wake(self):
        r,p,_=self.exercise([native(healthy())],revalidate=Mock(
            side_effect=[None,inventory.InventoryError("changed")]))
        self.assertEqual(r["exit_code"],3)
        self.assertIsNone(r["data"]["verification_passed"])
        self.assertEqual(p.call_count,1)
        r,p,_=self.exercise([native(healthy()),native(http()),native(healthy())],sleep=lambda _:None)
        self.assertIsNone(r["data"]["verification_passed"])
        self.assertEqual(p.call_count,3)
        clock=Clock()
        def slow(*args,**kwargs):
            clock.now+=31
            return native(healthy())
        with patch.object(remote,"ansible_probe",side_effect=slow):
            r=post.run(TARGET,CONSTRAINTS,30,host_key=KEY,revalidate=lambda:None,
                       clock=clock,sleep=clock.sleep)
        self.assertEqual(r["exit_code"],6)
        self.assertIsNone(r["data"]["verification_passed"])

    def test_exact_native_operations_and_no_unpinned_or_arbitrary_endpoint(self):
        module,args=remote.operation_spec(post.STATE_OPERATION)
        self.assertEqual(module,"ansible.builtin.command")
        self.assertEqual(args["argv"][-2:],["--",UNIT])
        self.assertIn("show",args["argv"])
        self.assertNotIn("start",args["argv"])
        module,args=remote.operation_spec(post.FUNCTION_OPERATION)
        self.assertEqual(module,"ansible.builtin.command")
        self.assertEqual(args["argv"][-5:],["127.0.0.1","18080","127.0.0.1","/healthz","http"])
        for op in (post.STATE_OPERATION,post.FUNCTION_OPERATION):
            with self.assertRaises(inventory.InventoryError):
                remote.operation_spec(op,unit="nginx.service")
            with patch.object(remote,"executable",side_effect=AssertionError("no dispatch")):
                with self.assertRaises(inventory.InventoryError):
                    remote.ansible_probe(TARGET,op,30)
        with patch.object(remote,"ansible_probe",side_effect=AssertionError("no dispatch")):
            for constraints,timeout in (({"unit":"nginx.service","action":"start-failed"},120),
                                        (CONSTRAINTS,29),(CONSTRAINTS,121)):
                with self.assertRaises(inventory.InventoryError):
                    post.run(TARGET,constraints,timeout,host_key=KEY,revalidate=lambda:None)

    def test_legacy_postcondition_rejects_partial_observation(self):
        with self.assertRaises(remote.RemoteError):
            service_recovery.postcondition(UNIT,{"Id":UNIT,"LoadState":"loaded",
                "ActiveState":"active","SubState":"running","MainPID":42},
                native_completed=True,functional_passed=True)


if __name__=="__main__":
    unittest.main()
