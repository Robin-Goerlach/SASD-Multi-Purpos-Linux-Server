"""Producer and zipapp tests; no actual workspace, sudo or root mutation."""
import contextlib
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import scratch_cleanup as scratch, scratch_producer as producer
from sasd_admin import scratch_target as target, scratch_bundle as bundle, apt_target as trust

class ProducerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory=Path(self.temp.name)
        for name,value in ((scratch.MARKER,scratch.MARKER_BYTES),(scratch.LOCK,b"")):
            path=self.directory/name
            path.write_bytes(value)
            path.chmod(0o600)
        self.fd=os.open(self.directory,os.O_RDONLY|os.O_DIRECTORY)
        self.addCleanup(os.close,self.fd)
        self.dev=os.fstat(self.fd).st_dev
        uid=os.geteuid()
        trust_patch=patch.object(trust,"trusted",side_effect=lambda info,mode=None:
            info.st_uid==uid and not info.st_mode&0o022 and
            (mode is None or info.st_mode&0o7777==mode))
        trust_patch.start()
        self.addCleanup(trust_patch.stop)
        @contextlib.contextmanager
        def fixture():
            with scratch.workspace_lock(self.fd,self.dev) as lock_guard:
                marker=scratch.verify_marker(self.fd,self.dev)
                def guard():
                    lock_guard()
                    scratch.require(scratch.verify_marker(self.fd,self.dev)==marker,"marker_changed")
                yield self.fd,self.dev,guard
        fixture_patch=patch.object(scratch,"locked_workspace",side_effect=fixture)
        fixture_patch.start()
        self.addCleanup(fixture_patch.stop)
        for name in ("getuid","geteuid"):
            mocked=patch.object(producer.os,name,return_value=0)
            mocked.start()
            self.addCleanup(mocked.stop)

    def test_create_and_explicit_release(self):
        with producer.work_file("build-01") as stream:
            stream.write(b"fixture")
            with self.assertRaisesRegex(trust.Blocked,"scratch_busy"):
                with scratch.workspace_lock(self.fd,self.dev):
                    self.fail("producer lock not held")
        self.assertTrue(stream.closed)
        path=self.directory/"work-build-01.tmp"
        self.assertEqual(path.read_bytes(),b"fixture")
        self.assertEqual(path.stat().st_mode&0o777,0o600)
        self.assertFalse((self.directory/"discard-build-01.tmp").exists())
        entries,summary=scratch.plan(self.fd,self.dev,time.time_ns()+scratch.MIN_AGE_NS+10**9)
        self.assertEqual(entries,[])
        self.assertEqual(summary["active_count"],1)
        producer.release("build-01")
        discard=self.directory/"discard-build-01.tmp"
        self.assertFalse(path.exists())
        self.assertEqual(discard.read_bytes(),b"fixture")
        self.assertEqual(discard.stat().st_nlink,1)
        self.assertEqual(scratch.plan(self.fd,self.dev,time.time_ns())[1]["recent_discard_count"],1)
        self.assertEqual(scratch.plan(self.fd,self.dev,time.time_ns()+scratch.MIN_AGE_NS+10**9)[1]["eligible_count"],1)

    def test_failed_write_preserves_active(self):
        with self.assertRaisesRegex(RuntimeError,"fixture"):
            with producer.work_file("failed") as stream:
                stream.write(b"partial")
                raise RuntimeError("fixture")
        self.assertTrue(stream.closed)
        self.assertEqual((self.directory/"work-failed.tmp").read_bytes(),b"partial")
        self.assertFalse((self.directory/"discard-failed.tmp").exists())
        with self.assertRaises(FileExistsError):
            with producer.work_file("failed"):
                self.fail("existing active overwritten")

    def test_no_overwrite_and_invalid_id(self):
        for identity in ("", "../escape", "/absolute", "a/b", "x\n", "a"*121, None):
            with self.assertRaises(trust.Blocked):
                producer.names(identity)
        with producer.work_file("same") as stream:
            stream.write(b"active")
        existing=self.directory/"discard-same.tmp"
        existing.write_bytes(b"existing")
        existing.chmod(0o600)
        with self.assertRaises(trust.Blocked):
            producer.release("same")
        self.assertEqual(existing.read_bytes(),b"existing")
        self.assertEqual((self.directory/"work-same.tmp").read_bytes(),b"active")

    def test_interrupted_publication_blocks_cleanup(self):
        with producer.work_file("interrupted") as stream:
            stream.write(b"fixture")
        with patch.object(producer.os,"unlink",side_effect=OSError("fixture failure")):
            with self.assertRaises(OSError):
                producer.release("interrupted")
        work=self.directory/"work-interrupted.tmp"
        discard=self.directory/"discard-interrupted.tmp"
        self.assertEqual(work.stat().st_ino,discard.stat().st_ino)
        self.assertEqual(work.stat().st_nlink,2)
        with self.assertRaises(trust.Blocked):
            scratch.plan(self.fd,self.dev,time.time_ns()+scratch.MIN_AGE_NS+10**9)
        self.assertEqual(work.read_bytes(),b"fixture")

    def test_nonroot_rejected(self):
        with patch.object(producer.os,"getuid",return_value=1001):
            with self.assertRaisesRegex(trust.Blocked,"root_required"):
                with producer.work_file("denied"):
                    self.fail("nonroot allowed")
            with self.assertRaisesRegex(trust.Blocked,"root_required"):
                producer.release("denied")

class BundleTests(unittest.TestCase):
    def test_reproducible_exact_bundle(self):
        raw=bundle.build()
        self.assertEqual(raw,bundle.build())
        self.assertTrue(raw.startswith(bundle.SHEBANG))
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            self.assertEqual(set(archive.namelist()),{"__main__.py"}|
                             {"sasd_admin/"+name for name in bundle.MODULES})
            self.assertIsNone(archive.testzip())
            self.assertNotIn("sasd_admin/scratch_producer.py",archive.namelist())
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/"scratch-check"
            path.write_bytes(raw)
            for args in (["--apply"],["--check","--apply"],[]):
                result=subprocess.run([sys.executable,"-I","-S",str(path),*args],
                                      capture_output=True,text=True,timeout=10)
                self.assertEqual(result.returncode,3,result.stderr)
                evidence=json.loads(result.stdout)
                self.assertFalse(evidence["changed"])
                self.assertFalse(evidence["apply_enabled"])
                self.assertEqual(evidence["helper_version"],target.VERSION)
            result=subprocess.run([sys.executable,str(path),"--check"],
                                  capture_output=True,text=True,timeout=10)
            self.assertEqual(json.loads(result.stdout)["data"]["reason"],
                             "root_console_isolated_python_required")

    def test_target_check_policy_and_caller(self):
        grant={"account":"ops","uid":1001,"not_before_utc":"2026-12-10T00:00:00Z",
               "expires_at_utc":"2026-12-11T00:00:00Z","trigger_max_available_bytes":100,
               "required_min_available_bytes":200}
        raw=json.dumps({"schema_version":1,"grant":grant}).encode()
        with patch.object(trust,"read_trusted",return_value=raw), \
             patch.object(trust,"parse_policy",return_value=grant), \
             patch.object(scratch,"candidate",return_value={"decision":"candidate","changed":False}) as check:
            self.assertEqual(target.check(("ops",1001))["decision"],"candidate")
            check.assert_called_once_with({"mount":"/","trigger_max_available_bytes":100,
                                           "required_min_available_bytes":200},("ops",1001))
            check.reset_mock()
            with self.assertRaisesRegex(trust.Blocked,"delegated_account_mismatch"):
                target.check(("ops",1002))
            check.assert_not_called()
        with patch.object(trust,"read_trusted",side_effect=[raw,b"changed"]), \
             patch.object(trust,"parse_policy",return_value=grant), \
             patch.object(scratch,"candidate",return_value={"decision":"candidate"}):
            with self.assertRaisesRegex(trust.Blocked,"target_policy_changed"):
                target.check(("ops",1001))

if __name__=="__main__":
    unittest.main()
