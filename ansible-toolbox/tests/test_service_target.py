"""H14 target-policy and durable ledger fixtures; no systemd or real /etc writes."""
import copy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import apt_target as trust, service_target as target

UNIT = "sasd-recovery-lab.service"
OTHER = "nginx.service"
BOOT = "11111111-1111-4111-8111-111111111111"
NEW_BOOT = "22222222-2222-4222-8222-222222222222"
NOW = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
WALL = int(NOW.timestamp()) * target.NS
BASE = target.Clock(WALL, BOOT, 1000*target.NS)
GRANT = {"account": "ops", "uid": 1001, "unit": UNIT, "action": "start-failed",
         "approval_ref": "H14-LAB-01", "not_before_utc": "2026-12-10T00:00:00Z",
         "expires_at_utc": "2026-12-11T00:00:00Z", "max_attempts": 2,
         "cooldown_seconds": 300}
INTENT = {"unit": UNIT, "action": "start-failed"}


def raw(grant):
    return json.dumps({"schema_version": 1, "grant": grant}).encode()


def later(seconds, boot=BOOT, uptime=None):
    return target.Clock(WALL + seconds*target.NS, boot,
                        (1000+seconds if uptime is None else uptime)*target.NS)


class PolicyTests(unittest.TestCase):
    def test_strict_grant(self):
        self.assertEqual(target.parse_policy(raw(GRANT), NOW), GRANT)
        for changes in ({"account":"root"}, {"uid":True}, {"uid":0}, {"unit":"ssh.service"},
                        {"unit":"*.service"}, {"unit":[]}, {"action":"restart"},
                        {"max_attempts":0}, {"max_attempts":4}, {"max_attempts":True},
                        {"cooldown_seconds":299}, {"cooldown_seconds":86401},
                        {"cooldown_seconds":True}, {"approval_ref":"bad ref"},
                        {"expires_at_utc":"2026-12-10T12:00:00Z"},
                        {"expires_at_utc":"2027-02-01T00:00:00Z"}, {"extra":True}):
            with self.subTest(changes=changes), self.assertRaises(trust.Blocked):
                target.parse_policy(raw({**GRANT, **changes}), NOW)
        for value in (raw(None), b"{}", b'{"schema_version":1,"grant":null,"grant":null}',
                      b'{"schema_version":true,"grant":null}', b"x"*(target.MAX_BYTES+1)):
            with self.assertRaises(trust.Blocked):
                target.parse_policy(value, NOW)

    def test_policy_intersection_and_revalidation(self):
        accounts = b"root:x:0:0:root:/root:/bin/bash\nops:x:1001:1001::/home/ops:/bin/sh\n"
        with patch.object(trust,"read_trusted",side_effect=[raw(GRANT),accounts,
                                                           raw(GRANT),accounts]):
            snapshot=target.load_grant(("ops",1001),INTENT,NOW)
            self.assertEqual(target.revalidate_grant(snapshot,("ops",1001),INTENT,NOW),GRANT)
        for caller, intent, passwd in ((("ops",1002),INTENT,accounts),
                (("other",1001),INTENT,accounts), (("ops",True),INTENT,accounts),
                (("ops",1001),{"unit":OTHER,"action":"start-failed"},accounts),
                (("ops",1001),INTENT,accounts.replace(b"1001",b"1002"))):
            with patch.object(trust,"read_trusted",side_effect=[raw(GRANT),passwd]):
                with self.assertRaises(trust.Blocked):
                    target.load_grant(caller,intent,NOW)
        with patch.object(trust,"read_trusted",side_effect=[raw({**GRANT,"max_attempts":1}),accounts]):
            with self.assertRaisesRegex(trust.Blocked,"target_policy_changed"):
                target.revalidate_grant(snapshot,("ops",1001),INTENT,NOW)


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)
        self.path.chmod(0o700)
        self.file=self.path/(UNIT+".json")
        self.write(target.initial_state(UNIT))
        self.lock=self.path/target.LOCK
        self.lock.touch(mode=0o600)
        self.lock.chmod(0o600)
        self.fd=os.open(self.path,os.O_RDONLY|os.O_DIRECTORY)
        self.addCleanup(os.close,self.fd)
        substitute=patch.object(trust,"trusted",side_effect=lambda info,mode=None:
            info.st_uid==os.geteuid() and not info.st_mode&0o022
            and (mode is None or info.st_mode&0o7777==mode))
        substitute.start()
        self.addCleanup(substitute.stop)

    def write(self,state):
        self.file.write_text(json.dumps(state),encoding="utf-8")
        self.file.chmod(0o600)

    def read(self):
        return json.loads(self.file.read_text())

    def test_inspection_is_read_only_and_lock_exclusive(self):
        before=self.file.read_bytes()
        inode=self.file.stat().st_ino
        with target._locked(self.fd,UNIT) as ledger:
            self.assertTrue(ledger.inspect(GRANT,BASE)["eligible"])
            with self.assertRaisesRegex(trust.Blocked,"service_recovery_busy"):
                with target._locked(self.fd,OTHER):
                    self.fail("second service acquired host lock")
        self.assertEqual(self.file.read_bytes(),before)
        self.assertEqual(self.file.stat().st_ino,inode)
        with self.assertRaisesRegex(trust.Blocked,"attempt_lock_not_held"):
            ledger.inspect(GRANT,BASE)

    def test_persistent_reservation_completion_cooldown_and_budget(self):
        with target._locked(self.fd,UNIT) as ledger:
            first=ledger.reserve(GRANT,BASE)
            self.assertEqual(self.read()["last"]["id"],first)
            self.assertEqual(self.read()["last"]["outcome"],"reserved")
        # A new lock/ledger (e.g. after process restart) sees the spent attempt.
        with target._locked(self.fd,UNIT) as ledger:
            self.assertEqual(ledger.inspect(GRANT,later(600))["reason"],
                             "previous_attempt_requires_manual_review")
            with self.assertRaises(trust.Blocked):
                ledger.reserve(GRANT,later(600))
            with self.assertRaises(trust.Blocked):
                ledger.finish("f"*32,"verified",later(1))
            ledger.finish(first,"verified",later(10))
            self.assertEqual(ledger.inspect(GRANT,later(309))["wait_seconds"],1)
            self.assertTrue(ledger.inspect(GRANT,later(310))["eligible"])
            second=ledger.reserve(GRANT,later(310))
            self.assertNotEqual(first,second)
            ledger.finish(second,"verified",later(311))
            with self.assertRaises(trust.Blocked):
                ledger.finish(second,"verified",later(312))
        with target._locked(self.fd,UNIT) as ledger:
            self.assertEqual(ledger.inspect(GRANT,later(1000))["reason"],"attempt_budget_exhausted")
            # Policy renewal/approval reference change cannot reset attempts.
            renewed={**GRANT,"approval_ref":"NEW"}
            self.assertFalse(ledger.inspect(renewed,later(1000))["eligible"])
        self.assertEqual(self.read()["count"],2)
        self.assertEqual(self.file.stat().st_mode&0o777,0o600)
        self.assertEqual(sorted(p.name for p in self.path.iterdir()),sorted([self.file.name,target.LOCK]))

    def test_failed_unknown_and_interrupted_are_not_retried(self):
        for outcome in ("reserved","failed","unknown"):
            self.write(target.initial_state(UNIT))
            with target._locked(self.fd,UNIT) as ledger:
                identity=ledger.reserve(GRANT,BASE)
                if outcome!="reserved":
                    ledger.finish(identity,outcome,later(1))
            with target._locked(self.fd,UNIT) as ledger:
                result=ledger.inspect(GRANT,later(1000,NEW_BOOT,900))
                self.assertEqual(result["reason"],"previous_attempt_requires_manual_review")
                self.assertEqual(result["attempts_used"],1)

    def test_clocks_and_reboot(self):
        with target._locked(self.fd,UNIT) as ledger:
            identity=ledger.reserve(GRANT,BASE)
            with self.assertRaisesRegex(trust.Blocked,"attempt_boot_changed"):
                ledger.finish(identity,"verified",later(1,NEW_BOOT,1))
            ledger.finish(identity,"verified",BASE)
            for clock in (later(-1), later(5,BOOT,999)):
                with self.assertRaises(trust.Blocked):
                    ledger.inspect(GRANT,clock)
            # Forward wall jump alone and full wall interval after a reboot
            # cannot bypass the required boot-time evidence.
            self.assertEqual(ledger.inspect(GRANT,later(10000,BOOT,1001))["wait_seconds"],299)
            self.assertEqual(ledger.inspect(GRANT,later(10000,NEW_BOOT,299))["wait_seconds"],1)
            self.assertTrue(ledger.inspect(GRANT,later(10000,NEW_BOOT,300))["eligible"])
            self.assertEqual(ledger.inspect(GRANT,later(299,NEW_BOOT,600))["wait_seconds"],1)

    def test_invalid_missing_or_unsafe_state_fails_closed(self):
        for state in ({"schema_version":1,"unit":OTHER,"count":0,"last":None},
                      {"schema_version":True,"unit":UNIT,"count":0,"last":None},
                      {"schema_version":1,"unit":UNIT,"count":1,"last":None},
                      {"schema_version":1,"unit":UNIT,"count":True,"last":None},
                      {"schema_version":1,"unit":UNIT,"count":4,"last":None}):
            self.write(state)
            with target._locked(self.fd,UNIT) as ledger:
                with self.assertRaises(trust.Blocked):
                    ledger.inspect(GRANT,BASE)
        self.write(target.initial_state(UNIT))
        self.file.chmod(0o644)
        with target._locked(self.fd,UNIT) as ledger:
            with self.assertRaises(trust.Blocked):
                ledger.inspect(GRANT,BASE)
        self.file.unlink()
        with target._locked(self.fd,UNIT) as ledger:
            with self.assertRaises(FileNotFoundError):
                ledger.reserve(GRANT,BASE)
        self.assertFalse(self.file.exists())
        self.file.symlink_to(self.lock)
        with target._locked(self.fd,UNIT) as ledger:
            with self.assertRaises(OSError):
                ledger.inspect(GRANT,BASE)

    def test_hardlink_and_changed_lock(self):
        link=self.path/"extra"
        os.link(self.file,link)
        with target._locked(self.fd,UNIT) as ledger:
            with self.assertRaises(trust.Blocked):
                ledger.inspect(GRANT,BASE)
        link.unlink()
        with target._locked(self.fd,UNIT) as ledger:
            self.lock.unlink()
            self.lock.touch(mode=0o600)
            with self.assertRaisesRegex(trust.Blocked,"attempt_lock_changed"):
                ledger.reserve(GRANT,BASE)
        self.assertEqual(self.read()["count"],0)

    def test_fsync_failure_before_and_after_atomic_replace(self):
        # Failure before rename: old state is intact, no reservation returned.
        with target._locked(self.fd,UNIT) as ledger:
            with patch.object(os,"fsync",side_effect=OSError("fixture disk error")):
                with self.assertRaises(OSError):
                    ledger.reserve(GRANT,BASE)
        self.assertEqual(self.read()["count"],0)
        real_fsync=os.fsync
        def fail_directory(fd):
            if fd==self.fd:
                raise OSError("fixture uncertain durability")
            real_fsync(fd)
        with target._locked(self.fd,UNIT) as ledger:
            with patch.object(os,"fsync",side_effect=fail_directory):
                with self.assertRaises(OSError):
                    ledger.reserve(GRANT,BASE)
        # No successful reservation returned. If rename occurred, fail closed.
        self.assertEqual(self.read()["last"]["outcome"],"reserved")
        with target._locked(self.fd,UNIT) as ledger:
            self.assertFalse(ledger.inspect(GRANT,later(600))["eligible"])

    def test_no_service_apply_or_default_provisioning(self):
        self.assertFalse(target.APPLY_ENABLED)
        self.assertFalse(hasattr(target,"main"))
        with patch.object(os,"getuid",return_value=1001), \
             patch.object(trust,"directory_fd",side_effect=AssertionError("no open")):
            with self.assertRaisesRegex(trust.Blocked,"root_required"):
                with target.locked_ledger(UNIT):
                    self.fail("unexpected root access")


if __name__=="__main__":
    unittest.main()
