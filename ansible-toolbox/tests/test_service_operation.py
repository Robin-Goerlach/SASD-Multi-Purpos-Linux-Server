"""Common service coordination: real temporary lock/records, synthetic grants."""
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import apt_target as trust, service_target as shared
from sasd_admin import service_operation as operation, one_shot_ledger as common
from sasd_admin import service_activation_target as activation
from sasd_admin import service_activation_bundle,service_bundle,service_lab_gate
from test_service_activation_target import GRANT,HOLD,CALLER,NOW,WINDOW,policy,raw
from test_service_target import GRANT as H14

UNIT=operation.UNIT
BOOT="11111111-1111-4111-8111-111111111111"
STAMP=shared.Clock(int(NOW.timestamp())*shared.NS,BOOT,1000*shared.NS)
LATER=shared.Clock(STAMP.wall_ns+shared.NS,BOOT,STAMP.boot_ns+shared.NS)
RECOVERY={**H14,**WINDOW,"approval_ref":GRANT["approval_ref"]}
RECOVERY_SCENARIO="failed-recovery"
ACTIVATION_SCENARIO="inactive-activation"


class PolicyTests(unittest.TestCase):
    def read_policy(self,scenario,grant=GRANT,hold=HOLD,recovery=RECOVERY,caller=CALLER):
        files={activation.POLICY:policy(grant),activation.HOLD:raw(hold),
               shared.POLICY:policy(recovery),
               "/etc/passwd":b"ops:x:1001:1001::/home/ops:/bin/sh\n"}
        with patch.object(trust,"read_trusted",side_effect=lambda path,*args:files[path]):
            return operation.policy_snapshot(scenario,caller,STAMP)

    def test_both_scenarios_require_current_administrative_clear(self):
        for scenario in operation.SCENARIOS:
            snapshot=self.read_policy(scenario)
            self.assertEqual(snapshot[0][0],GRANT)
            self.assertEqual(snapshot[1] is not None,scenario==RECOVERY_SCENARIO)
            for changes in ({"mode":"maintenance"},{"mode":"security-isolation"},
                            {"mode":"intentional-stop"},{"mode":"manual-recovery"},
                            {"review_ref":"different"},{"expires_at_utc":"2026-12-11T01:00:00Z"}):
                with self.assertRaises(trust.Blocked):
                    self.read_policy(scenario,hold={**HOLD,**changes})
            for changes in ({"desired_state":"stopped"},{"desired_state":"on-demand"},
                            {"stop_disposition":"unknown"},{"stop_disposition":"do-not-start"}):
                with self.assertRaises(trust.Blocked):
                    self.read_policy(scenario,grant={**GRANT,**changes})

    def test_recovery_requires_its_own_matching_grant(self):
        for recovery in (None,{**RECOVERY,"approval_ref":"OTHER"},{**RECOVERY,"account":"other"},
                         {**RECOVERY,"action":"restart"}):
            with self.assertRaises(trust.Blocked):
                self.read_policy(RECOVERY_SCENARIO,recovery=recovery)
        self.assertIsNone(self.read_policy(ACTIVATION_SCENARIO,recovery=None)[1])
        for caller in (("ops",1002),("root",0)):
            with self.assertRaises(trust.Blocked):
                self.read_policy(ACTIVATION_SCENARIO,caller=caller)
        for scenario in ("restart","security-isolation",None,[]):
            with self.assertRaises(trust.Blocked):
                self.read_policy(scenario)


class LedgerTests(unittest.TestCase):
    def setUp(self):
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path=Path(work.name)
        self.path.chmod(0o700)
        (self.path/shared.LOCK).touch(mode=0o600)
        (self.path/shared.LOCK).chmod(0o600)
        self.legacy=self.path/(UNIT+".json")
        self.write_legacy(shared.initial_state(UNIT))
        self.fd=os.open(self.path,os.O_RDONLY|os.O_DIRECTORY)
        self.addCleanup(os.close,self.fd)
        substitute=patch.object(trust,"trusted",side_effect=lambda info,mode=None:
            info.st_uid==os.geteuid() and not info.st_mode&0o022
            and (mode is None or info.st_mode&0o7777==mode))
        substitute.start()
        self.addCleanup(substitute.stop)
        self.files={activation.POLICY:policy(GRANT),activation.HOLD:raw(HOLD),
                    shared.POLICY:policy(RECOVERY),
                    "/etc/passwd":b"ops:x:1001:1001::/home/ops:/bin/sh\n"}
        # Only policy reads are substituted; actual files, flock and fsync
        # for the ledger are exercised in the temporary directory.
        reader=patch.object(trust,"read_trusted",side_effect=lambda path,*args:self.files[path])
        reader.start()
        self.addCleanup(reader.stop)

    def write_legacy(self,state):
        self.legacy.write_bytes(raw(state))
        self.legacy.chmod(0o600)

    def reserve(self,ledger,scenario=ACTIVATION_SCENARIO):
        return ledger.reserve(scenario,CALLER,clock=lambda:STAMP)

    def test_same_lock_as_legacy_h14_both_directions(self):
        with operation._locked(self.fd) as ledger:
            self.assertTrue(ledger.review(ACTIVATION_SCENARIO,CALLER,clock=lambda:STAMP)["eligible"])
            with self.assertRaises(trust.Blocked):
                with shared._locked(self.fd,UNIT):
                    self.fail("legacy lock bypass")
            with self.assertRaises(trust.Blocked):
                with operation._locked(self.fd):
                    self.fail("common lock bypass")
        with shared._locked(self.fd,UNIT):
            with self.assertRaises(trust.Blocked):
                with operation._locked(self.fd):
                    self.fail("common lock bypass")
        with self.assertRaises(trust.Blocked):
            ledger.review(ACTIVATION_SCENARIO,CALLER,clock=lambda:STAMP)

    def test_shared_budget_across_scenarios_and_reopen(self):
        before=self.legacy.read_bytes()
        with operation._locked(self.fd) as ledger:
            identity=self.reserve(ledger,RECOVERY_SCENARIO)
            self.assertTrue(ledger.revalidate(RECOVERY_SCENARIO,CALLER,identity,clock=lambda:LATER)
                            ["reservation_current"])
            with self.assertRaises(trust.Blocked):
                self.reserve(ledger,ACTIVATION_SCENARIO)
            with self.assertRaises(trust.Blocked):
                ledger.finish(ACTIVATION_SCENARIO,identity,"unknown",LATER)
            ledger.finish(RECOVERY_SCENARIO,identity,"selected_conditions_observed",LATER)
        with operation._locked(self.fd) as ledger:
            for scenario in operation.SCENARIOS:
                self.assertFalse(ledger.review(scenario,CALLER,clock=lambda:LATER)["eligible"])
                with self.assertRaises(trust.Blocked):
                    self.reserve(ledger,scenario)
        self.assertEqual(self.legacy.read_bytes(),before)
        row=json.loads((self.path/common.RESERVATION).read_bytes())
        self.assertEqual(row["scenario"],RECOVERY_SCENARIO)
        self.assertIsNotNone(row["recovery_policy_sha256"])

    def test_activation_reservation_blocks_recovery(self):
        with operation._locked(self.fd) as ledger:
            identity=self.reserve(ledger)
            row=json.loads((self.path/common.RESERVATION).read_bytes())
            self.assertIsNone(row["recovery_policy_sha256"])
            with self.assertRaises(trust.Blocked):
                self.reserve(ledger,RECOVERY_SCENARIO)
            ledger.finish(ACTIVATION_SCENARIO,identity,"not_dispatched",LATER)
        self.assertTrue((self.path/common.COMPLETION).exists())

    def test_legacy_history_never_migrated_or_refunded(self):
        for outcome in shared.OUTCOMES:
            state={**shared.initial_state(UNIT),"count":1,"last":{
                "id":"a"*32,"wall_ns":STAMP.wall_ns,"boot_id":BOOT,
                "boot_ns":STAMP.boot_ns,"outcome":outcome}}
            self.write_legacy(state)
            original=self.legacy.read_bytes()
            with operation._locked(self.fd) as ledger:
                for scenario in operation.SCENARIOS:
                    with self.assertRaisesRegex(trust.Blocked,"legacy_service_attempt_requires_review"):
                        self.reserve(ledger,scenario)
            self.assertEqual(self.legacy.read_bytes(),original)
            self.assertFalse((self.path/common.RESERVATION).exists())

    def test_missing_corrupt_legacy_or_existing_common_record_blocks(self):
        self.legacy.unlink()
        with operation._locked(self.fd) as ledger:
            with self.assertRaises(FileNotFoundError):
                self.reserve(ledger)
        self.legacy.write_bytes(b"{")
        self.legacy.chmod(0o600)
        with operation._locked(self.fd) as ledger:
            with self.assertRaises(trust.Blocked):
                self.reserve(ledger)
        self.write_legacy(shared.initial_state(UNIT))
        (self.path/common.COMPLETION).symlink_to("/nonexistent")
        with operation._locked(self.fd) as ledger:
            with self.assertRaises(trust.Blocked):
                self.reserve(ledger)

    def test_revocation_after_reserve_allows_only_accounting(self):
        with operation._locked(self.fd) as ledger:
            identity=self.reserve(ledger)
            self.files[activation.HOLD]=raw({**HOLD,"mode":"maintenance"})
            with self.assertRaises(trust.Blocked):
                ledger.revalidate(ACTIVATION_SCENARIO,CALLER,identity,clock=lambda:LATER)
            ledger.finish(ACTIVATION_SCENARIO,identity,"unknown",LATER)
            self.assertFalse(ledger.inspect()["eligible"])

    def test_changed_evidence_after_durable_reserve_stays_spent(self):
        with operation._locked(self.fd) as ledger:
            original=ledger._write_once
            def write(name,row):
                original(name,row)
                self.files[activation.HOLD]=raw({**HOLD,"mode":"security-isolation"})
            with patch.object(ledger,"_write_once",side_effect=write):
                with self.assertRaises(trust.Blocked):
                    self.reserve(ledger)
            self.assertFalse(ledger.inspect()["eligible"])
            self.assertFalse((self.path/common.COMPLETION).exists())

    def test_sync_failure_and_clock_identity(self):
        with operation._locked(self.fd) as ledger:
            with patch.object(common.os,"fsync",side_effect=OSError("test")):
                with self.assertRaises(OSError):
                    self.reserve(ledger)
            self.assertFalse(ledger.inspect()["eligible"])

    def test_completion_exact_identity_boot_and_non_decreasing_time(self):
        with operation._locked(self.fd) as ledger:
            identity=self.reserve(ledger)
            for token,stamp in (("0"*32,LATER),(identity,shared.Clock(
                LATER.wall_ns,"22222222-2222-4222-8222-222222222222",LATER.boot_ns)),
                (identity,shared.Clock(STAMP.wall_ns-1,BOOT,STAMP.boot_ns))):
                with self.assertRaises(trust.Blocked):
                    ledger.finish(ACTIVATION_SCENARIO,token,"unknown",stamp)
            ledger.finish(ACTIVATION_SCENARIO,identity,"not_dispatched",LATER)
            with self.assertRaises(trust.Blocked):
                ledger.finish(ACTIVATION_SCENARIO,identity,"unknown",LATER)


class ReleaseTests(unittest.TestCase):
    def test_no_native_apply_or_check_bundle_changes(self):
        for entry in (operation.native_apply,service_lab_gate.require_release):
            with self.assertRaises(trust.Blocked):
                entry()
        for bundle in (service_activation_bundle,service_bundle):
            self.assertNotIn("service_operation.py",bundle.MODULES)
            self.assertNotIn("one_shot_ledger.py",bundle.MODULES)
        with patch.object(operation.os,"getuid",return_value=1000):
            with self.assertRaises(trust.Blocked):
                with operation.locked():
                    self.fail("unexpected root access")


if __name__=="__main__":
    unittest.main()
