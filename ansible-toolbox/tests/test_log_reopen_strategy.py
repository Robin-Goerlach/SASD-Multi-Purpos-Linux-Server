"""H15 one-shot fixture reopen tests; temporary data only, no signals sent."""
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import log_reopen_strategy as strategy, apt_target as trust
from sasd_admin import log_reopen_bundle as bundle, log_reopen_probe as probe
from test_log_reopen import REPORT
from test_log_reopen_helper import REFERENCES

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("h15_fixture",ROOT/"lab/h15/log-reopen-lab.py")
fixture=importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class FixtureTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)
        self.directory=os.open(self.path,os.O_RDONLY|os.O_DIRECTORY)
        self.addCleanup(os.close,self.directory)
        self.uid=os.geteuid()
        self.old=fixture.create_pair(self.directory,fixture.INITIAL,self.uid)
        self.addCleanup(self.close_pair,self.old)

    @staticmethod
    def close_pair(pair):
        for fd in pair:
            os.close(fd)

    def test_prepare_new_inode_before_releasing_old(self):
        old=fixture.pair_identity(*self.old,self.uid,1)
        (self.path/fixture.NAME).unlink()
        new=fixture.prepare_reopen(self.directory,self.old,self.uid)
        self.addCleanup(self.close_pair,new)
        self.assertNotEqual(old,fixture.pair_identity(*new,self.uid,1))
        self.assertEqual(fixture.pair_identity(*self.old,self.uid,0),old)
        self.assertEqual((self.path/fixture.NAME).stat().st_size,fixture.SIZE)
        self.assertTrue((self.path/fixture.NAME).read_bytes().startswith(fixture.REOPENED))

    def test_linked_old_log_refuses_reopen(self):
        with self.assertRaises(fixture.Refused):
            fixture.prepare_reopen(self.directory,self.old,self.uid)
        self.assertTrue((self.path/fixture.NAME).read_bytes().startswith(fixture.INITIAL))

    def test_existing_replacement_never_overwritten(self):
        path=self.path/fixture.NAME
        path.unlink()
        path.write_bytes(b"untouched")
        with self.assertRaises(FileExistsError):
            fixture.prepare_reopen(self.directory,self.old,self.uid)
        self.assertEqual(path.read_bytes(),b"untouched")
        fixture.pair_identity(*self.old,self.uid,0)

    def test_symlink_never_followed_or_overwritten(self):
        path=self.path/fixture.NAME
        path.unlink()
        other=self.path/"other"
        other.write_bytes(b"untouched")
        path.symlink_to(other)
        with self.assertRaises(FileExistsError):
            fixture.prepare_reopen(self.directory,self.old,self.uid)
        self.assertEqual(other.read_bytes(),b"untouched")
        self.assertTrue(path.is_symlink())
        fixture.pair_identity(*self.old,self.uid,0)

    def test_failed_sync_keeps_old_handles_and_new_artifact(self):
        (self.path/fixture.NAME).unlink()
        with patch.object(fixture.os,"fsync",side_effect=OSError("test failure")):
            with self.assertRaises(OSError):
                fixture.prepare_reopen(self.directory,self.old,self.uid)
        fixture.pair_identity(*self.old,self.uid,0)
        self.assertTrue((self.path/fixture.NAME).exists())

    def test_one_request_even_after_failure(self):
        request=fixture.Request()
        self.assertFalse(request.take())
        request.receive(None,None)
        request.receive(None,None)
        self.assertTrue(request.take())
        request.receive(None,None)
        self.assertFalse(request.take())


class StrategyTests(unittest.TestCase):
    def setUp(self):
        self.review=dict.fromkeys(strategy.REVIEW_FIELDS,True)

    def test_fixed_profile_and_no_dispatch(self):
        result=strategy.assess(probe.UNIT,REPORT,REFERENCES,self.review)
        self.assertEqual(result["decision"],"review_candidate_only")
        self.assertFalse(result["approval_granted"])
        self.assertFalse(result["native_dispatch_available"])
        self.assertFalse(result["all_holders_verified"])
        self.assertGreater(len(result["remaining_release_gates"]),0)
        self.assertNotIn("log_reopen_strategy.py",bundle.MODULES)
        with self.assertRaises(trust.Blocked):
            strategy.describe("nginx.service")
        with self.assertRaises(trust.Blocked):
            strategy.require_release()
        with patch.object(strategy,"APPLY_ENABLED",True):
            with self.assertRaises(trust.Blocked):
                strategy.require_release()

    def test_each_review_requirement_blocks(self):
        for name in strategy.REVIEW_FIELDS:
            with self.subTest(name=name):
                result=strategy.assess(probe.UNIT,REPORT,REFERENCES,{**self.review,name:False})
                self.assertEqual(result["decision"],"blocked")
                self.assertIn(name,result["blockers"])
        with self.assertRaises(trust.Blocked):
            strategy.assess(probe.UNIT,REPORT,REFERENCES,{**self.review,"incident_cleared":1})

    def test_unexpected_reference_shapes_block(self):
        for change in ({"other_fd_count":1},{"main_mapping_count":1},
                       {"holder_process_count":2},{"snapshot_unchanged":False},
                       {"main_fd_count":True},{"scope":"all_kernel_references"}):
            result=strategy.assess(probe.UNIT,REPORT,{**REFERENCES,**change},self.review)
            self.assertEqual(result["decision"],"blocked")
        result=strategy.assess(probe.UNIT,{**REPORT,"matching_descriptors":3},REFERENCES,self.review)
        self.assertEqual(result["decision"],"blocked")


if __name__=="__main__":
    unittest.main()
