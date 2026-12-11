"""Internal selected manager and dependency review; no live manager calls."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import apt_target as trust, service_activation_review as review
from sasd_admin import service_native_review as native, service_graph as graph
from sasd_admin import service_activation_target as target, service_activation_bundle as bundle
from test_service_activation import observation
from test_service_activation_target import CALLER,NOW,check
from test_service_native_review import report,dep
from test_service_graph import raw as graph_raw

UNIT=review.UNIT
CONFIG=report()
VALUES=native.parse(CONFIG,native.PROPERTIES)
ROOT=graph_raw(UNIT,"inactive",**{k:VALUES[k] for k in graph.RELATIONS if k in VALUES})
ROWS={UNIT:ROOT,"sysinit.target":graph_raw("sysinit.target"),
      "system.slice":graph_raw("system.slice"),"shutdown.target":graph_raw("shutdown.target","inactive")}


class ReviewTests(unittest.TestCase):
    def exercise(self,*,rows=None,conditions=None,states=None,configs=None,jobs=None,
                 intents=None,disks=None,clock=lambda:100):
        rows=ROWS if rows is None else rows
        conditions=iter(["a(sbbsi) 0\n"]*4 if conditions is None else conditions)
        states=iter([observation()]*2 if states is None else states)
        configs=iter([CONFIG]*2 if configs is None else configs)
        jobs=iter([""]*2 if jobs is None else jobs)
        seen=[]
        def read(argv,limit):
            self.assertTrue(1<=limit<=8)
            seen.append(argv)
            if argv==native.jobs_argv():
                return next(jobs)
            if argv==review.state_argv():
                return next(states)
            if argv==native.show_argv(UNIT,native.PROPERTIES):
                return next(configs)
            if argv[0]==review.BUSCTL:
                self.assertIn(argv, [review.condition_argv(k) for k in review.ARRAYS])
                return next(conditions)
            if argv[-2]== "--" and argv[-3]=="--property="+",".join(graph.PROPERTIES):
                return rows[argv[-1]]
            if argv[-2]=="--" and argv[-3]=="--property=Id,LoadState,ActiveState":
                return dep(argv[-1])
            self.fail("unexpected native query")
        with patch.object(review.os,"getuid",return_value=0), \
             patch.object(review.os,"geteuid",return_value=0), \
             patch.object(native,"check_disk",side_effect=disks or [{"fixture":True}]*2), \
             patch.object(target,"check",side_effect=intents or [check(),check()]), \
             patch.object(native,"read",side_effect=read):
            value=review.review(CALLER,now=lambda:NOW,clock=clock)
        return value,seen

    def test_selected_review_reuses_direct_and_graph_checks(self):
        value,seen=self.exercise()
        self.assertEqual(value["decision"],"selected_review_candidate_only")
        self.assertEqual(value["direct_prerequisite_count"],2)
        self.assertEqual(value["graph"]["observed_unit_count"],4)
        self.assertTrue(value["root_condition_arrays_empty_observed"])
        self.assertTrue(value["job_queue_empty_at_checks"])
        self.assertEqual(seen.count(review.state_argv()),2)
        for key in ("conditions_verified","dependencies_verified","transaction_simulated",
                    "approval_granted","apply_enabled","shared_service_lock_verified"):
            self.assertFalse(value[key])
        self.assertIsNone(value["verification_passed"])
        self.assertNotIn("sysinit.target",str(value))

    def test_exact_empty_dbus_contract(self):
        for key in review.ARRAYS:
            self.assertEqual(review.condition_argv(key)[-2:],[review.INTERFACE,key])
        for raw in ("a(sbbsi) 1 \"ConditionPathExists\" false false \"/private\" 1",
                    "b true","", "a(sbbsi) 0\nwarning","a(sbbsi) 00"):
            with self.assertRaises(trust.Blocked):
                review.empty_array(raw)
        with self.assertRaises(trust.Blocked):
            review.condition_argv("ConditionResult")
        with self.assertRaises(trust.Blocked):
            self.exercise(conditions=["a(sbbsi) 0","a(sbbsi) 1"])

    def test_graph_root_identity_and_profile_crosscheck(self):
        for value in (ROOT.replace("ActiveState=inactive","ActiveState=active"),
                      ROOT.replace("Wants=\n","Wants=other.service\n")):
            with self.assertRaises(trust.Blocked):
                self.exercise(rows={**ROWS,UNIT:value})

    def test_indirect_conflict_activation_source_and_inactive_dependency(self):
        rows={**ROWS,"sysinit.target":graph_raw("sysinit.target",Wants="extra.service",
                    TriggeredBy="extra.timer",Conflicts="extra.service"),
              "extra.service":graph_raw("extra.service","inactive")}
        value,_=self.exercise(rows=rows)
        self.assertEqual(value["decision"],"blocked")
        self.assertIn("inactive_prerequisite",value["graph"]["blockers"])
        self.assertIn("conflicting_prerequisite",value["graph"]["blockers"])
        self.assertIn("side_effect_edges_require_review",value["graph"]["blockers"])
        self.assertNotIn("extra.service",str(value))

    def test_changed_runtime_manager_or_jobs_fail_closed(self):
        for kwargs in ({"states":[observation(),observation(Job="1")]},
                       {"configs":[CONFIG,report(Wants="tmp.mount")]},
                       {"jobs":["","1 other.service start running"]},
                       {"states":[observation(TriggeredBy="lab.socket")]}):
            with self.assertRaises(trust.Blocked):
                self.exercise(**kwargs)

    def test_hold_or_fixture_change_and_initial_block(self):
        positive=check()
        blocked={**positive,"intent_review_eligible":False,"decision":"administrative_block"}
        for kwargs in ({"intents":[blocked]}, {"intents":[positive,blocked]},
                       {"intents":[positive,{**positive,"hold_sha256":"a"*64}]},
                       {"disks":[{"fixture":True},{"fixture":False}]}):
            with self.assertRaises(trust.Blocked):
                self.exercise(**kwargs)

    def test_shared_deadline_and_root_only(self):
        times=iter([100,221])
        with self.assertRaisesRegex(trust.Blocked,"activation_review_deadline"):
            self.exercise(clock=lambda:next(times))
        with patch.object(review.os,"getuid",return_value=1000), \
             patch.object(native,"read",side_effect=AssertionError("not reached")):
            with self.assertRaises(trust.Blocked):
                review.review(CALLER)

    def test_no_native_apply_or_delegated_bundle_entry(self):
        with self.assertRaises(trust.Blocked):
            review.native_apply()
        self.assertNotIn("service_activation_review.py",bundle.MODULES)
        self.assertNotIn("service_graph.py",bundle.MODULES)


if __name__=="__main__":
    unittest.main()
