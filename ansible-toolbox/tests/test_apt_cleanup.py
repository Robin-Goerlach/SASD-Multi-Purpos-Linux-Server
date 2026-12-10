"""Cleanup candidate uses only temporary fixtures; no real APT cache touched."""
import os
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import apt_cleanup as cleanup, apt_postcheck as post, apt_target as target
from sasd_admin import remote, inventory

CONSTRAINTS={"mount":"/","trigger_max_available_bytes":100,"required_min_available_bytes":200}
KEY="fixture-not-used-by-mocked-transport"

class CleanupTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)
        (self.path/"partial").mkdir()
        (self.path/"lock").write_bytes(b"lock")
        for name in ("a_1_all.deb","b_1_all.deb"):
            (self.path/name).write_bytes(b"fixture")
        self.fd=os.open(self.path,os.O_RDONLY|os.O_DIRECTORY)
        self.addCleanup(os.close,self.fd)
        self.dev=os.fstat(self.fd).st_dev
        # The test runner need not be root. Only substitute the ownership
        # predicate; all real inode/type/link/device checks remain.
        trust=patch.object(target,"trusted",side_effect=lambda info,mode=None:
            info.st_uid==os.geteuid() and not info.st_mode&0o022)
        trust.start()
        self.addCleanup(trust.stop)

    def test_release_gate(self):
        with patch.object(target,"read_trusted",side_effect=AssertionError("not allowed")):
            with self.assertRaisesRegex(target.Blocked,"apply_not_released"):
                cleanup.candidate(CONSTRAINTS,("ops",1001))

    def test_plan_rejects_unexpected_entries_before_mutation(self):
        for kind in ("symlink","hardlink","directory","unexpected"):
            path=self.path/"extra.deb"
            if kind=="symlink":
                path.symlink_to(self.path/"lock")
            elif kind=="hardlink":
                os.link(self.path/"a_1_all.deb",path)
            elif kind=="directory":
                path.mkdir()
            else:
                path=self.path/"other.txt"
                path.write_bytes(b"fixture")
            with self.subTest(kind=kind),self.assertRaises(target.Blocked):
                cleanup.plan(self.fd,self.dev)
            if kind=="directory":
                path.rmdir()
            else:
                path.unlink()
            self.assertTrue((self.path/"a_1_all.deb").exists())
            self.assertTrue((self.path/"b_1_all.deb").exists())

    def test_real_fixture_unlink_stops_at_goal(self):
        entries=cleanup.plan(self.fd,self.dev)
        self.assertEqual(len(entries),2)
        with patch.object(cleanup,"available",side_effect=[100,100,250,250]):
            result=cleanup.execute_plan(self.fd,self.dev,entries,CONSTRAINTS,lambda:None)
        self.assertEqual(result["status"],"condition_observed")
        self.assertEqual(result["confirmed_removed_count"],1)
        self.assertTrue(result["changed"])
        self.assertTrue(result["condition_met"])
        self.assertIsNone(result["verification_passed"])
        self.assertFalse((self.path/entries[0][0]).exists())
        self.assertTrue((self.path/entries[1][0]).exists())
        self.assertEqual((self.path/"lock").read_bytes(),b"lock")
        self.assertTrue((self.path/"partial").is_dir())

    def test_not_needed_and_changed_inode(self):
        entries=cleanup.plan(self.fd,self.dev)
        with patch.object(cleanup,"available",return_value=101):
            result=cleanup.execute_plan(self.fd,self.dev,entries,CONSTRAINTS,lambda:None)
        self.assertEqual(result["status"],"not_needed")
        self.assertFalse(result["changed"])
        path=self.path/entries[0][0]
        path.write_bytes(b"changed")
        with patch.object(cleanup,"available",return_value=100):
            result=cleanup.execute_plan(self.fd,self.dev,entries,CONSTRAINTS,lambda:None)
        self.assertEqual(result["status"],"blocked")
        self.assertEqual(result["attempted_count"],0)
        self.assertTrue(path.exists())

    def test_partial_failure_is_unknown(self):
        entries=cleanup.plan(self.fd,self.dev)
        unlink=os.unlink
        def fail_second(name,*,dir_fd):
            if name==entries[1][0]:
                raise OSError("fixture failure")
            unlink(name,dir_fd=dir_fd)
        with patch.object(cleanup,"available",return_value=100), \
             patch.object(cleanup.os,"unlink",side_effect=fail_second):
            result=cleanup.execute_plan(self.fd,self.dev,entries,CONSTRAINTS,lambda:None)
        self.assertEqual(result["status"],"unknown")
        self.assertEqual(result["attempted_count"],2)
        self.assertEqual(result["confirmed_removed_count"],1)
        self.assertTrue(result["changed"])
        self.assertIsNone(result["after_available_bytes"])
        self.assertTrue((self.path/entries[1][0]).exists())

    def test_no_improvement_and_independent_result(self):
        entries=cleanup.plan(self.fd,self.dev)
        with patch.object(cleanup,"available",return_value=100):
            result=cleanup.execute_plan(self.fd,self.dev,entries,CONSTRAINTS,lambda:None)
        self.assertEqual(result["status"],"no_improvement")
        self.assertEqual(result["confirmed_removed_count"],2)
        self.assertEqual(post.classify(result,{"verification_passed":False}),"no_improvement")
        self.assertEqual(post.classify(result,{"verification_passed":None}),"unknown")
        self.assertEqual(post.classify({"status":"unknown"},{"verification_passed":True}),"unknown")
        self.assertEqual(post.classify({"status":"condition_observed"},{"verification_passed":True}),
                         "condition_verified")

    def test_pinned_independent_postcheck(self):
        raw="Filesystem 1-blocks Used Available Capacity Mounted on\n/dev/sda1 1000 750 250 75% /\n"
        with patch.object(remote,"ansible_probe",return_value={"exit_code":0,
                "data":{"stdout":raw,"stderr":""}}) as probe:
            result=post.run({"user":"ops"},200,30,host_key=KEY)
            self.assertTrue(result["verification_passed"])
            self.assertEqual(result["available_bytes"],250)
            self.assertFalse(post.run({"user":"ops"},300,30,host_key=KEY)["verification_passed"])
            self.assertEqual(probe.call_args.kwargs["host_key"],KEY)
        with patch.object(remote,"ansible_probe",return_value={"exit_code":4,"data":{}}):
            self.assertIsNone(post.run({},200,30,host_key=KEY)["verification_passed"])
        with patch.object(remote,"ansible_probe",return_value={"exit_code":0,
                "data":{"stdout":raw,"stderr":"PRIVATE"}}):
            self.assertIsNone(post.run({},200,30,host_key=KEY)["verification_passed"])
        with patch.object(remote,"ansible_probe",return_value={"exit_code":0,
                "data":{"stdout":"malformed","stderr":""}}):
            with self.assertRaises(remote.RemoteError):
                post.run({},200,30,host_key=KEY)
        module,spec=remote.operation_spec("maintenance.apt-postcheck")
        self.assertEqual(module,"ansible.builtin.command")
        self.assertEqual(spec["argv"][5:],["/usr/bin/df","--local","-P","-B1","--","/"])
        with patch.object(remote,"executable",side_effect=AssertionError("no dispatch")):
            with self.assertRaises(inventory.InventoryError):
                remote.ansible_probe({},"maintenance.apt-postcheck",30)

if __name__=="__main__":
    unittest.main()
