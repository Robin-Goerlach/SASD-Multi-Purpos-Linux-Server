"""Cgroup observations and interval arithmetic with disposable fixtures."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import cgroupctl as ctl,cgroup_probes as probes,remote,systemctl_tools
from sasd_admin.inventory import InventoryError,serialize

def outcome(report):
    return {"status":"ok","exit_code":0,"data":{"stdout":json.dumps(report),"rc":0}}

class CgroupTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory=Path(self.temp.name)
        self.root=self.directory/"cg"
        self.group=self.root/"system.slice"/"lab.service"
        self.group.mkdir(parents=True)
        self.mount=self.directory/"mountinfo"
        self.mount.write_text("1 0 0:1 / "+str(self.root)+" rw - cgroup2 cgroup rw\n")
        self.path=self.directory/"hosts.yml"
        self.path.write_bytes(serialize({"hosts":{"lab01":{"ansible_host":"192.0.2.1",
            "ansible_user":"ops"}},"children":{}},
            {"off01":{"variables":{"ansible_user":"ops"},"groups":[]}}))
        (self.group/"cpu.stat").write_text("usage_usec 100\nnr_throttled 2\n")
        (self.group/"cpu.max").write_text("50000 100000\n")
        (self.group/"memory.events").write_text("oom 1\noom_kill 0\n")

    def script(self):
        return probes.CG_PROBE.replace('Path("/sys/fs/cgroup")',"Path("+repr(str(self.root))+")").replace(
            'Path("/proc/self/mountinfo")',"Path("+repr(str(self.mount))+")")

    def native(self,command,group):
        run=remote.run_process([sys.executable,"-I","-c",self.script(),command,group],5)
        self.assertEqual(run["rc"],0,run)
        return json.loads(run["stdout"])

    def test_fixture(self):
        for command in probes.CG_COMMANDS:
            group="/" if command in ("list","tree") else "/system.slice/lab.service"
            with patch.object(ctl,"ansible_probe",return_value=outcome(self.native(command,group))):
                result=ctl.execute({},command,30,group)
            if command=="cpu":
                self.assertEqual(result["data"]["fields"]["cpu.stat"]["nr_throttled"],2)
                self.assertEqual(result["data"]["fields"]["cpu.max"]["quota_usec"],50000)
            if command=="oom":
                self.assertEqual(result["data"]["fields"]["memory.events"]["oom_kill"],0)
            if command=="tree":
                self.assertEqual(len(result["data"]["nodes"]),3)
            if command=="io":
                self.assertEqual(result["exit_code"],5)
        self.mount.write_text("1 0 0:1 / "+str(self.root)+" rw - tmpfs tmpfs rw\n")
        self.assertEqual(self.native("info","/")["state"],"unsupported")

    def test_paths_and_symlink(self):
        for bad in ("../etc","/../etc","/system.slice//lab.service","/a/","/a b","/x;id"):
            with self.assertRaises(InventoryError):
                remote.operation_spec("cgroup.cpu",cgroup=bad)
        with self.assertRaises(InventoryError):
            remote.operation_spec("cpu.load",cgroup="/")
        _,spec=remote.operation_spec("cgroup.cpu",cgroup="/system.slice/lab.service")
        self.assertEqual(spec["argv"][-2:],["cpu","/system.slice/lab.service"])
        (self.root/"link").symlink_to(self.group,target_is_directory=True)
        self.assertEqual(self.native("cpu","/link")["state"],"failed")

    def test_cli_and_invalid_data(self):
        with patch.object(ctl,"ansible_probe",side_effect=lambda *a,**k:outcome(
                self.native("cpu","/system.slice/lab.service"))) as probe:
            for args in (["-i",str(self.path),"cpu","lab01"],["cpu","lab01","-i",str(self.path)]):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    rc=ctl.main([*args,"--group","/system.slice/lab.service","--format","json"])
                self.assertEqual(rc,0,out.getvalue())
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(ctl.main(["cpu","off01","-i",str(self.path)]),3)
            self.assertEqual(probe.call_count,2)
        for raw in ("oops","-1","1\n2"):
            with self.assertRaises(remote.RemoteError):
                ctl.field_value("memory.current",raw)
        self.assertEqual(ctl.field_value("memory.max","max"),"max")
        self.assertIsNone(ctl.field_value("memory.max",None))

    def test_sample(self):
        first={"cpu_ticks":[10,0,10,20,0,0,0,0],"ctxt":100,"pswpin":4}
        second={"cpu_ticks":[20,0,20,40,0,0,0,0],"ctxt":120,"pswpin":6}
        report={"elapsed_ns":1000000000,"first":first,"second":second}
        result=ctl.host_sample(json.dumps(report))
        self.assertEqual(result["cpu_percent"]["idle"],50)
        self.assertEqual(result["rates_per_second"]["ctxt"],20)
        self.assertEqual(result["rates_per_second"]["pswpin"],2)
        self.assertIsNone(result["rates_per_second"]["pswpout"])
        second["cpu_ticks"][0]=9
        self.assertFalse(ctl.host_sample(json.dumps(report))["cpu_sample_valid"])
        run=remote.run_process([sys.executable,"-I","-c",probes.HOST_SAMPLE],5)
        self.assertEqual(run["rc"],0,run)
        result=outcome(json.loads(run["stdout"]))
        systemctl_tools.transform("cpu","sample",result)
        self.assertIn("elapsed_seconds",result["data"])

    @unittest.skipUnless(shutil.which("ansible"),"Ansible unavailable")
    def test_native_callback(self):
        with tempfile.TemporaryDirectory() as work:
            directory=Path(work)
            inventory,env=remote.prepare_ansible(directory,remote.select_target(self.path,"lab01"))
            inventory.write_text(json.dumps({"all":{"hosts":{"sasd_target":{
                "ansible_connection":"local","ansible_python_interpreter":sys.executable}}}}))
            module,spec=remote.operation_spec("cgroup.cpu",cgroup="/system.slice/lab.service")
            spec={"argv":spec["argv"].copy()}
            spec["argv"][8]=self.script()
            run=remote.run_process([shutil.which("ansible"),"sasd_target","-i",str(inventory),
                "-c","local","-m",module,"-a",json.dumps(spec)],30,cwd=directory,env=env)
            data=json.loads((directory/"result.json").read_text())
            self.assertEqual(run["rc"],0,run)
            self.assertEqual(json.loads(data["data"]["stdout"])["state"],"ok")

if __name__=="__main__":
    unittest.main()
