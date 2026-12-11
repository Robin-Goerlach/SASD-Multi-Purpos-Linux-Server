"""Independent H15 observation tests; no target or signal."""
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import log_reopen_postcheck as post, log_reopen_probe as probe
from sasd_admin import log_reopen_holders as holders, log_reopen_helper as helper
from sasd_admin import log_reopen_bundle as bundle, apt_target as trust
from test_log_reopen_strategy import fixture

PID=42
UID=1001
DEVICE=8
IDENT=((PID,"a"*32),123,DEVICE,(1,2))
OLD=(DEVICE,12,post.SIZE,65536)
NEW=(DEVICE,13,post.SIZE,65536)
DIR=(DEVICE,20)
SHAPE=(100,4096,10000)
BOOT="12345678-1234-1234-1234-123456789abc"
BASE=post.Baseline(BOOT,IDENT,DIR,UID,OLD,SHAPE,100000,100)
REPORT={"unique_unlinked_files":1,"matching_descriptors":2}
DETAIL=(REPORT,IDENT,{OLD[:2]:OLD})
AFTER=({"unique_unlinked_files":0,"matching_descriptors":0},IDENT,{})
OLD_HOLDERS=({PID:123},{PID:(((3,OLD[:2]),(4,OLD[:2])),())})
NO_HOLDERS=({PID:123},{})


class Clock:
    def __init__(self):
        self.now=100
    def __call__(self):
        return self.now
    def sleep(self,seconds):
        self.now+=seconds


@contextmanager
def directory(*args):
    yield 9,DIR


class PostcheckTests(unittest.TestCase):
    def setUp(self):
        for name,value in (("getuid",0),("geteuid",0)):
            p=patch.object(post.os,name,return_value=value)
            p.start()
            self.addCleanup(p.stop)

    def test_fdinfo_strict_access_position(self):
        self.assertEqual(post.fdinfo(b"pos:\t65536\nflags:\t02100001\nmnt_id:\t27\n"),
                         (65536,os.O_WRONLY))
        for raw in (b"",b"pos: 0\n",b"pos: -1\nflags: 01\n",
                    b"pos: 0\nflags: 09\n",b"pos: 1\npos: 2\nflags: 01\n"):
            with self.assertRaises(probe.Unknown):
                post.fdinfo(raw)

    def test_actual_synthetic_replacement_payload_and_descriptors(self):
        # Use the actual temp fixture functions, not the service or its path.
        # The uid patches in setUp return root; fstat checks use the real owner.
        with tempfile.TemporaryDirectory() as work:
            uid=Path(work).stat().st_uid
            fd=os.open(work,os.O_RDONLY|os.O_DIRECTORY)
            self.addCleanup(os.close,fd)
            pair=fixture.create_pair(fd,fixture.INITIAL,uid)
            self.addCleanup(self.close_pair,pair)
            info=os.fstat(pair[0])
            old=(info.st_dev,info.st_ino,info.st_size,info.st_blocks*512)
            (Path(work)/fixture.NAME).unlink()
            new=fixture.prepare_reopen(fd,pair,uid)
            self.addCleanup(self.close_pair,new)
            # scandir on /proc/self/fd can observe its own transient scan fd.
            # Substitute a stable list of just these two actual FD paths.
            entries=[Mock(name="entry") for _ in new]
            for entry,num in zip(entries,new):
                entry.name=str(num)
                entry.path="/proc/"+str(os.getpid())+"/fd/"+str(num)
            class Entries:
                def __enter__(self):
                    return iter(entries)
                def __exit__(self,*args):
                    pass
            with patch.object(post.os,"scandir",side_effect=lambda path:Entries()):
                key=post.replacement(fd,os.getpid(),uid,info.st_dev,old)
                self.assertNotEqual(key[:2],old[:2])
                self.assertEqual(key[2],post.SIZE)
                with (Path(work)/fixture.NAME).open("r+b") as stream:
                    stream.write(b"wrong")
                with self.assertRaises(probe.Unknown):
                    post.replacement(fd,os.getpid(),uid,info.st_dev,old)

    @staticmethod
    def close_pair(pair):
        for fd in pair:
            os.close(fd)

    def test_baseline_requires_old_inode_and_clear_selected_holders(self):
        with patch.object(helper,"fixture_matches"), \
             patch.object(post,"boot_id",return_value=BOOT), \
             patch.object(post,"service_uid",return_value=UID), \
             patch.object(post,"process_uid"), \
             patch.object(post,"directory",side_effect=directory), \
             patch.object(post,"absent") as absent, \
             patch.object(post,"filesystem",return_value=(SHAPE,100000)), \
             patch.object(probe,"observe_details",return_value=DETAIL), \
             patch.object(holders,"snapshot",return_value=OLD_HOLDERS) as scan:
            self.assertEqual(post.capture(clock=Clock()),BASE)
            self.assertEqual(scan.call_count,2)
            self.assertEqual(absent.call_count,2)
            scan.return_value=({PID:123,43:456},{**OLD_HOLDERS[1],43:(((5,OLD[:2]),),())})
            with self.assertRaises(probe.Unknown):
                post.capture(clock=Clock())

    def test_sample_requires_old_keys_not_new_path_only(self):
        with patch.object(helper,"fixture_matches"), \
             patch.object(post,"boot_id",return_value=BOOT), \
             patch.object(post,"service_uid",return_value=UID), \
             patch.object(post,"process_uid"), \
             patch.object(post,"directory",side_effect=directory), \
             patch.object(post,"replacement",return_value=NEW), \
             patch.object(post,"filesystem",return_value=(SHAPE,99000)), \
             patch.object(probe,"observe_details",return_value=AFTER), \
             patch.object(holders,"snapshot",return_value=NO_HOLDERS) as scan:
            self.assertEqual(post.sample(BASE,200,Clock()),(NEW,99000))
            self.assertEqual(scan.call_count,2)
            self.assertEqual(scan.call_args.args[0],{OLD[:2]:OLD})
            scan.return_value=OLD_HOLDERS
            with self.assertRaises(probe.Unknown):
                post.sample(BASE,200,Clock())

    def test_sample_rejects_reboot_restart_and_fs_change(self):
        with patch.object(helper,"fixture_matches"), \
             patch.object(post,"boot_id",return_value="different"):
            with self.assertRaises(probe.Unknown):
                post.sample(BASE,200,Clock())
        with patch.object(helper,"fixture_matches"), \
             patch.object(post,"boot_id",return_value=BOOT), \
             patch.object(post,"service_uid",return_value=UID), \
             patch.object(probe,"observe_details",return_value=(AFTER[0],((PID,"b"*32),123,DEVICE,(1,2)),{})):
            with self.assertRaises(probe.Unknown):
                post.sample(BASE,200,Clock())
        with patch.object(helper,"fixture_matches"), \
             patch.object(post,"boot_id",return_value=BOOT), \
             patch.object(post,"service_uid",return_value=UID), \
             patch.object(post,"process_uid"), \
             patch.object(post,"directory",side_effect=directory), \
             patch.object(post,"replacement",return_value=NEW), \
             patch.object(post,"filesystem",return_value=((101,4096,10000),99000)), \
             patch.object(probe,"observe_details",return_value=AFTER), \
             patch.object(holders,"snapshot",return_value=NO_HOLDERS):
            with self.assertRaises(probe.Unknown):
                post.sample(BASE,200,Clock())

    def test_successful_selected_observation_negative_zero_positive_delta(self):
        for available in (99000,100000,101000):
            clock=Clock()
            with patch.object(post,"sample",return_value=(NEW,available)) as sample:
                report=post.verify(BASE,clock=clock,sleep=clock.sleep)
            self.assertEqual(sample.call_count,2)
            self.assertEqual(report["available_delta_bytes"],available-100000)
            self.assertEqual(report["space_increased"],available>100000)
            self.assertTrue(report["selected_conditions_observed"])
            self.assertIsNone(report["verification_passed"])
            for name in ("repair_attributed","all_holders_verified","reclaimable_bytes_verified",
                         "approval_granted","apply_enabled"):
                self.assertFalse(report[name])

    def test_changed_new_inode_or_unavailable_second_sample(self):
        for second in (((DEVICE,14,post.SIZE,65536),101000),
                       PermissionError("private"),
                       subprocess.TimeoutExpired("systemctl",5)):
            clock=Clock()
            with patch.object(post,"sample",side_effect=[(NEW,100000),second]):
                report=post.verify(BASE,clock=clock,sleep=clock.sleep)
            self.assertEqual(report["decision"],"unknown")
            self.assertEqual(report["samples_completed"],1)
            self.assertNotIn("available_delta_bytes",report)

    def test_expired_baseline_and_early_wakeup(self):
        clock=Clock()
        clock.now+=post.MAX_BASELINE_AGE+1
        with patch.object(post,"sample",side_effect=AssertionError("not sampled")):
            self.assertEqual(post.verify(BASE,clock=clock,sleep=clock.sleep)["samples_completed"],0)
        clock=Clock()
        with patch.object(post,"sample",return_value=(NEW,100000)):
            self.assertEqual(post.verify(BASE,clock=clock,sleep=lambda _:None)["decision"],"unknown")

    def test_internal_only_and_root_required(self):
        self.assertNotIn("log_reopen_postcheck.py",bundle.MODULES)
        with self.assertRaises(trust.Blocked):
            post.verify({})
        with patch.object(post.os,"getuid",return_value=1001):
            with self.assertRaises(trust.Blocked):
                post.capture()


if __name__=="__main__":
    unittest.main()
