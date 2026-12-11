"""Independent RPM strategy and selected metadata postconditions."""
from dataclasses import replace
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import apt_target as trust, rpm_cache_target as native
from sasd_admin import rpm_cache_postcheck as post, rpm_cache_strategy as strategy
from sasd_admin import rpm_cache_bundle as bundle

ROW=(8,12,stat.S_IFREG|0o644,0,1,4096,8,1,1)
OTHER=(8,13,stat.S_IFREG|0o644,0,1,4096,8,1,1)
BASE=post.Snapshot("dnf",("identity",),(((8,12),ROW),((8,13),OTHER)),
                   (("protected",),),100000,100)
AFTER=replace(BASE,packages=(((8,13),OTHER),),available=200000)


class Clock:
    def __init__(self):
        self.now=100
    def __call__(self):
        return self.now
    def sleep(self,seconds):
        self.now+=seconds


class StrategyTests(unittest.TestCase):
    def test_exact_profiles_and_no_dispatch(self):
        for provider,command in (("dnf","dnf clean packages"),("zypper","zypper clean")):
            value=strategy.assess(provider,dict.fromkeys(strategy.REVIEW_FIELDS,True))
            self.assertEqual(value["documented_command_reference"],command)
            self.assertEqual(value["decision"],"review_candidate_only")
            self.assertFalse(value["apply_enabled"])
            self.assertFalse(value["native_dispatch_available"])
            self.assertIsNone(value["verification_passed"])
        for provider in ("apt","dnf5","other"):
            with self.assertRaises(trust.Blocked):
                strategy.describe(provider)
        with self.assertRaises(trust.Blocked):
            strategy.require_release()
        self.assertNotIn("rpm_cache_postcheck.py",bundle.MODULES)
        self.assertNotIn("rpm_cache_strategy.py",bundle.MODULES)

    def test_review_fields_are_all_mandatory(self):
        review=dict.fromkeys(strategy.REVIEW_FIELDS,True)
        for key in review:
            value=strategy.assess("dnf",{**review,key:False})
            self.assertEqual(value["blockers"],[key])
            self.assertEqual(value["decision"],"blocked")
        for invalid in ({**review,"extra":True},{**review,"offline_recovery_reviewed":1},{}):
            with self.assertRaises(trust.Blocked):
                strategy.assess("dnf",invalid)


class PostcheckTests(unittest.TestCase):
    def test_exact_skip_boundaries(self):
        self.assertTrue(post.skip_packages("dnf","/var/cache/dnf",("repo","packages")))
        self.assertFalse(post.skip_packages("dnf","/var/cache/dnf",("packages",)))
        self.assertFalse(post.skip_packages("dnf","/etc/dnf",("repo","packages")))
        self.assertTrue(post.skip_packages("zypper","/var/cache/zypp",("packages",)))
        for parts in (("raw",),("solv",),("other","packages")):
            self.assertFalse(post.skip_packages("zypper","/var/cache/zypp",parts))

    def test_real_tree_package_exclusion_and_metadata_changes(self):
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)
            (folder/"packages").mkdir()
            (folder/"packages"/"test.rpm").write_bytes(b"synthetic")
            (folder/"raw").mkdir()
            (folder/"solv").mkdir()
            fd=os.open(folder,os.O_RDONLY|os.O_DIRECTORY)
            self.addCleanup(os.close,fd)
            device=os.fstat(fd).st_dev
            def snapshot():
                return post.protected_tree(fd,device,10,lambda:0,lambda p:p==("packages",),[0])
            with patch.object(native,"trusted_dir",side_effect=lambda info,dev:
                              stat.S_ISDIR(info.st_mode) and info.st_dev==dev):
                before=snapshot()
                (folder/"packages"/"test.rpm").unlink()
                self.assertEqual(before,snapshot())
                (folder/"raw"/"new-directory").mkdir()
                self.assertNotEqual(before,snapshot())
                (folder/"solv"/"unsafe").symlink_to("/nonexistent")
                with self.assertRaises(native.Unknown):
                    snapshot()

    def test_scope_and_budget_denial(self):
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)
            (folder/"one").mkdir()
            fd=os.open(folder,os.O_RDONLY|os.O_DIRECTORY)
            self.addCleanup(os.close,fd)
            device=os.fstat(fd).st_dev
            with patch.object(native,"trusted_dir",return_value=True):
                for key in ("MAX_ENTRIES","MAX_DEPTH"):
                    with patch.object(post,key,0),self.assertRaises(native.Unknown):
                        post.protected_tree(fd,device,10,lambda:0,lambda p:False,[0])

    def test_selected_success_and_separate_space_condition(self):
        value=post.classify(BASE,AFTER,180000)
        self.assertEqual(value["decision"],"selected_conditions_observed")
        self.assertEqual(value["observed_package_count_reduction"],1)
        self.assertEqual(value["available_delta_bytes"],100000)
        self.assertEqual(value["allocated_before_bytes"],8192)
        self.assertEqual(value["allocated_after_bytes"],4096)
        self.assertIsNone(value["verification_passed"])
        self.assertFalse(value["repair_attributed"])
        self.assertFalse(value["all_protected_state_verified"])
        self.assertEqual(post.classify(BASE,replace(AFTER,available=90000),180000)["decision"],
                         "space_condition_not_met")
        self.assertEqual(post.classify(BASE,replace(BASE,available=300000),180000)["decision"],
                         "no_package_progress")
        # A threshold can be satisfied even with a negative signed delta.
        value=post.classify(BASE,replace(AFTER,available=90000),80000)
        self.assertTrue(value["space_condition_met"])
        self.assertLess(value["available_delta_bytes"],0)

    def test_changed_protection_identity_and_unexpected_packages(self):
        for after,decision in (
                (replace(AFTER,identity=("new",)),"identity_changed"),
                (replace(AFTER,provider="zypper"),"identity_changed"),
                (replace(AFTER,protected=(("changed",),)),"protected_metadata_changed"),
                (replace(AFTER,packages=(((8,99),ROW),)),"package_scope_changed"),
                (replace(AFTER,packages=(((8,13),ROW),)),"package_scope_changed")):
            value=post.classify(BASE,after,180000)
            self.assertEqual(value["decision"],decision)
            self.assertFalse(value["selected_conditions_observed"])
            self.assertNotIn("available_delta_bytes",value)

    def test_consistent_capture_and_two_round_verification(self):
        clock=Clock()
        with patch.object(post.os,"getuid",return_value=0), \
             patch.object(post.os,"geteuid",return_value=0), \
             patch.object(post,"once",side_effect=[BASE,BASE]):
            self.assertEqual(post.capture("dnf",clock=clock),BASE)
        with patch.object(post.os,"getuid",return_value=0), \
             patch.object(post.os,"geteuid",return_value=0), \
             patch.object(post,"capture",side_effect=[AFTER,AFTER]) as capture:
            value=post.verify(BASE,180000,clock=clock,sleep=clock.sleep)
        self.assertEqual(capture.call_count,2)
        self.assertEqual(value["samples_completed"],2)
        self.assertTrue(value["selected_conditions_observed"])
        self.assertFalse(value["apply_enabled"])

    def test_stale_changed_and_missing_observation(self):
        for baseline,rows in ((replace(BASE,captured_at=-1000),[]),
                               (BASE,[AFTER,replace(AFTER,protected=(("new",),))]),
                               (BASE,[AFTER,PermissionError("private")])):
            clock=Clock()
            with patch.object(post.os,"getuid",return_value=0), \
                 patch.object(post.os,"geteuid",return_value=0), \
                 patch.object(post,"capture",side_effect=rows):
                value=post.verify(baseline,180000,clock=clock,sleep=clock.sleep)
            self.assertEqual(value["decision"],"unknown")
            self.assertFalse(value["selected_conditions_observed"])

    def test_root_boundary(self):
        with patch.object(post.os,"getuid",return_value=1000):
            with self.assertRaises(trust.Blocked):
                post.capture("dnf")


if __name__=="__main__":
    unittest.main()
