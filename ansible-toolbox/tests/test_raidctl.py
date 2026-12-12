"""MD RAID fixtures; no real arrays are created or modified."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sasd_admin import raidctl, raid_probes, remote
from sasd_admin.inventory import InventoryError, serialize

def outcome(raw):
    return {"status":"ok","exit_code":0,"data":{"stdout":raw,"rc":0}}

class RAIDTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.sysfs = self.directory/"block"
        self.sysfs.mkdir()
        self.mdstat = self.directory/"mdstat"
        self.mdstat.write_text("Personalities : [raid1]\nmd0 : active raid1 sda1[0]\n")
        self.path = self.directory/"hosts.yml"
        self.path.write_bytes(serialize({"hosts":{"lab01":{"ansible_host":"192.0.2.1",
             "ansible_user":"ops"}},"children":{}},
             {"off01":{"variables":{"ansible_user":"ops"},"groups":[]}}))
        for key,value in {"md0/size":"200000", "md0/md/level":"raid1",
            "md0/md/array_state":"active", "md0/md/raid_disks":"2",
            "md0/md/degraded":"1","md0/md/sync_action":"recover",
            "md0/md/sync_completed":"500 / 1000","md0/md/sync_speed":"20",
            "md0/md/mismatch_cnt":"0","md0/md/dev-sda1/state":"in_sync",
            "md0/md/dev-sda1/slot":"0","md0/md/dev-sda1/errors":"0"}.items():
            self.put(key,value)

    def put(self,name,value):
        path=self.sysfs/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(value+"\n")

    def native(self):
        script=raid_probes.RAID_PROBE.replace('Path("/sys/block")', "Path("+repr(str(self.sysfs))+")").replace(
            'Path("/proc/mdstat")', "Path("+repr(str(self.mdstat))+")")
        run=remote.run_process([sys.executable,"-I","-c",script],5)
        self.assertEqual(run["rc"],0,run)
        return run["stdout"]

    def test_views(self):
        report=raidctl.parse(self.native())
        self.assertTrue(report["array_names_consistent"])
        for command in raidctl.DESCRIPTIONS:
            result=raidctl.view(command,report,"md0")
            self.assertFalse(result["health_verified"])
        self.assertTrue(raidctl.view("degraded",report)["arrays"][0]["degraded"])
        self.assertEqual(raidctl.view("rebuild",report)["arrays"][0]["progress"]["percent"],50)
        self.assertEqual(raidctl.view("capacity",report)["arrays"][0]["size_bytes"],102400000)
        self.assertEqual(raidctl.view("errors",report)["arrays"][0]["members"][0]["read_errors"],0)
        self.assertEqual(raidctl.view("members",report)["arrays"][0]["members"][0]["state"],"in_sync")
        with self.assertRaises(remote.RemoteError):
            raidctl.view("status",report,"md99")

    def test_missing_and_changing_evidence(self):
        (self.sysfs/"md0/md/degraded").unlink()
        report=raidctl.parse(self.native())
        self.assertIsNone(raidctl.view("degraded",report)["arrays"][0]["degraded"])
        self.mdstat.write_text("md1 : active raid1 sdb1[0]\n")
        with patch.object(raidctl,"ansible_probe",return_value=outcome(self.native())):
            self.assertEqual(raidctl.execute({},"list",30)["exit_code"],7)
        self.mdstat.unlink()
        with patch.object(raidctl,"ansible_probe",return_value=outcome(self.native())):
            self.assertEqual(raidctl.execute({},"list",30)["exit_code"],5)
        self.put("md0/md/raid_disks","3 (2)")
        self.assertGreater(raidctl.parse(self.native())["read_errors"],0)

    def test_empty_and_malformed(self):
        shutil.rmtree(self.sysfs/"md0")
        self.mdstat.write_text("Personalities : [raid1]\nunused devices: <none>\n")
        report=raidctl.parse(self.native())
        self.assertEqual(report["arrays"],[])
        self.assertTrue(report["array_names_consistent"])
        for raw in ("{}", "[]", "not json"):
            with self.assertRaises(remote.RemoteError):
                raidctl.parse(raw)
        for raw in ("2 / 1","1 / 0","bad"):
            with self.assertRaises(remote.RemoteError):
                raidctl.progress(raw)
        self.assertIsNone(raidctl.progress("none"))

    def test_cli_and_fixed_operation(self):
        module,spec=remote.operation_spec("raid.observe")
        self.assertEqual(module,"ansible.builtin.command")
        self.assertEqual(spec["argv"][5:8],["python3","-I","-c"])
        with self.assertRaises(InventoryError):
            remote.operation_spec("raid.observe",device="/dev/md0")
        raw=self.native()
        with patch.object(raidctl,"ansible_probe",side_effect=lambda *a:outcome(raw)) as probe:
            for args in (["-i",str(self.path),"status","lab01"],["status","lab01","-i",str(self.path)]):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    rc=raidctl.main([*args,"--array","md0","--format","json"])
                self.assertEqual(rc,0,out.getvalue())
                self.assertEqual(json.loads(out.getvalue())["array"],"md0")
            for host,array in (("off01","md0"),("lab01","/dev/md0"),("lab01","*")):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(raidctl.main(["status",host,"-i",str(self.path),"--array",array]),3)
            self.assertEqual(probe.call_count,2)

    @unittest.skipUnless(shutil.which("ansible"),"Ansible unavailable")
    def test_native_local_callback(self):
        # Use the same fixed helper with disposable sysfs/procfs fixtures.
        with tempfile.TemporaryDirectory() as work:
            directory=Path(work)
            inventory,env=remote.prepare_ansible(directory,remote.select_target(self.path,"lab01"))
            inventory.write_text(json.dumps({"all":{"hosts":{"sasd_target":{
                "ansible_connection":"local","ansible_python_interpreter":sys.executable}}}}))
            module,spec=remote.operation_spec("raid.observe")
            spec={"argv":spec["argv"].copy()}
            spec["argv"][-1]=spec["argv"][-1].replace('Path("/sys/block")',
                "Path("+repr(str(self.sysfs))+")").replace('Path("/proc/mdstat")',
                "Path("+repr(str(self.mdstat))+")")
            run=remote.run_process([shutil.which("ansible"),"sasd_target","-i",str(inventory),
                "-c","local","-m",module,"-a",json.dumps(spec)],30,cwd=directory,env=env)
            data=json.loads((directory/"result.json").read_text())
            self.assertEqual(run["rc"],0,run)
            self.assertEqual(raidctl.parse(data["data"]["stdout"])["arrays"][0]["array"],"md0")

if __name__ == "__main__":
    unittest.main()
