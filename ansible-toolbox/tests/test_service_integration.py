"""H14 readiness, same-call completion and exact fixture tests."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import (apt_target as trust, inventory, remote, service_apply as apply,
                        service_lab_review as lab, service_model as model, service_postcheck as post,
                        service_privileged, service_recovery, service_workflow as workflow)
from test_service_recovery import state, UNIT, CONSTRAINTS, KEY
from test_service_target import GRANT, BASE
from test_service_postcheck import Clock, healthy, http, TARGET

OBS=model.decode(state(),UNIT)
ACTIVE=model.decode(state(ActiveState="active",SubState="running",MainPID="42",Result="success"),UNIT)


def observation(obs=OBS,**extra):
    d=model.assess(obs,CONSTRAINTS)["decision"]
    return {"exit_code":0,"data":{"decision":d,"host_key_verified":True,
                                 "observation":obs,**extra}}


def delegated(obs=OBS,**extra):
    return observation(obs,**{**dict(privileged_check_completed=True,caller_identity_verified=True,
        helper_digest_matched=True,target_policy_current=True,host_lock_obtained=True,
        budget={"eligible":True}),**extra})


class ReadinessTests(unittest.TestCase):
    def run_checks(self, first, second, third, revalidate=None, clock=None):
        with patch.object(service_recovery,"run",side_effect=[first,third]) as ordinary, \
             patch.object(service_privileged,"run",return_value=second) as privileged:
            result=workflow.check(TARGET,CONSTRAINTS,120,host_key=KEY,
                                  revalidate=revalidate or Mock(),clock=clock or Clock())
        return result,ordinary,privileged

    def test_candidate_only_three_stages(self):
        revalidate=Mock()
        r,ordinary,privileged=self.run_checks(observation(),delegated(),observation(),revalidate)
        self.assertEqual(r["data"]["decision"],"candidate_only")
        self.assertEqual(r["exit_code"],0)
        self.assertEqual(revalidate.call_count,6)
        self.assertEqual(ordinary.call_count,2)
        privileged.assert_called_once()
        self.assertTrue(all(call.kwargs=={"host_key":KEY} for call in ordinary.call_args_list))
        for key in ("approval_granted","apply_enabled","execution_enabled","configuration_verified",
                    "dependencies_verified","preconditions_verified","mutation_attempted"):
            self.assertIs(r["data"][key],False)

    def test_healthy_initial_state_does_not_invoke_privilege(self):
        r,ordinary,privileged=self.run_checks(observation(ACTIVE),None,None)
        self.assertEqual(r["data"]["decision"],"not_needed")
        self.assertEqual(ordinary.call_count,1)
        privileged.assert_not_called()

    def test_blocked_or_inconsistent_stages(self):
        cases=[(observation(),delegated(ACTIVE),observation()),
               (observation(),delegated(),observation(ACTIVE)),
               (observation(),delegated(helper_digest_matched=False),observation()),
               (observation(),delegated(budget={"eligible":False}),observation()),
               (observation(),{"exit_code":7,"data":{"decision":"blocked"}},observation()),
               ({"exit_code":6,"data":{"decision":"unknown"}},None,None)]
        for first,second,third in cases:
            r,ordinary,privileged=self.run_checks(first,second,third)
            self.assertNotEqual(r["exit_code"],0)
            self.assertFalse(r["data"]["apply_enabled"])
        r,ordinary,privileged=self.run_checks(observation(),delegated(),observation(),
                    Mock(side_effect=[None,inventory.InventoryError("changed")]))
        self.assertEqual(r["exit_code"],3)
        privileged.assert_not_called()

    def test_shared_deadline(self):
        clock=Clock()
        def slow(*args,**kwargs):
            clock.now+=121
            return observation()
        with patch.object(service_recovery,"run",side_effect=slow), \
             patch.object(service_privileged,"run",side_effect=AssertionError("no second stage")):
            r=workflow.check(TARGET,CONSTRAINTS,120,host_key=KEY,revalidate=lambda:None,clock=clock)
        self.assertEqual(r["exit_code"],6)


class CompletionTests(unittest.TestCase):
    def exercise(self, responses, *, review=None, finish_error=None):
        ledger=Mock()
        ledger.reserve.return_value="a"*32
        if finish_error:
            ledger.finish.side_effect=finish_error
        clock=Clock()
        events=[]
        responses=iter(responses)
        def read(operation,limit):
            self.assertTrue(ledger.reserve.called)
            self.assertEqual(events[0],"dispatch")
            events.append(operation)
            value=next(responses)
            if isinstance(value,Exception):
                raise value
            return value
        def dispatch(unit):
            self.assertEqual(unit,UNIT)
            ledger.reserve.assert_called_once()
            events.append("dispatch")
            return 0
        result=apply.execute_attempt(ledger,GRANT,clock=lambda:BASE,revalidate=lambda:None,
            review=review or (lambda:True),observe=lambda:OBS,dispatch=dispatch,
            post_read=read,post_clock=clock,post_sleep=clock.sleep)
        return result,ledger,events

    def test_fresh_same_call_completion(self):
        r,ledger,events=self.exercise([healthy()]+[healthy(),http(),healthy()]*3)
        self.assertEqual(r["decision"],"condition_verified")
        self.assertIs(r["verification_passed"],True)
        ledger.finish.assert_called_once_with("a"*32,"verified",BASE)
        self.assertEqual(len(events),11)
        self.assertFalse(r["verification"]["repair_attributed"])

    def test_instance_switch_or_http_failure_blocks_reuse(self):
        r,ledger,_=self.exercise([healthy(),healthy(InvocationID="b"*32)])
        self.assertIs(r["verification_passed"],False)
        ledger.finish.assert_called_once_with("a"*32,"failed",BASE)
        r,ledger,_=self.exercise([healthy(),healthy(),http(503),healthy()])
        self.assertEqual(r["decision"],"verification_failed")
        ledger.finish.assert_called_once_with("a"*32,"failed",BASE)

    def test_unavailable_evidence_or_failed_persistence_never_success(self):
        r,ledger,_=self.exercise([healthy(),remote.RemoteError("fixture",6)])
        self.assertIsNone(r["verification_passed"])
        ledger.finish.assert_called_once_with("a"*32,"unknown",BASE)
        r,ledger,_=self.exercise([healthy()]+[healthy(),http(),healthy()]*3,
                                 finish_error=OSError("disk"))
        self.assertIsNone(r["verification_passed"])
        self.assertEqual(r["decision"],"unknown")

    def test_review_revocation_after_samples(self):
        checks=iter([True,True,True,False])
        r,ledger,_=self.exercise([healthy()]+[healthy(),http(),healthy()]*3,
                                 review=lambda:next(checks))
        self.assertIsNone(r["verification_passed"])
        ledger.finish.assert_called_once_with("a"*32,"unknown",BASE)


class LabTests(unittest.TestCase):
    def test_fixture_files_match_embedded_review_bytes(self):
        root=Path(__file__).resolve().parents[1]/"lab"/"h14"
        self.assertEqual((root/"sasd-recovery-lab.service").read_bytes(),lab.UNIT_BYTES)
        self.assertEqual((root/"recovery-lab.py").read_bytes(),lab.PROGRAM_BYTES)
        compile(lab.PROGRAM_BYTES,lab.PROGRAM_PATH,"exec")
        self.assertEqual(json.loads((root/"initial-ledger.json").read_text())["count"],0)
        with patch.object(trust,"read_trusted",side_effect=[lab.UNIT_BYTES,lab.PROGRAM_BYTES]):
            r=lab.check_files()
            self.assertTrue(r["configuration_files_match"])
            self.assertFalse(r["dependencies_verified"])
        with patch.object(trust,"read_trusted",side_effect=[lab.UNIT_BYTES+b"# changed",lab.PROGRAM_BYTES]):
            with self.assertRaises(trust.Blocked):
                lab.check_files()


if __name__=="__main__":
    unittest.main()
