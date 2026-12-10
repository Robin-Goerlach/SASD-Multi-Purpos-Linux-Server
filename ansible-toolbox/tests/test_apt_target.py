"""Target helper checks only disposable files and a real local record-lock conflict."""
import contextlib
import io
import json
from datetime import datetime, timezone
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import apt_target as target, apt_preflight

ROOT=Path(__file__).resolve().parents[1]
NOW=datetime(2026,12,10,12,tzinfo=timezone.utc)
GRANT={"account":"ops","uid":1001,"not_before_utc":"2026-12-10T00:00:00Z",
       "expires_at_utc":"2026-12-11T00:00:00Z","trigger_max_available_bytes":100,
       "required_min_available_bytes":200}
OBS={"state":"observed","root_available_bytes":100,"root_filesystem":"ext4",
     "standard_cache":True,"same_root_mount":True,"writable_mount":True,
     "trusted_cache_directory":True,"package_count":2,"package_allocated_bytes":4096,
     "unexpected_entries":0,"partial_inspected":False}

def policy(grant):
    return json.dumps({"schema_version":1,"grant":grant}).encode()

class TargetTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory=Path(self.temp.name)

    def test_policy_default_deny(self):
        self.assertEqual(target.parse_policy(policy(GRANT),NOW),GRANT)
        for raw in (policy(None),(ROOT/"examples/apt-target-policy.example.json").read_bytes(),
                    b'{"schema_version":1,"grant":null,"grant":null}',b'{}',b'x'*16385):
            with self.assertRaises(target.Blocked):
                target.parse_policy(raw,NOW)
        for key,value in (("uid",True),("uid",0),("account","root"),("account","_apt"),
                          ("account","*"),("required_min_available_bytes",100),
                          ("trigger_max_available_bytes",-1),
                          ("expires_at_utc","2027-03-01T00:00:00Z"),
                          ("not_before_utc","2026-12-11T00:00:00Z"),
                          ("expires_at_utc","2026-12-10T12:00:00Z")):
            with self.subTest(key=key),self.assertRaises(target.Blocked):
                target.parse_policy(policy(dict(GRANT,**{key:value})),NOW)

    def test_account_binding(self):
        raw=b"root:x:0:0::/root:/bin/sh\nops:x:1001:1001::/home/ops:/bin/sh\n_apt:x:42:0::/nonexistent:/bin/false\n"
        self.assertEqual(target.local_accounts(raw)["ops"],1001)
        with self.assertRaises(target.Blocked):
            target.local_accounts(raw+b"duplicate:x:1001:1001::/:/bin/sh\n")
        with patch.object(target,"read_trusted",side_effect=[policy(GRANT),raw.replace(b"1001",b"1002")]), \
             patch.object(target,"observe",side_effect=AssertionError("must not observe")):
            with self.assertRaisesRegex(target.Blocked,"target_account_mismatch"):
                target.check(NOW)

    def test_observation_under_locks(self):
        passwd=b"root:x:0:0::/root:/bin/sh\nops:x:1001:1001::/home/ops:/bin/sh\n_apt:x:42:0::/:/bin/false\n"
        held=[]
        @contextlib.contextmanager
        def locks():
            held.append(True)
            try:
                yield
            finally:
                held.pop()
        def partial(uid):
            self.assertEqual(uid,42)
            self.assertEqual(held,[True])
            return True
        with patch.object(target,"read_trusted",side_effect=[policy(GRANT),passwd]), \
             patch.object(target,"observe",return_value=OBS) as observe, \
             patch.object(target,"locking_enabled",return_value=True), \
             patch.object(target,"native_locks",side_effect=locks), \
             patch.object(target,"partial_empty",side_effect=partial):
            data=target.check(NOW)
            self.assertEqual(data["decision"],"candidate")
            self.assertTrue(data["native_locks_obtained_during_check"])
            self.assertTrue(data["partial_empty_at_check"])
            self.assertEqual(observe.call_count,2)
            self.assertEqual(held,[])
        with patch.object(target,"read_trusted",side_effect=[policy(GRANT),passwd]), \
             patch.object(target,"observe",return_value=dict(OBS,same_root_mount=False)), \
             patch.object(target,"native_locks",side_effect=AssertionError("unsafe layout")):
            with self.assertRaisesRegex(target.Blocked,"unsafe_cache_layout"):
                target.check(NOW)

    def test_record_lock_contention_and_release(self):
        lock=self.directory/"lock"
        lock.write_bytes(b"fixture")
        child=subprocess.Popen([sys.executable,"-c",
            "import fcntl,sys; f=open(sys.argv[1],'r+b'); fcntl.lockf(f,fcntl.LOCK_EX); "
            "print('ready',flush=True); sys.stdin.read()",str(lock)],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        try:
            self.assertTrue(select.select([child.stdout],[],[],5)[0])
            self.assertEqual(child.stdout.readline(),b"ready\n")
            # Substitute trust predicate only: real lock and directory FDs.
            with patch.object(target,"trusted",return_value=True):
                with self.assertRaisesRegex(target.Blocked,"native_lock_busy"):
                    with target.native_locks((str(lock),)):
                        self.fail("contended lock acquired")
        finally:
            child.stdin.close()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
            child.stdout.close()
        with patch.object(target,"trusted",return_value=True):
            with target.native_locks((str(lock),)):
                self.assertEqual(lock.read_bytes(),b"fixture")
            self.assertEqual(lock.read_bytes(),b"fixture")
            missing=self.directory/"missing"
            with self.assertRaises(FileNotFoundError):
                with target.native_locks((str(missing),)):
                    self.fail("missing lock created")
            self.assertFalse(missing.exists())
            alias=self.directory/"alias"
            alias.symlink_to(lock)
            with self.assertRaises(OSError):
                with target.native_locks((str(alias),)):
                    self.fail("symlink lock opened")

    def test_fixed_reader_and_partial(self):
        path=self.directory/"policy.json"
        path.write_bytes(policy(GRANT))
        path.chmod(0o600)
        with patch.object(target,"trusted",return_value=True):
            self.assertEqual(target.read_trusted(str(path),16384,0o600),policy(GRANT))
            with self.assertRaises(target.Blocked):
                target.read_trusted(str(path),2,0o600)
            alias=self.directory/"alias"
            alias.symlink_to(path)
            with self.assertRaises(OSError):
                target.read_trusted(str(alias),16384,0o600)
            partial=self.directory/"partial"
            partial.mkdir(mode=0o700)
            with patch.object(target,"CACHE",str(self.directory)):
                # The temporary directory and / must be on the same device
                # for this specific fixture; otherwise skip only this fixture.
                if partial.stat().st_dev!=os.stat("/").st_dev:
                    return
                self.assertTrue(target.partial_empty(os.geteuid()))
                (partial/"download").write_bytes(b"fixture")
                self.assertFalse(target.partial_empty(os.geteuid()))
                self.assertTrue((partial/"download").exists())

    def test_no_apply_and_shared_source(self):
        self.assertIn("def observe():",apt_preflight.TARGET)
        self.assertNotIn("def native_locks(",apt_preflight.TARGET)
        self.assertNotIn("def parse_policy(",apt_preflight.TARGET)
        path=Path(target.__file__)
        for arguments in (["--apply"],["--check","--apply"],[]):
            result=subprocess.run([sys.executable,"-I","-S",str(path),*arguments],
                                  capture_output=True,text=True,timeout=5)
            self.assertEqual(result.returncode,3)
            data=json.loads(result.stdout)
            self.assertFalse(data["changed"])
            self.assertFalse(data["apply_enabled"])
        result=subprocess.run([sys.executable,str(path),"--check"],
                              capture_output=True,text=True,timeout=5)
        self.assertEqual(json.loads(result.stdout)["data"]["reason"],"root_console_isolated_python_required")

    def test_locking_setting(self):
        for raw in (b"",b"NOLOCK=''\n",b"NOLOCK='false'\n",b"NOLOCK='0'\n"):
            with patch.object(target,"bounded_config",return_value=raw):
                self.assertTrue(target.locking_enabled())
        for raw in (b"NOLOCK='true'\n",b"NOLOCK='1'\n",b"unexpected"):
            with patch.object(target,"bounded_config",return_value=raw):
                self.assertFalse(target.locking_enabled())

if __name__=="__main__":
    unittest.main()
