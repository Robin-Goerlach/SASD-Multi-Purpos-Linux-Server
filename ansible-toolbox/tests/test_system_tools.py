"""Fixed registry, native local probes and simulated disk health reports."""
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
from sasd_admin import diskctl, remote, systemctl_tools as system
from sasd_admin.inventory import InventoryError, serialize

class SystemTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "hosts.yml"
        self.path.write_bytes(serialize({"hosts": {"lab01": {
            "ansible_host": "192.0.2.1", "ansible_user": "ops"}}, "children": {}}))

    def test_device_validation(self):
        for path in ("/dev/sda", "/dev/nvme0", "/dev/nvme0n1"):
            self.assertEqual(remote.operation_spec("disk.health", path)[1]["argv"][-1], path)
        for path in (None, "/dev/sda1", "/dev/../etc/passwd", "--help", "/dev/nvme0n1p1",
                     "/dev/sda;echo", "/dev/mapper/test"):
            with self.assertRaises(InventoryError):
                remote.operation_spec("disk.health", path)
        with self.assertRaises(InventoryError):
            remote.operation_spec("disk.nvme", "/dev/sda")
        with self.assertRaises(InventoryError):
            remote.operation_spec("cpu.load", "/dev/sda")

    def test_health_native_status(self):
        def outcome(rc, passed):
            return {"status": "ok" if rc == 0 else "failed", "exit_code": 0 if rc == 0 else 7,
                    "data": {"rc": rc, "stdout": json.dumps({"smartctl": {"exit_status": rc},
                                                            "smart_status": {"passed": passed}})}}
        for rc, passed, health in [(0, True, "reported_pass"), (8, False, "failing"),
                                   (64, True, "warning"), (2, None, "unknown")]:
            result = outcome(rc, passed)
            diskctl.transform("health", result)
            self.assertEqual(result["data"]["health"], health)
            self.assertEqual(result["exit_code"], 0 if rc == 0 else 7)
        result = outcome(0, None)
        diskctl.transform("health", result)
        self.assertEqual(result["exit_code"], 7)
        result = {"exit_code": 7, "data": {"rc": 124, "stdout": ""}}
        diskctl.transform("health", result)
        self.assertEqual(result["exit_code"], 6)
        result = {"exit_code": 0, "data": {"rc": 0, "stdout": '{"critical_warning":1}'}}
        diskctl.transform("nvme", result)
        self.assertEqual(result["data"]["health"], "warning")
        self.assertEqual(result["exit_code"], 0)
        result = {"exit_code": 0, "data": {"rc": 0, "stdout": "{}"}}
        diskctl.transform("nvme", result)
        self.assertEqual(result["exit_code"], 7)
        self.assertEqual(result["data"]["health"], "unknown")

    def test_cli_device_and_position(self):
        fake = {"status": "ok", "exit_code": 0,
                "data": {"rc": 0, "stdout": '{"smartctl":{"exit_status":0},"smart_status":{"passed":true}}'}}
        with patch.object(diskctl, "ansible_probe", return_value=fake) as probe:
            with contextlib.redirect_stdout(io.StringIO()) as out:
                rc = diskctl.main(["-i", str(self.path), "health", "lab01",
                                   "--device", "/dev/sda", "--format", "json"])
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads(out.getvalue())["data"]["health"], "reported_pass")
            self.assertEqual(probe.call_args.args[1:], ("disk.health", 30, "/dev/sda"))

    def test_system_registry_and_transforms(self):
        registry = {f"{namespace}.{command}" for namespace, commands in
                    [("cpu", system.CPU), ("memory", system.MEMORY), ("process", system.PROCESS)]
                    for command in commands}
        self.assertEqual(registry, set(remote.SYSTEM_OPERATIONS))
        for module, args in remote.SYSTEM_OPERATIONS.values():
            self.assertEqual(module, "ansible.builtin.command")
            self.assertEqual(args["argv"][:5], ["/usr/bin/timeout", "--kill-after=2s",
                                                "20s", "/usr/bin/env", "LC_ALL=C"])
        result = {"exit_code": 0, "data": {"stdout": "0.10 0.20 0.30 1/100 999"}}
        system.transform("cpu", "load", result)
        self.assertEqual(result["data"]["load"]["five"], 0.2)
        result = {"exit_code": 0, "data": {"stdout": "1\n 2\n3"}}
        system.transform("process", "count", result)
        self.assertEqual(result["data"]["count"], 3)
        result = {"exit_code": 0, "data": {"stdout": "1 0 Ss init\n2 1 Z+ dead task"}}
        system.transform("process", "zombies", result)
        self.assertEqual(result["data"]["zombies"], [{"pid": 2, "ppid": 1,
                         "state": "Z+", "command": "dead task"}])
        with self.assertRaises(remote.RemoteError):
            system.transform("cpu", "load", {"exit_code": 0, "data": {"stdout": "bad"}})

    def test_system_cli(self):
        for fn, command, operation, stdout in [
            (system.cpu_main, "load", "cpu.load", "0.1 0.2 0.3 1/3 99"),
            (system.memory_main, "usage", "memory.usage", "native free output"),
            (system.process_main, "count", "process.count", "1\n2")]:
            with patch.object(system, "ansible_probe", side_effect=lambda *unused: {
                    "status": "ok", "exit_code": 0, "data": {"stdout": stdout}}) as probe:
                for args in (["-i", str(self.path), command, "lab01"],
                             [command, "lab01", "-i", str(self.path)]):
                    with contextlib.redirect_stdout(io.StringIO()) as out:
                        rc = fn([*args, "--format", "json"])
                        self.assertEqual(rc, 0, out.getvalue())
                    self.assertEqual(json.loads(out.getvalue())["tool_id"], operation)
                self.assertEqual(probe.call_args.args[1], operation)

    @unittest.skipUnless(shutil.which("ansible"), "ansible-core not installed")
    def test_native_inexpensive_probes(self):
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            inventory, env = remote.prepare_ansible(directory, remote.select_target(self.path, "lab01"))
            inventory.write_text(json.dumps({"all": {"hosts": {"sasd_target": {
                "ansible_connection": "local", "ansible_python_interpreter": sys.executable}}}}))
            # No disk health, journal, or optional hardware probes on CI.
            for operation in ("cpu.info", "cpu.load", "cpu.usage", "memory.usage",
                              "memory.info", "memory.swap", "process.count", "process.zombies",
                              "process.threads"):
                with self.subTest(operation=operation):
                    module, arguments = remote.operation_spec(operation)
                    outcome = remote.run_process([shutil.which("ansible"), "sasd_target",
                        "-i", str(inventory), "-c", "local", "-m", module,
                        "-a", json.dumps(arguments)], 30, cwd=directory, env=env)
                    path = directory / "result.json"
                    native = json.loads(path.read_text())
                    path.unlink()
                    self.assertEqual(outcome["rc"], 0, (outcome, native))
                    self.assertEqual(native["status"], "ok")
                    result = {"exit_code": 0, "data": native["data"]}
                    system.transform(*operation.split("."), result)
                    self.assertEqual(result["exit_code"], 0)

if __name__ == "__main__":
    unittest.main()

