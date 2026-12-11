"""Independent attempt-bound lab observations, no live systemd or HTTP."""
from dataclasses import replace
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock,patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import apt_target as trust, service_operation_postcheck as check
from sasd_admin import service_operation as operation, service_endpoint as endpoint
from sasd_admin import service_native_review as native, service_postcheck as post
from sasd_admin import service_activation_review as review, service_activation_bundle,service_bundle
from test_service_activation import observation
from test_service_native_review import report
from test_service_postcheck import healthy,http,Clock
from test_service_operation import STAMP,CALLER
from test_service_endpoint import IDENTITY

TOKEN="a"*32
SCENARIO="inactive-activation"
GUARD={"reservation_current":True,"common_lock_held":True,
       "approval_granted":False,"apply_enabled":False}
NS=(1,3)
EXTRAS="\nJob=0\nTriggeredBy=\nStopWhenUnneeded=no"


def inactive(scenario=SCENARIO,**changes):
    values={"InvocationID":"b"*32,"ActiveEnterTimestampMonotonic":"80",
            "ExecMainStartTimestampMonotonic":"70"}
    state={}
    if scenario=="failed-recovery":
        state.update(ActiveState="failed",SubState="failed",Result="exit-code")
    for key,value in changes.items():
        (values if key in values else state)[key]=value
    return observation(**state)+"\n"+"\n".join(k+"="+v for k,v in values.items())


def active(**changes):
    values={"ActiveEnterTimestampMonotonic":"101100000",
            "ExecMainStartTimestampMonotonic":"101000000",**changes}
    return healthy(**values)+EXTRAS


class PostcheckTests(unittest.TestCase):
    def setUp(self):
        self.clock=Clock()
        self.ledger=Mock()
        self.ledger.revalidate.return_value=GUARD
        self.stamp=STAMP
        self.ns=NS
        self.fixture={"configuration_files_match":True,"unit_sha256":"a"*64}
        self.config=report()
        self.jobs=""
        self.conditions="a(sbbsi) 0\n"
        self.states=iter([])
        self.sockets=Mock(return_value=IDENTITY)
        self.http=Mock(return_value=http())

        def patcher(obj,name,**kwargs):
            p=patch.object(obj,name,**kwargs)
            value=p.start()
            self.addCleanup(p.stop)
            return value

        patcher(endpoint,"require_root")
        patcher(check,"time_namespace",side_effect=lambda:self.ns)
        patcher(native,"check_disk",side_effect=lambda:self.fixture.copy())
        patcher(endpoint,"preflight",return_value={"no_listener_observed":True})
        patcher(endpoint,"snapshot",side_effect=self.sockets)
        patcher(native,"post_read",side_effect=self.http)
        self.reader=patcher(native,"read",side_effect=self.read)
        self.wall=lambda:self.stamp

    def read(self,argv,limit):
        self.assertTrue(1<=limit<=8)
        if argv==check.state_argv():
            return next(self.states)
        if argv==native.jobs_argv():
            return self.jobs
        if argv==native.show_argv(operation.UNIT,native.PROPERTIES):
            return self.config
        if argv in [review.condition_argv(k) for k in review.ARRAYS]:
            return self.conditions
        self.fail("unexpected native command")

    def capture(self,scenario=SCENARIO,states=None):
        self.states=iter([inactive(scenario)]*2 if states is None else states)
        baseline=check.capture(self.ledger,scenario,CALLER,TOKEN,clock=self.clock,wall=self.wall)
        self.clock.now+=2
        return baseline

    def verify(self,baseline,states=None,sleep=None,**kwargs):
        self.states=iter([active()]*8 if states is None else states)
        return check.verify(self.ledger,baseline.scenario,CALLER,TOKEN,baseline,
                            clock=self.clock,wall=self.wall,sleep=sleep or self.clock.sleep,**kwargs)

    def test_both_scenarios_share_selected_postconditions(self):
        for scenario in operation.SCENARIOS:
            self.clock.now=100
            baseline=self.capture(scenario)
            result=self.verify(baseline)
            self.assertEqual(result["decision"],"selected_conditions_observed")
            self.assertEqual(result["samples_completed"],3)
            self.assertEqual(result["observed_window_ms"],10000)
            self.assertTrue(result["same_selected_listener_observed"])
            for key in ("repair_attributed","endpoint_ownership_verified","dependencies_verified",
                        "continuous_availability_verified","approval_granted","apply_enabled"):
                self.assertFalse(result[key])
            self.assertIsNone(result["verification_passed"])
            self.assertNotIn(TOKEN,str(result))
            self.assertNotIn(IDENTITY[-1].__str__(),str(result))
        self.ledger.finish.assert_not_called()
        self.ledger.reserve.assert_not_called()

    def test_baseline_requires_expected_state_and_absent_listener(self):
        for states in ([inactive(ActiveState="active")],
                       [inactive(),inactive(InvocationID="c"*32)],
                       [inactive("failed-recovery")]):
            with self.assertRaises((trust.Blocked,post.remote.RemoteError)):
                self.capture(states=states)
        with patch.object(endpoint,"preflight",side_effect=trust.Blocked("port occupied")):
            with self.assertRaises(trust.Blocked):
                self.capture()

    def test_new_invocation_and_fresh_timestamps_required(self):
        baseline=self.capture()
        for changes in ({"InvocationID":baseline.invocation},
                        {"ExecMainStartTimestampMonotonic":"99999999"},
                        {"ActiveEnterTimestampMonotonic":"200000000"},
                        {"InvocationID":"0"*32}):
            self.http.reset_mock()
            result=self.verify(baseline,states=[active(**changes)])
            self.assertEqual(result["decision"],"unknown")
            self.http.assert_not_called()

    def test_http_failure_is_not_positive_evidence(self):
        baseline=self.capture()
        self.http.return_value=http(503)
        result=self.verify(baseline,states=[active()]*2)
        self.assertEqual(result["decision"],"functional_condition_not_met")
        self.assertEqual(result["samples_completed"],1)
        self.assertFalse(result["selected_conditions_observed"])
        self.assertIsNone(result["verification_passed"])

    def test_instance_or_socket_changes_within_and_between_rounds(self):
        baseline=self.capture()
        for states in ([active(),active(MainPID="43")],
                       [active(),active(),active(InvocationID="c"*32)]):
            result=self.verify(baseline,states=states)
            self.assertEqual(result["decision"],"unknown")
        for sockets in ([IDENTITY,(*IDENTITY[:-1],12346)],
                        [IDENTITY,IDENTITY,(*IDENTITY[:-1],12346)]):
            self.sockets.side_effect=sockets
            result=self.verify(baseline)
            self.assertEqual(result["decision"],"unknown")
        self.sockets.side_effect=None

    def test_policy_revocation_or_baseline_identity_change(self):
        baseline=self.capture()
        self.ledger.revalidate.side_effect=trust.Blocked("hold changed")
        self.reader.reset_mock()
        result=self.verify(baseline)
        self.assertEqual(result["decision"],"unknown")
        self.reader.assert_not_called()
        self.ledger.revalidate.side_effect=None
        for other in (replace(baseline,attempt_id="c"*32),
                      replace(baseline,boot_id="22222222-2222-4222-8222-222222222222"),
                      replace(baseline,time_namespace=(1,4)),
                      replace(baseline,captured_us=0),
                      replace(baseline,captured_us=True),
                      replace(baseline,captured_us=int(self.clock()*1_000_000)+1)):
            with self.subTest(baseline=other):
                self.assertEqual(self.verify(other)["decision"],"unknown")

    def test_baseline_age_boundary(self):
        baseline=self.capture()
        # A timestamp of 1 us is not necessarily stale on a young boot.
        # Advance the fake monotonic clock past the actual 120 s limit.
        self.clock.now=baseline.captured_us/1_000_000+check.MAX_BASELINE_AGE+1
        self.reader.reset_mock()
        result=self.verify(baseline)
        self.assertEqual(result["decision"],"unknown")
        self.assertEqual(result["samples_completed"],0)
        self.reader.assert_not_called()
        self.clock.now=baseline.captured_us/1_000_000+check.MAX_BASELINE_AGE
        self.assertEqual(self.verify(baseline)["decision"],"selected_conditions_observed")

    def test_selected_configuration_or_jobs_or_conditions_change(self):
        baseline=self.capture()
        for name,value in (("config",report(Wants="tmp.mount")),
                           ("jobs","1 lab.service start running"),
                           ("conditions","a(sbbsi) 1"),
                           ("fixture",{"configuration_files_match":False})):
            original=getattr(self,name)
            setattr(self,name,value)
            self.assertEqual(self.verify(baseline)["decision"],"unknown")
            setattr(self,name,original)

    def test_deadline_and_early_wake_no_positive_result(self):
        baseline=self.capture()
        result=self.verify(baseline,sleep=lambda _:None)
        self.assertEqual(result["samples_completed"],1)
        self.assertEqual(result["decision"],"unknown")
        result=self.verify(baseline,deadline=self.clock.now+1)
        self.assertEqual(result["decision"],"unknown")

    def test_no_new_public_helper_and_fixed_queries(self):
        self.assertNotIn("service_operation_postcheck.py",service_bundle.MODULES)
        self.assertNotIn("service_operation_postcheck.py",service_activation_bundle.MODULES)
        self.assertEqual(check.state_argv()[-2:],["--",operation.UNIT])
        self.assertIn("show",check.state_argv())
        self.assertNotIn("start",check.state_argv())
        with patch.object(endpoint,"require_root",side_effect=trust.Blocked("root_required")):
            with self.assertRaises(trust.Blocked):
                self.capture()

    def test_time_namespace_mismatch_denied(self):
        # Exercise the actual namespace gate instead of the test substitute.
        with patch.object(endpoint,"namespace",side_effect=[(1,2),(1,3)]):
            # The original implementation is restored through a separate
            # module-level function reference captured before test patching.
            with self.assertRaises(trust.Blocked):
                ORIGINAL_NAMESPACE()


ORIGINAL_NAMESPACE=check.time_namespace

if __name__=="__main__":
    unittest.main()
