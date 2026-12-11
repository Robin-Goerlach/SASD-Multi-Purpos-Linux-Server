"""Internal RPM rehearsal and persistent one-shot boundary."""
from dataclasses import replace
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch,Mock
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import apt_target as trust, service_target as shared
from sasd_admin import rpm_cache_attempt as attempt, rpm_cache_integration as integration
from sasd_admin import rpm_cache_strategy as strategy, rpm_cache_helper as helper
from sasd_admin import rpm_cache_postcheck as post, rpm_cache_bundle as bundle
from sasd_admin import one_shot_ledger as common, log_reopen_attempt
from test_rpm_cache_postcheck import BASE as ORIGINAL,Clock
from test_rpm_cache_preflight import report,CONSTRAINTS
from test_rpm_cache_privileged import GRANT,CALLER,NOW,DIGEST,hints

BOOT="12345678-1234-1234-1234-123456789abc"
STAMP=shared.Clock(1760000000000000000,BOOT,1000000000)
LATER=shared.Clock(STAMP.wall_ns+1000000000,BOOT,2000000000)
BASE=replace(ORIGINAL,identity=((BOOT+"\n").encode("ascii"),"private"))
REVIEW=dict.fromkeys(strategy.REVIEW_FIELDS,True)
OBSERVED={"decision":"selected_conditions_observed","samples_completed":2,
          "selected_conditions_observed":True,"selected_protected_metadata_unchanged":True,
          "space_condition_met":True,"verification_passed":None,"native_lock_verified":False,
          "approval_granted":False,"apply_enabled":False}


def evidence(provider="dnf",present=0):
    return {"provider":provider,"constraints":CONSTRAINTS,"target_policy_sha256":DIGEST,
            "target_policy_current":True,"lock_observation":hints(provider,present),
            "effective_configuration_verified":False,"native_provider_version_verified":False,
            "native_lock_verified":False}


def observation(provider="dnf"):
    return {**report(provider),"package_count":len(BASE.packages),
            "package_allocated_bytes":post.allocated(BASE),"entries_examined":3}


class LedgerTests(unittest.TestCase):
    def setUp(self):
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path=Path(work.name)
        self.path.chmod(0o700)
        (self.path/shared.LOCK).touch(mode=0o600)
        self.directory=os.open(self.path,os.O_RDONLY|os.O_DIRECTORY)
        self.addCleanup(os.close,self.directory)
        import stat
        def trusted(info,mode=None):
            return info.st_uid==self.path.stat().st_uid and not info.st_mode&0o022 and (
                mode is None or stat.S_IMODE(info.st_mode)==mode)
        patcher=patch.object(trust,"trusted",side_effect=trusted)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_shared_core_and_cross_provider_budget(self):
        self.assertTrue(issubclass(log_reopen_attempt.Ledger,common.OneShotLedger))
        self.assertTrue(issubclass(attempt.Ledger,common.OneShotLedger))
        with attempt._locked(self.directory) as ledger:
            identity=ledger.reserve("dnf",DIGEST,STAMP)
            with self.assertRaises(trust.Blocked):
                ledger.reserve("zypper",DIGEST,LATER)
            with self.assertRaises(trust.Blocked):
                ledger.finish("zypper",identity,"unknown",LATER)
            ledger.finish("dnf",identity,"selected_conditions_observed",LATER)
        with attempt._locked(self.directory) as ledger:
            self.assertFalse(ledger.inspect()["eligible"])
            self.assertTrue(ledger.inspect()["completion_present"])
            with self.assertRaises(trust.Blocked):
                ledger.finish("dnf",identity,"unknown",LATER)
        with self.assertRaises(trust.Blocked):
            ledger.inspect()
        self.assertEqual(json.loads((self.path/attempt.RESERVATION).read_bytes())["provider"],"dnf")

    def test_concurrent_lock_and_no_refund_on_sync_error(self):
        with attempt._locked(self.directory) as ledger:
            with self.assertRaises(trust.Blocked):
                with attempt._locked(self.directory):
                    self.fail("unexpected second lock")
            with patch.object(common.os,"fsync",side_effect=OSError("test")):
                with self.assertRaises(OSError):
                    ledger.reserve("zypper",DIGEST,STAMP)
            self.assertFalse(ledger.inspect()["eligible"])

    def test_malformed_or_symlink_state_blocks(self):
        path=self.path/attempt.RESERVATION
        path.write_bytes(b"{")
        with attempt._locked(self.directory) as ledger:
            self.assertFalse(ledger.inspect()["eligible"])
        path.unlink()
        (self.path/attempt.COMPLETION).symlink_to("/nonexistent")
        with attempt._locked(self.directory) as ledger:
            self.assertFalse(ledger.inspect()["eligible"])

    def test_completion_requires_exact_boot_identity_and_clock(self):
        with attempt._locked(self.directory) as ledger:
            identity=ledger.reserve("dnf",DIGEST,STAMP)
            for token,stamp in (("0"*32,LATER),(identity,shared.Clock(
                LATER.wall_ns,"aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",LATER.boot_ns)),
                (identity,shared.Clock(STAMP.wall_ns-1,BOOT,STAMP.boot_ns))):
                with self.assertRaises(trust.Blocked):
                    ledger.finish("dnf",token,"unknown",stamp)
            self.assertFalse(ledger.inspect()["completion_present"])


class IntegrationTests(unittest.TestCase):
    def exercise(self,provider="dnf",*,review=None,rows=None,raw=None,checks=None,
                 simulate=None,verify=None,policy=None,eligible=True,stamp=STAMP,clock=None):
        clock=Clock() if clock is None else clock
        baseline=replace(BASE,provider=provider)
        capture=Mock(side_effect=rows if rows is not None else [baseline,baseline])
        verify=Mock(return_value=OBSERVED) if verify is None else verify
        simulate=Mock(return_value=True) if simulate is None else simulate
        ledger=Mock()
        ledger.inspect.return_value={"eligible":eligible}
        ledger.reserve.return_value="a"*32
        with patch.object(integration.os,"getuid",return_value=0), \
             patch.object(integration.os,"geteuid",return_value=0), \
             patch.object(helper,"load_policy",return_value=({**GRANT,"provider":provider},DIGEST),
                          side_effect=policy), \
             patch.object(helper,"check",return_value=evidence(provider),side_effect=checks):
            result=integration.rehearse(provider,CALLER,ledger,
                review=REVIEW if review is None else review,
                precheck_raw=json.dumps(observation(provider)) if raw is None else raw,
                simulate=simulate,now=lambda:NOW,elapsed=clock,wall=lambda:stamp,
                capture=capture,verify=verify)
        return result,ledger,simulate,verify

    def test_successful_rehearsal_both_providers_never_approved(self):
        for provider in ("dnf","zypper"):
            value,ledger,simulate,verify=self.exercise(provider)
            self.assertEqual(value["decision"],"selected_conditions_observed")
            self.assertTrue(value["attempt_reserved"])
            self.assertTrue(value["manual_review_required"])
            self.assertFalse(value["apply_enabled"])
            self.assertFalse(value["native_lock_verified"])
            self.assertIsNone(value["verification_passed"])
            ledger.reserve.assert_called_once_with(provider,DIGEST,STAMP)
            ledger.finish.assert_called_once_with(provider,"a"*32,"selected_conditions_observed",STAMP)
            simulate.assert_called_once_with()
            verify.assert_called_once()

    def test_review_precheck_lock_and_budget_denial_before_reserve(self):
        for kwargs in ({"review":{**REVIEW,"offline_recovery_reviewed":False}},
                       {"raw":"{}"},{"checks":[evidence(present=1)]},{"eligible":False},
                       {"rows":[replace(BASE,available=100001)]},
                       {"rows":[replace(BASE,packages=BASE.packages[:1])]},
                       {"stamp":shared.Clock(STAMP.wall_ns,
                           "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",STAMP.boot_ns)}):
            value,ledger,simulate,verify=self.exercise(**kwargs)
            self.assertEqual(value["decision"],"blocked")
            ledger.reserve.assert_not_called()
            simulate.assert_not_called()
            verify.assert_not_called()

    def test_changed_candidate_consumes_reservation(self):
        value,ledger,simulate,verify=self.exercise(rows=[BASE,replace(BASE,protected=(("changed",),))])
        self.assertEqual(value["decision"],"unknown")
        self.assertTrue(value["attempt_reserved"])
        ledger.finish.assert_called_once_with("dnf","a"*32,"not_dispatched",STAMP)
        simulate.assert_not_called()
        verify.assert_not_called()

    def test_policy_change_before_reservation(self):
        value,ledger,simulate,verify=self.exercise(policy=[(GRANT,DIGEST),(GRANT,"b"*64)])
        self.assertEqual(value["decision"],"blocked")
        ledger.reserve.assert_not_called()
        simulate.assert_not_called()

    def test_late_lock_hint_blocks_and_consumes_attempt(self):
        value,ledger,simulate,verify=self.exercise(checks=[evidence(),evidence(),evidence(present=1)])
        self.assertEqual(value["decision"],"unknown")
        ledger.finish.assert_called_once_with("dnf","a"*32,"not_dispatched",STAMP)
        simulate.assert_not_called()

    def test_simulation_and_postcondition_failure_are_unknown(self):
        for kwargs in ({"simulate":Mock(return_value=False)},
                       {"verify":Mock(return_value={**OBSERVED,"space_condition_met":False})},
                       {"verify":Mock(side_effect=PermissionError("private"))}):
            value,ledger,simulate,verify=self.exercise(**kwargs)
            self.assertEqual(value["decision"],"unknown")
            ledger.finish.assert_called_once_with("dnf","a"*32,"unknown",STAMP)
            self.assertFalse(value["selected_conditions_observed"])

    def test_no_native_apply_or_helper_integration(self):
        with self.assertRaises(trust.Blocked):
            integration.native_apply()
        for module in ("rpm_cache_attempt.py","rpm_cache_integration.py","one_shot_ledger.py"):
            self.assertNotIn(module,bundle.MODULES)


if __name__=="__main__":
    unittest.main()
