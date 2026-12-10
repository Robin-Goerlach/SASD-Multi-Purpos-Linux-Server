"""H06 tests use disposable files only; real unlink/flock, synthetic age/space."""
import fcntl
import json
import os
from pathlib import Path
import tempfile
import time
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import scratch_cleanup as scratch, apt_target as trust, inventory, playbook_catalog
from sasd_admin import apt_workflow

ROOT=Path(__file__).resolve().parents[1]
LIMITS={"mount":"/","trigger_max_available_bytes":100,"required_min_available_bytes":200}
MOUNT="25 1 8:1 / / rw,relatime - ext4 /dev/sda1 rw\n"

class ScratchTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)
        for name,value in ((scratch.MARKER,scratch.MARKER_BYTES),(scratch.LOCK,b""),
                           ("discard-a.tmp",b"old"),("discard-b.tmp",b"old"),
                           ("work-active.tmp",b"active"),("discard-recent.tmp",b"recent")):
            path=self.path/name
            path.write_bytes(value)
            path.chmod(0o600)
        self.now=time.time_ns()+scratch.MIN_AGE_NS+10**9
        os.utime(self.path/"discard-recent.tmp",ns=(self.now,self.now))
        self.fd=os.open(self.path,os.O_RDONLY|os.O_DIRECTORY)
        self.addCleanup(os.close,self.fd)
        self.dev=os.fstat(self.fd).st_dev
        substitute=patch.object(trust,"trusted",side_effect=lambda info,mode=None:
            info.st_uid==os.geteuid() and (mode is None or info.st_mode&0o7777==mode)
            and not info.st_mode&0o022)
        substitute.start()
        self.addCleanup(substitute.stop)

    def test_age_and_selection(self):
        entries,summary=scratch.plan(self.fd,self.dev,self.now)
        self.assertEqual({row[0] for row in entries},{"discard-a.tmp","discard-b.tmp"})
        self.assertEqual(summary["active_count"],1)
        self.assertEqual(summary["recent_discard_count"],1)
        self.assertEqual(summary["eligible_count"],2)
        self.assertEqual(scratch.verify_marker(self.fd,self.dev),
                         trust.fingerprint((self.path/scratch.MARKER).stat()))
        info=(self.path/"discard-a.tmp").stat()
        self.assertTrue(scratch.old(info,max(info.st_atime_ns,info.st_mtime_ns,info.st_ctime_ns)+scratch.MIN_AGE_NS))
        self.assertFalse(scratch.old(info,max(info.st_atime_ns,info.st_mtime_ns,info.st_ctime_ns)+scratch.MIN_AGE_NS-1))

    def test_unsafe_entries_block_entire_plan(self):
        for kind in ("symlink","hardlink","directory","unknown","mode"):
            path=self.path/"discard-extra.tmp"
            if kind=="symlink":
                path.symlink_to(self.path/"work-active.tmp")
            elif kind=="hardlink":
                os.link(self.path/"discard-a.tmp",path)
            elif kind=="directory":
                path.mkdir()
            elif kind=="unknown":
                path=self.path/"unknown.txt"
                path.write_bytes(b"fixture")
                path.chmod(0o600)
            else:
                path.write_bytes(b"fixture")
                path.chmod(0o644)
            with self.subTest(kind=kind),self.assertRaises(trust.Blocked):
                scratch.plan(self.fd,self.dev,self.now)
            if kind=="directory":
                path.rmdir()
            else:
                path.unlink()
            self.assertTrue((self.path/"discard-a.tmp").exists())

    def test_lock_and_marker(self):
        with scratch.workspace_lock(self.fd,self.dev) as guard:
            guard()
            with self.assertRaisesRegex(trust.Blocked,"scratch_busy"):
                with scratch.workspace_lock(self.fd,self.dev):
                    self.fail("duplicate lock acquired")
        with scratch.workspace_lock(self.fd,self.dev):
            pass
        (self.path/scratch.MARKER).write_bytes(b"other")
        with self.assertRaises(trust.Blocked):
            scratch.verify_marker(self.fd,self.dev)

    def test_goal_based_real_unlink_preserves_active(self):
        entries,_=scratch.plan(self.fd,self.dev,self.now)
        with scratch.workspace_lock(self.fd,self.dev) as guard, \
             patch.object(scratch,"available",side_effect=[100,100,250,250]):
            result=scratch.execute_plan(self.fd,self.dev,entries,LIMITS,guard,clock=lambda:self.now)
        self.assertEqual(result["status"],"condition_observed")
        self.assertEqual(result["confirmed_removed_count"],1)
        self.assertFalse((self.path/entries[0][0]).exists())
        for name in (entries[1][0],"work-active.tmp","discard-recent.tmp",scratch.MARKER,scratch.LOCK):
            self.assertTrue((self.path/name).exists())
        measured={"available_bytes":250,"verification_passed":True,"exit_code":0,
                  "host_key_verified":True,"mount":"/","required_min_available_bytes":200}
        self.assertEqual(apt_workflow.completion(result,measured,200)["outcome"],"condition_verified")

    def test_recheck_and_partial_failure(self):
        entries,_=scratch.plan(self.fd,self.dev,self.now)
        with patch.object(scratch,"available",return_value=101):
            result=scratch.execute_plan(self.fd,self.dev,entries,LIMITS,lambda:None,clock=lambda:self.now)
        self.assertEqual(result["status"],"not_needed")
        os.utime(self.path/entries[0][0],ns=(self.now,self.now))
        with patch.object(scratch,"available",return_value=100):
            result=scratch.execute_plan(self.fd,self.dev,entries,LIMITS,lambda:None,clock=lambda:self.now)
        self.assertEqual(result["status"],"blocked")
        self.assertEqual(result["attempted_count"],0)
        # Replan with a later synthetic clock to exercise interruption.
        later=self.now+scratch.MIN_AGE_NS+10**9
        entries,_=scratch.plan(self.fd,self.dev,later)
        unlink=os.unlink
        def fail_second(name,*,dir_fd):
            if name==entries[1][0]:
                raise OSError("fixture failure")
            unlink(name,dir_fd=dir_fd)
        with patch.object(scratch,"available",return_value=100), \
             patch.object(scratch.os,"unlink",side_effect=fail_second):
            result=scratch.execute_plan(self.fd,self.dev,entries,LIMITS,lambda:None,clock=lambda:later)
        self.assertEqual(result["status"],"unknown")
        self.assertEqual(result["confirmed_removed_count"],1)
        self.assertTrue((self.path/"work-active.tmp").exists())

    def test_mounts_and_release_gate(self):
        self.assertEqual(scratch.mount_evidence(MOUNT),("25","8:1","ext4"))
        for path in ("/tmp","/tmp/sasd-remediation","/tmp/sasd-remediation/nested"):
            with self.assertRaises(trust.Blocked):
                scratch.mount_evidence(MOUNT+"26 25 8:1 / "+path+" rw - ext4 /dev/sda1 rw\n")
        for raw in ("",MOUNT+MOUNT,MOUNT.replace("ext4","btrfs"),MOUNT.replace("rw","ro")):
            with self.assertRaises(trust.Blocked):
                scratch.mount_evidence(raw)
        with patch.object(trust,"read_trusted",side_effect=AssertionError("not allowed")):
            with self.assertRaisesRegex(trust.Blocked,"apply_not_released"):
                scratch.candidate(LIMITS,("ops",1001),apply=True)
        self.assertIsNone(json.loads((ROOT/"examples/scratch-target-policy.example.json").read_text())["grant"])
        catalog,blobs=playbook_catalog.load(ROOT)
        identity="maintain/filesystem/tmp-scratch-cleanup"
        tasks=inventory.load_yaml(blobs[identity])[0]["tasks"]
        self.assertFalse(any("become" in task or "ansible.builtin.command" in task for task in tasks))
        self.assertTrue(any("ansible_check_mode" in task.get("ansible.builtin.assert",{}).get("that",[]) for task in tasks))
        self.assertFalse(playbook_catalog.exact(catalog,identity)["execution_enabled"])
        self.assertEqual((ROOT/"examples/sasd-remediation.tmpfiles.conf").read_text(),
                         "d /tmp/sasd-remediation 0700 root root -\n")

if __name__=="__main__":
    unittest.main()
