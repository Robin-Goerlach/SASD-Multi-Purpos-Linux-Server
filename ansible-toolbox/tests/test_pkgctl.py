"""Synthetic package provider tests and a native installed database query."""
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
from sasd_admin import pkgctl, remote
from sasd_admin.inventory import InventoryError, serialize


def outcome(stdout="", rc=0):
    return {"status": "ok" if rc == 0 else "failed",
            "exit_code": 0 if rc == 0 else 7, "backend_rc": 0 if rc == 0 else 2,
            "data": {"stdout": stdout, "stderr": "", "rc": rc}}


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "hosts.yml"
        self.path.write_bytes(serialize({"hosts": {
            "lab01": {"ansible_host": "192.0.2.1", "ansible_user": "ops"}},
            "children": {}}, {}))

    def test_release(self):
        for os_id, manager in remote.PACKAGE_MANAGER_IDS.items():
            self.assertEqual(pkgctl.parse_release('ID="'+os_id+'"\nVERSION_ID="12"\n')["manager"], manager)
        self.assertIsNone(pkgctl.parse_release("ID=unknown")["manager"])
        for bad in ("", "ID=debian\nID=rocky", "ID=$(touch /tmp/x)", "ID='"):
            with self.assertRaises(remote.RemoteError):
                pkgctl.parse_release(bad)

    def test_fixed_registry(self):
        for manager in ("apt", "dnf", "zypper"):
            for command in ("list", "info", "installed", "verify", *remote.PACKAGE_QUERIES[manager]):
                package = "bash" if command in pkgctl.PACKAGE_COMMANDS else None
                module, args = remote.operation_spec("package."+command, manager=manager, package_name=package)
                self.assertEqual(module, "ansible.builtin.command")
                self.assertFalse(args["expand_argument_vars"])
                self.assertEqual(args["argv"][:5], ["/usr/bin/timeout", "--kill-after=2s",
                                 "20s", "/usr/bin/env", "LC_ALL=C"])
            for name in ("--help", "*.rpm", "/tmp/file", "a;id", "a\nb", "{{x}}"):
                with self.assertRaises(InventoryError):
                    remote.operation_spec("package.verify", manager=manager, package_name=name)
        self.assertIn("--simulate", remote.operation_spec("package.updates", manager="apt")[1]["argv"])
        self.assertIn("--cacheonly", remote.operation_spec("package.updates", manager="dnf")[1]["argv"])
        self.assertIn("--no-refresh", remote.operation_spec("package.updates", manager="zypper")[1]["argv"])
        self.assertIn("--noscripts", remote.operation_spec("package.verify", manager="dnf", package_name="bash")[1]["argv"])

    def test_database_records(self):
        records = pkgctl.package_records("apt", "bash\tamd64\t5.2\tinstalled\nold\tall\t1\tconfig-files")
        self.assertEqual(len(records), 1)
        self.assertEqual(pkgctl.matching(records, "bash:amd64"), records)
        self.assertEqual(pkgctl.matching(records, "bash:arm64"), [])
        self.assertEqual(pkgctl.package_records("dnf", "bash\tx86_64\t0:5-1")[0]["version"], "0:5-1")
        for bad in ("bad row", "bash\tamd64\t", "bash\tamd64\t1"):
            with self.assertRaises(remote.RemoteError):
                pkgctl.package_records("apt", bad)
        result = {**outcome("bash\tamd64\t5.2\tinstalled"), "manager": "apt", "package_name": "absent"}
        pkgctl.transform("installed", result)
        self.assertFalse(result["data"]["installed"])
        self.assertNotIn("stdout", result["data"])

    def test_dispatch_and_native_update_code(self):
        with patch.object(pkgctl, "ansible_probe", side_effect=[outcome("ID=rocky"), outcome("bash update", 100)]) as probe:
            result = pkgctl.execute({}, "updates", 30)
            self.assertEqual(result["exit_code"], 0)
            self.assertTrue(result["data"]["updates_available"])
            self.assertEqual(result["data"]["rc"], 100)
            self.assertEqual(probe.call_args.kwargs["manager"], "dnf")
            self.assertLessEqual(probe.call_args.args[2], 30)
        with patch.object(pkgctl, "ansible_probe", return_value=outcome("ID=debian")) as probe:
            result = pkgctl.execute({}, "security-updates", 30)
            self.assertEqual(result["status"], "not_supported")
            self.assertEqual(probe.call_count, 1)
        with patch.object(pkgctl, "ansible_probe", side_effect=[outcome("ID=rocky"), outcome("", 1)]):
            result = pkgctl.execute({}, "updates", 30)
            self.assertEqual(result["exit_code"], 7)
            self.assertNotIn("updates_available", result["data"])

    def test_cli_orders(self):
        with patch.object(pkgctl, "ansible_probe", side_effect=lambda *a, **k:
                          outcome("ID=debian") if a[1] == "package.manager" else
                          outcome("bash\tamd64\t5.2\tinstalled")) as probe:
            for args in (["-i", str(self.path), "installed", "lab01"],
                         ["installed", "lab01", "-i", str(self.path)]):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    rc = pkgctl.main([*args, "--package", "bash", "--format", "json"])
                self.assertEqual(rc, 0, out.getvalue())
                self.assertTrue(json.loads(out.getvalue())["data"]["installed"])
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(pkgctl.main(["verify", "lab01", "-i", str(self.path),
                                             "--package", "x;id"]), 3)
            self.assertEqual(probe.call_count, 4)

    @unittest.skipUnless(shutil.which("ansible") and shutil.which("dpkg-query"),
                         "Native Ansible/dpkg-query unavailable")
    def test_native_local_dpkg_database(self):
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            inventory, env = remote.prepare_ansible(directory, remote.select_target(self.path, "lab01"))
            inventory.write_text(json.dumps({"all": {"hosts": {"sasd_target": {
                "ansible_connection": "local", "ansible_python_interpreter": sys.executable}}}}))
            module, arguments = remote.operation_spec("package.list", manager="apt")
            run = remote.run_process([shutil.which("ansible"), "sasd_target",
                "-i", str(inventory), "-c", "local", "-m", module,
                "-a", json.dumps(arguments)], 30, cwd=directory, env=env)
            native = json.loads((directory / "result.json").read_text())
            self.assertEqual(run["rc"], 0, (native.get("status"), native.get("data", {}).get("msg")))
            records = pkgctl.package_records("apt", native["data"]["stdout"])
            self.assertTrue(any(record["name"] == "dpkg" for record in records))


if __name__ == "__main__":
    unittest.main()
