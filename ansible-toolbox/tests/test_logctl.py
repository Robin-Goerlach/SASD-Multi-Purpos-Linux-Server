"""Read-only log CLI tests with synthetic journal messages."""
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
from sasd_admin import logctl, remote
from sasd_admin.inventory import InventoryError, serialize


def outcome(stdout="", rc=0, stderr=""):
    return {"status": "ok" if rc == 0 else "failed",
            "exit_code": 0 if rc == 0 else 7,
            "data": {"stdout": stdout, "stderr": stderr, "rc": rc}}


class LogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "hosts.yml"
        self.path.write_bytes(serialize({"hosts": {
            "lab01": {"ansible_host": "192.0.2.1", "ansible_user": "ops"}},
            "children": {}}, {"off01": {"variables": {"ansible_user": "ops"}, "groups": []}}))

    def test_fixed_registry(self):
        self.assertEqual({"log." + n for n in logctl.DESCRIPTIONS},
                         set(remote.LOG_OPERATIONS) | {"log.unit", "log.boot"})
        for operation in remote.LOG_OPERATIONS:
            module, args = remote.operation_spec(operation)
            self.assertEqual(module, "ansible.builtin.command")
            self.assertEqual(args["argv"][:5], ["/usr/bin/timeout", "--kill-after=2s",
                              "20s", "/usr/bin/env", "LC_ALL=C"])
            self.assertFalse(any(arg in {"--vacuum-time", "--rotate", "--flush", "--sync",
                                         "--follow", "--relinquish-var"} for arg in args["argv"]))
        for unit in (None, "ssh", "*.service", "--help.service", "x;id.service",
                     "/tmp/x.service", "x@.service", "x\n.service"):
            with self.assertRaises(InventoryError):
                remote.operation_spec("log.unit", unit=unit)
        for index in (None, True, 1, -21, "-1"):
            with self.assertRaises(InventoryError):
                remote.operation_spec("log.boot", boot_index=index)
        self.assertIn("--boot=-1", remote.operation_spec("log.boot", boot_index=-1)[1]["argv"])
        self.assertIn("--unit=ssh.service", remote.operation_spec("log.unit", unit="ssh.service")[1]["argv"])
        for command in logctl.MESSAGE_COMMANDS:
            kwargs = {"unit": "ssh.service"} if command == "unit" else (
                {"boot_index": 0} if command == "boot" else {})
            self.assertIn("--lines=100", remote.operation_spec("log."+command, **kwargs)[1]["argv"])

    def test_message_results_and_visibility(self):
        rows = [{"__CURSOR": "synthetic-1", "MESSAGE": "line\nbreak", "PRIORITY": "3"},
                {"__CURSOR": "synthetic-2", "MESSAGE": [0, 255], "PRIORITY": "3"}]
        result = outcome("\n".join(json.dumps(row) for row in rows), stderr="restricted access")
        logctl.transform("errors", result)
        self.assertEqual(result["data"]["entries"], rows)
        self.assertEqual(result["data"]["entry_count"], 2)
        self.assertTrue(result["data"]["native_diagnostics_present"])
        self.assertNotIn("stdout", result["data"])
        self.assertEqual(result["data"]["visibility"], "unverified")
        result = outcome()
        logctl.transform("warnings", result)
        self.assertEqual(result["data"]["entry_count"], 0)
        self.assertEqual(result["data"]["visibility"], "unverified")
        result = outcome("\n".join([json.dumps(rows[0])]*100))
        logctl.transform("boot", result)
        self.assertTrue(result["data"]["limit_reached"])
        for bad in ("not json", "[]", "{}", "\n".join([json.dumps(rows[0])]*101)):
            with self.assertRaises(remote.RemoteError):
                logctl.transform("errors", outcome(bad))

    def test_failures_and_integrity(self):
        result = outcome("partial", 124)
        logctl.transform("integrity", result)
        self.assertEqual(result["exit_code"], 6)
        self.assertNotIn("check_completed", result["data"])
        result = outcome("", 1, "permission denied")
        logctl.transform("errors", result)
        self.assertEqual(result["exit_code"], 7)
        self.assertNotIn("entries", result["data"])
        result = outcome("PASS: synthetic file")
        logctl.transform("integrity", result)
        self.assertTrue(result["data"]["check_completed"])
        self.assertFalse(result["data"]["authenticity_verified"])
        self.assertEqual(result["data"]["coverage"], "unverified")
        result = outcome("Id=systemd-journald.service\nLoadState=loaded\nActiveState=active\nSubState=running")
        logctl.transform("journal-status", result)
        self.assertEqual(result["data"]["properties"]["ActiveState"], "active")

    def test_cli_orders_and_invalid_targets(self):
        with patch.object(logctl, "ansible_probe", side_effect=lambda *a, **k: outcome()) as probe:
            for args in (["-i", str(self.path), "unit", "lab01"],
                         ["unit", "lab01", "-i", str(self.path)]):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    rc = logctl.main([*args, "--unit", "ssh.service", "--format", "json"])
                self.assertEqual(rc, 0, out.getvalue())
                result = json.loads(out.getvalue())
                self.assertEqual(result["unit"], "ssh.service")
                self.assertEqual(result["tool_id"], "log.unit")
            for host, unit in (("off01", "ssh.service"), ("all", "ssh.service"),
                               ("lab01", "*.service")):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(logctl.main(["unit", host, "-i", str(self.path),
                                                 "--unit", unit]), 3)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(logctl.main(["boot", "lab01", "-i", str(self.path),
                                             "--boot-index", "-21"]), 3)
            self.assertEqual(probe.call_count, 2)

    @unittest.skipUnless(shutil.which("ansible") and shutil.which("journalctl"),
                         "Native Ansible/journalctl unavailable")
    def test_native_local_journal_metadata(self):
        # Native query is metadata only; never print real runner journal messages.
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            inventory, env = remote.prepare_ansible(directory, remote.select_target(self.path, "lab01"))
            inventory.write_text(json.dumps({"all": {"hosts": {"sasd_target": {
                "ansible_connection": "local", "ansible_python_interpreter": sys.executable}}}}))
            module, arguments = remote.operation_spec("log.journal-usage")
            run = remote.run_process([shutil.which("ansible"), "sasd_target",
                "-i", str(inventory), "-c", "local", "-m", module,
                "-a", json.dumps(arguments)], 30, cwd=directory, env=env)
            native = json.loads((directory / "result.json").read_text())
            self.assertEqual(run["rc"], 0, "Native journal disk-usage query failed")
            self.assertEqual(native["status"], "ok")
            result = {"exit_code": 0, "data": native["data"]}
            logctl.transform("journal-usage", result)
            self.assertEqual(result["exit_code"], 0)


if __name__ == "__main__":
    unittest.main()
