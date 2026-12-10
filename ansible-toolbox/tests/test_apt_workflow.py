"""Composed checks, explicit no-apply gate, and fixture cleanup evidence."""
import base64
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import apt_workflow as workflow, apt_cleanup as cleanup, apt_target as target
from sasd_admin import apt_preflight, apt_privileged, apt_postcheck, host_pin, inventory, remote
from sasd_admin import maintenance_policy, playbookctl

ROOT=Path(__file__).resolve().parents[1]
KEY=base64.b64encode(host_pin.WIRE_PREFIX+b"x"*32).decode("ascii")
LIMITS={"mount":"/","trigger_max_available_bytes":100,"required_min_available_bytes":200}
EFFECTIVE={"mount":"/","trigger_max_available_bytes":80,"required_min_available_bytes":250}
GRANT={"policy_matched":True,"constraints":LIMITS,"_host_key":KEY,
       "approval_granted":False,"execution_enabled":False,"host_key_verified":False}
OBS={"state":"observed","root_available_bytes":70,"root_filesystem":"ext4",
     "standard_cache":True,"same_root_mount":True,"writable_mount":True,
     "trusted_cache_directory":True,"package_count":2,"package_allocated_bytes":4096,
     "unexpected_entries":0,"partial_inspected":False}

def unprivileged(decision="candidate"):
    return {"exit_code":0,"status":"planned" if decision=="candidate" else "not_needed",
            "data":{"decision":decision,"observation":dict(OBS),"host_key_verified":True}}

def privileged(decision="candidate"):
    data={"decision":decision,"observation":dict(OBS),"effective_constraints":dict(EFFECTIVE),
          "privileged_check_completed":True,"helper_digest_matched":True,
          "caller_identity_verified":True,"host_key_verified":True}
    return {"exit_code":0,"status":"planned" if decision=="candidate" else "not_needed","data":data}

def measure(value,minimum=250):
    if value is None:
        return {"available_bytes":None,"verification_passed":None,"exit_code":4}
    return {"available_bytes":value,"verification_passed":value>=minimum,
            "exit_code":0 if value>=minimum else 7,"host_key_verified":True,
            "mount":"/","required_min_available_bytes":minimum}

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory=Path(self.temp.name)
        self.path=self.directory/"hosts.yml"
        self.path.write_bytes(inventory.serialize({"hosts":{"lab01":{"ansible_host":"192.0.2.10",
            "ansible_user":"ops"}},"children":{"sasd_targets":{"hosts":{"lab01":None}}}},{}))

    def test_candidate_and_no_need(self):
        for first,second,baseline,expected,calls in (
                (unprivileged(),privileged(),measure(70),"candidate_only",3),
                (unprivileged("not_needed"),privileged(),measure(70),"above_controller_trigger",1),
                (unprivileged(),privileged(),measure(81),"above_effective_trigger",3),
                (unprivileged(),privileged("not_needed"),measure(70),"observations_changed",3),
                (unprivileged(),privileged(),measure(None),"baseline_unavailable",3)):
            order=[]
            def wrap(name,result):
                def run(host,condition,timeout,*,host_key):
                    self.assertEqual(host_key,KEY)
                    self.assertTrue(1<=timeout<=120)
                    order.append(name)
                    return result
                return run
            with patch.object(apt_preflight,"run",side_effect=wrap("unprivileged",first)), \
                 patch.object(apt_privileged,"run",side_effect=wrap("privileged",second)), \
                 patch.object(apt_postcheck,"run",side_effect=wrap("baseline",baseline)), \
                 patch.object(cleanup,"candidate",side_effect=AssertionError("apply forbidden")):
                result=workflow.check({"user":"ops"},LIMITS,120,host_key=KEY,
                                      revalidate=lambda:order.append("policy"))
            self.assertEqual(result["data"]["decision"],expected,result)
            self.assertFalse(result["data"]["apply_enabled"])
            self.assertFalse(result["data"]["mutation_attempted"])
            self.assertIsNone(result["data"]["verification_passed"])
            self.assertEqual(len([s for s in order if s!="policy"]),calls)
            self.assertEqual(order[::2],["policy"]*(calls+1))

    def test_stop_after_failure_or_policy_change(self):
        with patch.object(apt_preflight,"run",return_value=unprivileged()), \
             patch.object(apt_privileged,"run",side_effect=AssertionError("not allowed")), \
             patch.object(apt_postcheck,"run",side_effect=AssertionError("not allowed")):
            calls=[]
            def revoke():
                calls.append(1)
                if len(calls)>1:
                    raise inventory.InventoryError("revoked")
            result=workflow.check({},LIMITS,120,host_key=KEY,revalidate=revoke)
        self.assertEqual(result["status"],"denied")
        self.assertEqual(set(result["data"]["stages"]),{"unprivileged"})
        with patch.object(apt_preflight,"run",return_value={"exit_code":4,"status":"error","data":{}}), \
             patch.object(apt_privileged,"run",side_effect=AssertionError("not allowed")):
            result=workflow.check({},LIMITS,120,host_key=KEY,revalidate=lambda:None)
        self.assertEqual(result["exit_code"],4)

    def test_cli_combined_no_apply(self):
        args=["--source-root",str(ROOT),"maintenance-check",apt_preflight.ID,"lab01",
              "-i",str(self.path),"--confirm-maintenance-check","--format","json"]
        with patch.object(maintenance_policy,"load",return_value=([],"a"*64)) as policy, \
             patch.object(maintenance_policy,"evaluate",side_effect=lambda *a:dict(GRANT)), \
             patch.object(apt_preflight,"run",return_value=unprivileged()), \
             patch.object(apt_privileged,"run",return_value=privileged()), \
             patch.object(apt_postcheck,"run",return_value=measure(70)), \
             contextlib.redirect_stdout(io.StringIO()) as out:
            code=playbookctl.main(args)
        result=json.loads(out.getvalue())
        self.assertEqual(code,0,result)
        self.assertEqual(result["execution_mode"],"maintenance-readiness")
        self.assertTrue(result["target_contacted"])
        self.assertEqual(result["data"]["decision"],"candidate_only")
        self.assertFalse(result["changed"])
        self.assertFalse(result["execution_enabled"])
        self.assertNotIn(KEY,json.dumps(result))
        self.assertEqual(policy.call_count,6)

    def test_actual_fixture_cleanup_and_separate_completion(self):
        cache=self.directory/"archives"
        cache.mkdir()
        (cache/"lock").write_bytes(b"lock")
        (cache/"partial").mkdir()
        for name in ("a_1_all.deb","b_1_all.deb"):
            (cache/name).write_bytes(b"fixture")
        fd=os.open(cache,os.O_RDONLY|os.O_DIRECTORY)
        try:
            dev=os.fstat(fd).st_dev
            with patch.object(target,"trusted",side_effect=lambda info,mode=None:
                    info.st_uid==os.geteuid() and not info.st_mode&0o022):
                entries=cleanup.plan(fd,dev)
                with patch.object(cleanup,"available",side_effect=[70,70,260,260]):
                    result=cleanup.execute_plan(fd,dev,entries,EFFECTIVE,lambda:None)
            self.assertEqual(result["confirmed_removed_count"],1)
            self.assertTrue((cache/"lock").exists())
            self.assertTrue((cache/"partial").is_dir())
            complete=workflow.completion(result,measure(260),250)
            self.assertEqual(complete["outcome"],"condition_verified")
            self.assertTrue(complete["operation_completed"])
            self.assertTrue(complete["verification_passed"])
            self.assertEqual(workflow.completion(result,measure(100),250)["outcome"],
                             "insufficient_improvement")
            self.assertEqual(workflow.completion(result,measure(None),250)["outcome"],"unknown")
            missing=workflow.completion(None,measure(260),250)
            self.assertEqual(missing["outcome"],"unknown")
            self.assertTrue(missing["independent_condition_met"])
            self.assertIsNone(missing["changed"])
            self.assertIsNone(missing["verification_passed"])
            partial=dict(result,status="unknown",attempted_count=2,after_available_bytes=None,
                         condition_met=None,reason="cleanup_interrupted_or_precondition_failed")
            self.assertEqual(workflow.completion(partial,measure(260),250)["outcome"],"unknown")
            self.assertTrue(workflow.completion(partial,measure(260),250)["changed"])
            for wrong in (dict(result,changed=False),dict(result,condition_met=False),
                          dict(result,confirmed_removed_count=3),dict(result,status=[])):
                with self.assertRaises(remote.RemoteError):
                    workflow.completion(wrong,measure(260),250)
            with self.assertRaises(remote.RemoteError):
                workflow.completion(result,dict(measure(260),host_key_verified=False),250)
        finally:
            os.close(fd)

if __name__=="__main__":
    unittest.main()
