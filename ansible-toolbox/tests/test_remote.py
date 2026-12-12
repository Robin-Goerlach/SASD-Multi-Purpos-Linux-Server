"""Remote contract tests with synthetic inventories and local-only fixtures."""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sasd_admin import hostctl, remote
from sasd_admin.inventory import AnsibleProvider, InventoryError, serialize

class RemoteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "hosts.yml"
        self.path.write_bytes(serialize({"hosts": {
            "lab01": {"ansible_host": "192.0.2.1", "ansible_user": "ops"},
            "lab02": {"ansible_user": "ops"},
            "root01": {"ansible_user": "root"},
            "no_user": {}}, "children": {"sasd_targets": {"hosts": {"lab01": None}}}},
            {"inactive01": {"variables": {"ansible_user": "ops"}, "groups": []}}))

    def test_exact_target(self):
        target = remote.select_target(self.path, "lab01")
        self.assertEqual(target, {"name": "lab01", "address": "192.0.2.1",
                                  "user": "ops", "port": 22})
        for name in ("all", "*", "lab01:lab02", "inactive01", "absent", "root01", "no_user"):
            with self.assertRaises(InventoryError):
                remote.select_target(self.path, name)
        self.path.chmod(0o666)
        with self.assertRaises(InventoryError):
            remote.select_target(self.path, "lab01")

    def test_isolated_config_and_environment(self):
        with patch.dict(os.environ, {"ANSIBLE_HOST_KEY_CHECKING": "False",
                                     "ANSIBLE_SSH_ARGS": "-o StrictHostKeyChecking=no",
                                     "PYTHONPATH": "/untrusted"}):
            with tempfile.TemporaryDirectory() as work:
                directory = Path(work)
                path, env = remote.prepare_ansible(directory, remote.select_target(self.path, "lab01"))
                self.assertEqual(list(json.loads(path.read_text())["all"]["hosts"]), ["sasd_target"])
                self.assertEqual(env["ANSIBLE_HOST_KEY_CHECKING"], "True")
                self.assertNotIn("ANSIBLE_SSH_ARGS", env)
                self.assertNotIn("PYTHONPATH", env)
                self.assertIn("StrictHostKeyChecking=yes", (directory / "ansible.cfg").read_text())

    def test_cli_orders_and_errors_without_network(self):
        fake = {"status": "ok", "exit_code": 0, "backend_rc": 0,
                "duration_ms": 1, "data": {"ping": "pong"}}
        with patch.object(hostctl, "ansible_probe", return_value=fake) as probe:
            for argv in (["-i", str(self.path), "ping", "lab01"],
                         ["ping", "lab01", "-i", str(self.path)]):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(hostctl.main([*argv, "--format", "json"]), 0)
                    self.assertEqual(json.loads(out.getvalue())["data"]["ping"], "pong")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(hostctl.main(["ping", "inactive01", "-i", str(self.path)]), 3)
            self.assertEqual(probe.call_count, 2)

    def test_timeout_and_process_return(self):
        result = remote.run_process([sys.executable, "-c", "print('ok')"], 5)
        self.assertEqual(result["stdout"].strip(), "ok")
        with self.assertRaises(remote.RemoteError) as caught:
            remote.run_process([sys.executable, "-c", "import time; time.sleep(10)"], 0.1)
        self.assertEqual(caught.exception.code, 6)

    def test_ssh_arguments_are_fixed(self):
        target = remote.select_target(self.path, "lab01")
        with patch.object(remote, "executable", return_value="/usr/bin/ssh"), \
             patch.object(remote, "run_process", return_value={"rc": 0, "stdout": "",
                 "stderr": "", "duration_ms": 1}) as call:
            result = remote.local_probe(target, "ssh-check", 10)
            args = call.call_args.args[0]
            self.assertEqual(args[-3:], ["--", "192.0.2.1", "true"])
            self.assertIn("StrictHostKeyChecking=yes", args)
            self.assertIn("BatchMode=yes", args)
            self.assertEqual(result["exit_code"], 0)

    @unittest.skipUnless(shutil.which("ansible"), "ansible-core not installed")
    def test_native_callback_local_fixture(self):
        # Exercise the real callback using only a disposable local connection.
        # Production ansible_probe does not expose local connection selection.
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            inventory, env = remote.prepare_ansible(directory, remote.select_target(self.path, "lab01"))
            inventory.write_text(json.dumps({"all": {"hosts": {"sasd_target": {
                "ansible_connection": "local", "ansible_python_interpreter": sys.executable}}}}))
            ansible = shutil.which("ansible")
            result = remote.run_process([ansible, "sasd_target", "-i", str(inventory),
                                         "-c", "local", "-m", "ansible.builtin.ping"],
                                        30, cwd=directory, env=env)
            self.assertEqual(result["rc"], 0, result)
            data = json.loads((directory / "result.json").read_text())
            self.assertEqual(data["host"], "sasd_target")
            self.assertEqual(data["status"], "ok")
            self.assertEqual(data["data"]["ping"], "pong")
            (directory / "result.json").unlink()
            result = remote.run_process([ansible, "sasd_target", "-i", str(inventory),
                                         "-c", "local", "-m", "ansible.builtin.setup",
                                         "-a", json.dumps(remote.OPERATIONS["facts"][1])],
                                        30, cwd=directory, env=env)
            data = json.loads((directory / "result.json").read_text())
            self.assertEqual(result["rc"], 0, (result, data))
            self.assertEqual(data["status"], "ok")
            self.assertIn("ansible_distribution", data["data"]["ansible_facts"])
            (directory / "result.json").unlink()
            result = remote.run_process([ansible, "sasd_target", "-i", str(inventory),
                                         "-c", "local", "-m", "ansible.builtin.command",
                                         "-a", json.dumps(remote.OPERATIONS["kernel"][1])],
                                        30, cwd=directory, env=env)
            data = json.loads((directory / "result.json").read_text())
            self.assertEqual(result["rc"], 0, (result, data))
            self.assertEqual(data["status"], "ok")
            self.assertTrue(data["data"]["stdout"])

if __name__ == "__main__":
    unittest.main()

