"""No live engine access: test fixed CLI, target helper and native Ansible callback."""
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
from sasd_admin import containerctl as ctl, container_probes as probes, remote
from sasd_admin.inventory import InventoryError, serialize

ID = "a"*64

def outcome(report):
    return {"status": "ok", "exit_code": 0, "data": {"stdout": json.dumps(report), "rc": 0}}

class ContainerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.path = self.directory / "hosts.yml"
        self.path.write_bytes(serialize({"hosts": {"lab01": {"ansible_host": "192.0.2.1",
            "ansible_user": "ops"}}, "children": {}},
            {"off01": {"variables": {"ansible_user": "ops"}, "groups": []}}))

    def test_registry(self):
        self.assertEqual(set(ctl.DESCRIPTIONS), set(probes.COMMANDS))
        for command in probes.COMMANDS:
            engine = None if command == "provider" else "docker"
            identity = ID if command in probes.DETAILS else None
            module, spec = remote.operation_spec("container."+command, engine=engine, container_id=identity)
            self.assertEqual(module, "ansible.builtin.command")
            self.assertEqual(spec["argv"][5:8], ["python3", "-I", "-c"])
            self.assertNotIn(chr(123)*2, spec["argv"][8])
        for bad in (None, "name", "a"*12, "a"*63, "--latest", "a;id"):
            with self.assertRaises(InventoryError):
                remote.operation_spec("container.status", engine="docker", container_id=bad)
        with self.assertRaises(InventoryError):
            remote.operation_spec("container.list", engine="ssh")
        with self.assertRaises(InventoryError):
            remote.operation_spec("container.list", engine="docker", container_id=ID)
        with self.assertRaises(InventoryError):
            remote.operation_spec("cpu.load", engine="docker")

    def test_states(self):
        for command, report, code in (
            ("list", {"state":"ok","rows":[]}, 0),
            ("status", {"state":"ok","rows":[["exited",False,1,False]]}, 0),
            ("health", {"state":"ok","rows":[["unhealthy"]]}, 0),
            ("health", {"state":"ok","rows":[[None]]}, 5),
            ("resources", {"state":"ok","rows":[["--","--","--","--"]]}, 5),
            ("list", {"state":"failed","native_rc":1}, 7),
            ("list", {"state":"timeout"}, 6),
            ("list", {"state":"unavailable"}, 5)):
            result = outcome(report)
            ctl.transform(command, result)
            self.assertEqual(result["exit_code"], code)
        for report in ({"state":"ok","rows":[[True]]}, {"state":"ok","rows":[]},
                       {"state":"ok","rows":[[0]],"secret":"hidden"}):
            with self.assertRaises(remote.RemoteError):
                ctl.transform("restart-count", outcome(report))

    def test_cli_orders_and_invalid_targets(self):
        with patch.object(ctl, "ansible_probe", side_effect=lambda *a, **k: outcome({
                "state":"ok","rows":[[ID,"web"]]})) as probe:
            for args in (["-i",str(self.path),"list","lab01"],["list","lab01","-i",str(self.path)]):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    rc = ctl.main([*args,"--engine","docker","--format","json"])
                self.assertEqual(rc, 0, out.getvalue())
                self.assertEqual(json.loads(out.getvalue())["data"]["records"][0]["id"], ID)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(ctl.main(["list","off01","-i",str(self.path),"--engine","docker"]),3)
            self.assertEqual(probe.call_count,2)

    def test_fixed_target_helper_with_fake_clients(self):
        # Replace only executable lookup in test copy. Never touch real engines.
        fake = self.directory / "fake"
        fake.write_text("#!"+sys.executable+"\nimport json,sys\n"
            "args=sys.argv[1:]\n"
            "assert args[:2]==['--host','unix:///var/run/docker.sock'] or args[0]=='--remote=false'\n"
            "assert 'inspect' in args and '--format' in args\n"
            "fmt=args[args.index('--format')+1]\n"
            "assert 'State.Status' in fmt and 'Env' not in fmt\n"
            "print(json.dumps(['running',True,0,False]))\n")
        fake.chmod(0o700)
        script = probes.CONTAINER_PROBE.replace("binary = shutil.which(engine)", "binary = "+repr(str(fake)))
        for engine in probes.ENGINES:
            run = remote.run_process([sys.executable,"-I","-c",script,engine,"status",ID],5)
            self.assertEqual(run["rc"],0,run)
            result=outcome(json.loads(run["stdout"]))
            ctl.transform("status",result)
            self.assertEqual(result["data"]["records"][0]["state"],"running")
        script = probes.CONTAINER_PROBE.replace("binary = shutil.which(engine)", "binary = None")
        run = remote.run_process([sys.executable,"-I","-c",script,"docker","list","-"],5)
        self.assertEqual(json.loads(run["stdout"])["state"],"unavailable")

    @unittest.skipUnless(shutil.which("ansible"), "Ansible unavailable")
    def test_native_ansible_provider_discovery(self):
        with tempfile.TemporaryDirectory() as work:
            directory=Path(work)
            inventory,env=remote.prepare_ansible(directory,remote.select_target(self.path,"lab01"))
            inventory.write_text(json.dumps({"all":{"hosts":{"sasd_target":{
                "ansible_connection":"local","ansible_python_interpreter":sys.executable}}}}))
            module,spec=remote.operation_spec("container.provider")
            run=remote.run_process([shutil.which("ansible"),"sasd_target","-i",str(inventory),
                "-c","local","-m",module,"-a",json.dumps(spec)],30,cwd=directory,env=env)
            data=json.loads((directory/"result.json").read_text())
            self.assertEqual(run["rc"],0,run)
            result={"exit_code":0,"data":data["data"]}
            ctl.transform("provider",result)
            self.assertFalse(result["data"]["connectivity_verified"])

if __name__ == "__main__":
    unittest.main()
