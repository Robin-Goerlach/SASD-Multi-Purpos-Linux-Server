"""APT candidate observations, policy gate and future postcondition fixtures."""
import base64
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
from sasd_admin import apt_preflight as apt, inventory, maintenance_policy, playbook_catalog, playbookctl, remote

from sasd_admin import host_pin
KEY=base64.b64encode(host_pin.WIRE_PREFIX+b"x"*32).decode("ascii")

ROOT=Path(__file__).resolve().parents[1]
CONSTRAINTS={"mount":"/","trigger_max_available_bytes":100,"required_min_available_bytes":200}
OBS={"state":"observed","root_available_bytes":100,"root_filesystem":"ext4",
     "standard_cache":True,"same_root_mount":True,"writable_mount":True,
     "trusted_cache_directory":True,"package_count":2,"package_allocated_bytes":4096,
     "unexpected_entries":0,"partial_inspected":False}
ROOT_MOUNT="25 1 8:1 / / rw,relatime - ext4 /dev/sda1 rw\n"
GRANT={"policy_matched":True,"approval_granted":False,"execution_enabled":False,
       "privileges_verified":False,"preconditions_verified":False,"verification_passed":None,
       "constraints":CONSTRAINTS,"_host_key":KEY,"host_key_verified":False}

def outcome(data,code=0,stderr=""):
    return {"exit_code":code,"status":"ok" if code==0 else "failed",
            "data":{"stdout":json.dumps(data),"stderr":stderr,"rc":0}}

class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory=Path(self.temp.name)
        self.path=self.directory/"hosts.yml"
        self.path.write_bytes(inventory.serialize({"hosts":{"lab01":{"ansible_host":"192.0.2.10",
            "ansible_user":"ops"},"outside":{"ansible_user":"ops"}},
            "children":{"sasd_targets":{"hosts":{"lab01":None}}}},{}))

    def test_decisions(self):
        self.assertEqual(apt.assess(apt.decode(json.dumps(OBS)),CONSTRAINTS)["decision"],"candidate")
        self.assertEqual(apt.assess(dict(OBS,root_available_bytes=101),CONSTRAINTS)["decision"],"not_needed")
        self.assertEqual(apt.assess(dict(OBS,package_count=0,package_allocated_bytes=0),CONSTRAINTS)["decision"],
                         "no_visible_reclaimable_packages")
        for changed in ({"root_filesystem":"btrfs"},{"same_root_mount":False},{"standard_cache":False},
                        {"writable_mount":False},{"trusted_cache_directory":False},{"unexpected_entries":1}):
            self.assertEqual(apt.assess(dict(OBS,**changed),CONSTRAINTS)["decision"],"blocked")
        self.assertEqual(apt.assess({"state":"unsupported"},CONSTRAINTS)["decision"],"unknown")
        for changed in ({"state":[]},{"package_count":True},{"package_allocated_bytes":-1},
                        {"unexpected_entries":4096},{"partial_inspected":True},{"extra":"PRIVATE"}):
            with self.assertRaises(remote.RemoteError):
                apt.decode(json.dumps(dict(OBS,**changed)))
        with self.assertRaises(remote.RemoteError):
            apt.decode('{"state":"unsupported","state":"observed"}')

    def test_target_mounts(self):
        ns={"__name__":"fixture"}
        exec(apt.TARGET,ns)
        parse=ns["mount_evidence"]
        self.assertEqual(parse(ROOT_MOUNT),("ext4",True,True))
        self.assertEqual(parse(ROOT_MOUNT.replace("rw,relatime","ro,relatime")),("ext4",True,False))
        for path in ("/var","/var/cache/apt/archives","/var/cache/apt/archives/partial"):
            self.assertEqual(parse(ROOT_MOUNT+"26 25 8:1 / "+path+" rw - ext4 /dev/sda1 rw\n")[1],False)
        self.assertTrue(parse(ROOT_MOUNT+"26 25 8:2 / /home rw - ext4 /dev/sda2 rw\n")[1])
        for raw in ("",ROOT_MOUNT+ROOT_MOUNT,"bad"):
            with self.assertRaises(ValueError):
                parse(raw)
        module,args=remote.operation_spec("maintenance.apt-preflight")
        self.assertEqual(module,"ansible.builtin.command")
        self.assertEqual(args["argv"][5:8],["/usr/bin/python3","-I","-c"])
        self.assertEqual(args["argv"][-1],apt.TARGET)

    def test_target_fixture_no_mutation(self):
        # Substitute only fixed paths into the read-only embedded program.
        # All files, including the fake apt-config, are in a disposable tree.
        cache=self.directory/"archives"
        cache.mkdir()
        (cache/"partial").mkdir()
        (cache/"package.deb").write_bytes(b"fixture")
        (cache/"lock").write_bytes(b"")
        (self.directory/"release").write_text('ID=debian\nVERSION_ID="12"\n')
        (self.directory/"mountinfo").write_text(ROOT_MOUNT)
        fake=self.directory/"apt-config"
        fake.write_text("#!"+sys.executable+"\nprint(\"ARCHIVES='/var/cache/apt/archives/'\")\n")
        fake.chmod(0o700)
        ns={"__name__":"fixture"}
        script=apt.TARGET.replace('"/etc/os-release"',repr(str(self.directory/"release"))).replace(
            '"/proc/self/mountinfo"',repr(str(self.directory/"mountinfo")))
        exec(script,ns)
        ns["APT_CONFIG"]=str(fake)
        # Keep standard APT path literal in config comparison; replace only
        # directory/scan inputs. Ownership trust is separately tested.
        ns["CACHE"]=str(cache)
        ns["directory"]=lambda path: True
        real_stat=ns["os"].stat
        from types import SimpleNamespace
        def stat_fixture(path,*args,**kwargs):
            info=real_stat(path,*args,**kwargs)
            return SimpleNamespace(st_dev=real_stat(cache).st_dev) if path=="/" else info
        with patch.object(ns["os"],"stat",side_effect=stat_fixture):
            # Real files owned by nonroot CI account are intentionally
            # rejected as unexpected, not counted as trusted root packages.
            data=ns["observe"]()
        self.assertEqual(data["state"],"observed")
        self.assertEqual(data["package_count"]+data["unexpected_entries"],1)
        self.assertTrue((cache/"package.deb").exists())
        self.assertFalse(data["partial_inspected"])
        fake.write_text("#!"+sys.executable+"\nprint(\"ARCHIVES='/other/'\")\n")
        self.assertFalse(ns["apt_config"]())

    def call(self,*args):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code=playbookctl.main(["--source-root",str(ROOT),*args,"--format","json"])
        result=json.loads(out.getvalue())
        self.assertEqual(code,result["exit_code"])
        self.assertFalse(result["changed"])
        self.assertFalse(result["execution_enabled"])
        return result

    def test_cli_policy_and_failure(self):
        with patch.object(maintenance_policy,"load",return_value=([],"a"*64)), \
             patch.object(maintenance_policy,"evaluate",side_effect=lambda *a:dict(GRANT)), \
             patch.object(remote,"ansible_probe",return_value=outcome(OBS)) as probe:
            args=["precheck",apt.ID,"lab01","-i",str(self.path),"--confirm-precheck"]
            result=self.call(*args)
            self.assertEqual(result["status"],"planned")
            self.assertEqual(result["data"]["decision"],"candidate")
            self.assertFalse(result["data"]["approval_granted"])
            self.assertFalse(result["data"]["preconditions_verified"])
            self.assertTrue(result["dispatch_attempted"])
            self.assertTrue(result["target_contacted"])
            probe.assert_called_once()
            self.assertEqual(probe.call_args.kwargs["host_key"],KEY)
            self.assertTrue(result["data"]["host_key_verified"])
            self.assertNotIn(KEY,json.dumps(result))
            probe.reset_mock()
            self.assertEqual(self.call(*args,"--timeout","0")["exit_code"],3)
            self.assertEqual(self.call("precheck",apt.ID,"outside","-i",str(self.path),
                                      "--confirm-precheck")["exit_code"],3)
            probe.assert_not_called()
            self.assertEqual(self.call("run",apt.ID,"lab01","-i",str(self.path),
                                      "--confirm-diagnostic")["exit_code"],3)
            probe.assert_not_called()
        with patch.object(maintenance_policy,"load",return_value=([],"a"*64)), \
             patch.object(maintenance_policy,"evaluate",return_value={"policy_matched":False}), \
             patch.object(remote,"ansible_probe",side_effect=AssertionError("not allowed")):
            result=self.call(*args)
            self.assertEqual(result["status"],"denied")
            self.assertFalse(result["dispatch_attempted"])
        with patch.object(remote,"ansible_probe",return_value=outcome(OBS,stderr="PRIVATE")):
            result=apt.run({},CONSTRAINTS,30,host_key=KEY)
            self.assertEqual(result["exit_code"],7)
            self.assertNotIn("PRIVATE",json.dumps(result))

    def test_changed_policy_never_dispatches(self):
        args=["precheck",apt.ID,"lab01","-i",str(self.path),"--confirm-precheck"]
        with patch.object(maintenance_policy,"load",side_effect=[([],"a"*64),([],"b"*64)]), \
             patch.object(maintenance_policy,"evaluate",side_effect=lambda *a:dict(GRANT)), \
             patch.object(remote,"ansible_probe",side_effect=AssertionError("no dispatch")):
            result=self.call(*args)
        self.assertEqual(result["exit_code"],3)
        self.assertFalse(result["dispatch_attempted"])
        with patch.object(maintenance_policy,"load",return_value=([],"a"*64)), \
             patch.object(maintenance_policy,"evaluate",side_effect=[dict(GRANT),{"policy_matched":False}]), \
             patch.object(remote,"ansible_probe",side_effect=AssertionError("no dispatch")):
            result=self.call(*args)
        self.assertEqual(result["exit_code"],3)
        self.assertFalse(result["dispatch_attempted"])

    def test_postcondition_and_legacy_gate(self):
        self.assertEqual(apt.postcondition(100,200,200,True)["result"],"condition_met")
        self.assertEqual(apt.postcondition(100,150,200,True)["result"],"insufficient_improvement")
        self.assertEqual(apt.postcondition(100,100,200,True)["result"],"no_improvement")
        self.assertEqual(apt.postcondition(100,200,200,False)["result"],"unknown")
        catalog,blobs=playbook_catalog.load(ROOT)
        play=inventory.load_yaml(blobs[apt.ID])[0]
        self.assertFalse(play["gather_facts"])
        self.assertTrue(any("ansible_check_mode" in task.get("ansible.builtin.assert",{}).get("that",[])
                            for task in play["tasks"]))
        self.assertFalse(any("become" in task or "ansible.builtin.command" in task for task in play["tasks"]))
        self.assertFalse(playbook_catalog.exact(catalog,apt.ID)["execution_enabled"])

    @unittest.skipUnless(shutil.which("ansible"),"Ansible unavailable")
    def test_native_local_callback(self):
        # Test-only fixed synthetic result through actual Ansible.
        with tempfile.TemporaryDirectory() as work:
            directory=Path(work)
            inv,env=remote.prepare_ansible(directory,{"address":"192.0.2.10","user":"ops","port":22})
            inv.write_text(json.dumps({"all":{"hosts":{"sasd_target":{
                "ansible_connection":"local","ansible_python_interpreter":sys.executable}}}}))
            module,spec=remote.operation_spec("maintenance.apt-preflight")
            spec={"argv":spec["argv"].copy()}
            spec["argv"][5]=sys.executable
            spec["argv"][-1]="print("+repr(json.dumps(OBS))+")"
            result=remote.run_process([shutil.which("ansible"),"sasd_target","-i",str(inv),
                "-c","local","-m",module,"-a",json.dumps(spec)],30,cwd=directory,env=env)
            self.assertEqual(result["rc"],0,result)
            report=json.loads((directory/"result.json").read_text())
            self.assertEqual(apt.decode(report["data"]["stdout"]),OBS)

if __name__=="__main__":
    unittest.main()
