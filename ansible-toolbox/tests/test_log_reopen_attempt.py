"""H15 internal one-shot reservation, crash boundary and mocked orchestration."""
from dataclasses import replace
import os
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch,Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import apt_target as trust, service_target as shared
from sasd_admin import log_reopen_attempt as attempt, log_reopen_integration as integration
from sasd_admin import log_reopen_postcheck as post, log_reopen_strategy as strategy
from sasd_admin import log_reopen_helper as helper, log_reopen_bundle as bundle
from test_log_reopen_postcheck import BASE,BOOT,Clock
from test_log_reopen_helper import GRANT,CALLER,NOW,DIGEST

STAMP=shared.Clock(1760000000000000000,BOOT,1000000000)
LATER=shared.Clock(STAMP.wall_ns+1000000000,BOOT,2000000000)
REVIEW=dict.fromkeys(strategy.REVIEW_FIELDS,True)
OBSERVED={"decision":"selected_conditions_observed","selected_conditions_observed":True,
          "samples_completed":post.ROUNDS,"verification_passed":None,
          "apply_enabled":False,"approval_granted":False}


class LedgerTests(unittest.TestCase):
    def setUp(self):
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path=Path(work.name)
        self.path.chmod(0o700)
        lock=self.path/shared.LOCK
        lock.touch(mode=0o600)
        self.directory=os.open(self.path,os.O_RDONLY|os.O_DIRECTORY)
        self.addCleanup(os.close,self.directory)
        # Test ownership predicate only, against our own temp directory.
        # All other regular-file/link/mode/device predicates remain active.
        def trusted(info,mode=None):
            import stat
            return info.st_uid==self.path.stat().st_uid and not info.st_mode&0o022 and (
                mode is None or stat.S_IMODE(info.st_mode)==mode)
        patcher=patch.object(trust,"trusted",side_effect=trusted)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_one_reservation_and_completion_never_refund(self):
        with attempt._locked(self.directory) as ledger:
            self.assertTrue(ledger.inspect()["eligible"])
            identity=ledger.reserve(DIGEST,STAMP)
            self.assertFalse(ledger.inspect()["eligible"])
            ledger.finish(identity,"selected_conditions_observed",LATER)
            with self.assertRaises(trust.Blocked):
                ledger.reserve(DIGEST,LATER)
            with self.assertRaises(trust.Blocked):
                ledger.finish(identity,"unknown",LATER)
        with attempt._locked(self.directory) as ledger:
            self.assertFalse(ledger.inspect()["eligible"])
            self.assertTrue(ledger.inspect()["completion_present"])
        with self.assertRaises(trust.Blocked):
            ledger.inspect()

    def test_concurrent_lock_rejected(self):
        with attempt._locked(self.directory):
            with self.assertRaises(trust.Blocked):
                with attempt._locked(self.directory):
                    self.fail("unexpected second lock")

    def test_partial_reservation_and_symlink_consume_budget(self):
        path=self.path/attempt.RESERVATION
        path.write_bytes(b"{")
        with attempt._locked(self.directory) as ledger:
            self.assertFalse(ledger.inspect()["eligible"])
            with self.assertRaises(trust.Blocked):
                ledger.reserve(DIGEST,STAMP)
        path.unlink()  # test fixture cleanup, never a ledger API
        path.symlink_to(self.path/"missing")
        with attempt._locked(self.directory) as ledger:
            self.assertFalse(ledger.inspect()["eligible"])

    def test_fsync_failure_retains_reservation(self):
        with attempt._locked(self.directory) as ledger:
            with patch.object(attempt.os,"fsync",side_effect=OSError("test")):
                with self.assertRaises(OSError):
                    ledger.reserve(DIGEST,STAMP)
            self.assertFalse(ledger.inspect()["eligible"])

    def test_wrong_identity_boot_and_backward_clock(self):
        with attempt._locked(self.directory) as ledger:
            identity=ledger.reserve(DIGEST,STAMP)
            for token,stamp in (("a"*32,LATER),(identity,shared.Clock(
                    LATER.wall_ns,"aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",LATER.boot_ns)),
                    (identity,shared.Clock(STAMP.wall_ns-1,BOOT,STAMP.boot_ns))):
                with self.assertRaises(trust.Blocked):
                    ledger.finish(token,"unknown",stamp)
            self.assertFalse(ledger.inspect()["completion_present"])


class IntegrationTests(unittest.TestCase):
    def exercise(self,*,captures=None,review=None,simulate=None,verify=None,policy=None):
        clock=Clock()
        ledger=Mock()
        ledger.inspect.return_value={"eligible":True}
        ledger.reserve.return_value="a"*32
        capture=Mock(side_effect=captures or [BASE,BASE])
        simulate=Mock(return_value=True) if simulate is None else simulate
        verify=Mock(return_value=OBSERVED) if verify is None else verify
        with patch.object(helper,"load_policy",return_value=(GRANT,DIGEST),
                          side_effect=policy):
            result=integration.rehearse(CALLER,ledger,review=REVIEW if review is None else review,
                 simulate=simulate,now=lambda:NOW,elapsed=clock,
                 wall=lambda:STAMP,capture=capture,verify=verify)
        return result,ledger,simulate,verify

    def test_rehearsal_reserves_then_observes_no_authorization(self):
        result,ledger,simulate,verify=self.exercise()
        self.assertEqual(result["decision"],"selected_conditions_observed")
        self.assertTrue(result["attempt_reserved"])
        self.assertTrue(result["selected_conditions_observed"])
        self.assertIsNone(result["verification_passed"])
        self.assertFalse(result["apply_enabled"])
        ledger.reserve.assert_called_once_with(DIGEST,STAMP)
        ledger.finish.assert_called_once_with("a"*32,"selected_conditions_observed",STAMP)
        simulate.assert_called_once_with()
        verify.assert_called_once()

    def test_changed_candidate_consumes_budget_without_simulation(self):
        second=replace(BASE,old=(BASE.old[0],BASE.old[1]+1,*BASE.old[2:]))
        result,ledger,simulate,verify=self.exercise(captures=[BASE,second])
        self.assertEqual(result["decision"],"unknown")
        self.assertTrue(result["manual_review_required"])
        simulate.assert_not_called()
        verify.assert_not_called()
        ledger.finish.assert_called_once_with("a"*32,"not_dispatched",STAMP)

    def test_review_or_allocation_blocks_before_reservation(self):
        for kwargs in ({"review":{**REVIEW,"incident_cleared":False}},
                       {"captures":[replace(BASE,old=(*BASE.old[:3],0))]}):
            result,ledger,simulate,verify=self.exercise(**kwargs)
            self.assertEqual(result["decision"],"blocked")
            ledger.reserve.assert_not_called()
            simulate.assert_not_called()
            verify.assert_not_called()

    def test_simulation_or_postcheck_failure_is_unknown(self):
        for kwargs in ({"simulate":Mock(return_value=False)},
                       {"verify":Mock(return_value={"decision":"unknown"})}):
            result,ledger,simulate,verify=self.exercise(**kwargs)
            self.assertEqual(result["decision"],"unknown")
            ledger.finish.assert_called_once_with("a"*32,"unknown",STAMP)
            self.assertFalse(result["selected_conditions_observed"])

    def test_policy_change_before_reservation(self):
        result,ledger,simulate,verify=self.exercise(policy=[
            (GRANT,DIGEST),(GRANT,"b"*64)])
        self.assertEqual(result["decision"],"blocked")
        ledger.reserve.assert_not_called()
        simulate.assert_not_called()

    def test_no_native_apply_or_check_bundle_integration(self):
        self.assertNotIn("log_reopen_attempt.py",bundle.MODULES)
        self.assertNotIn("log_reopen_integration.py",bundle.MODULES)
        for enabled in (False,True):
            with patch.object(strategy,"APPLY_ENABLED",enabled):
                with self.assertRaises(trust.Blocked):
                    integration.native_apply()


if __name__=="__main__":
    unittest.main()
