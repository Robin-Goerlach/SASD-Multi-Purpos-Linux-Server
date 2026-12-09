"""CLI integration tests using private temporary paths, never real inventories."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "bin/inventory"

class InventoryCLI(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name)
        self.path = self.directory / "hosts.yml"
        self.env = dict(os.environ, XDG_CONFIG_HOME=str(self.directory / "xdg"))

    def run_cli(self, *args, expected=0, explicit=True):
        prefix = ["-i", str(self.path)] if explicit else []
        run = subprocess.run([sys.executable, str(CLI), *prefix, *args],
                             env=self.env, cwd=self.directory, text=True,
                             capture_output=True, timeout=10)
        self.assertEqual(run.returncode, expected, run.stdout + run.stderr)
        return run.stdout.strip()

    def init(self):
        self.run_cli("init")

    def test_scope_and_order(self):
        self.assertEqual(self.run_cli("path", "-g", explicit=False),
                         self.run_cli("-g", "path", explicit=False))
        self.assertEqual(self.run_cli("path", "-g", explicit=False),
                         "/etc/sasd-ansible/inventory/hosts.yml")
        self.run_cli("init", "-H", explicit=False)
        self.run_cli("-H", "add", "home01", explicit=False)
        self.assertEqual(self.run_cli("list", "-H", explicit=False), "home01")
        self.assertEqual(self.run_cli("-H", "list", explicit=False), "home01")
        self.assertEqual(self.run_cli("list", explicit=False), "home01")
        self.run_cli("-g", "list", "-H", expected=2, explicit=False)
        self.run_cli("--provider", "zabbix", "list", expected=2, explicit=False)
        self.run_cli("init", "-l", explicit=False)
        self.assertEqual(self.run_cli("-l", "list", explicit=False), "")
        self.assertEqual(self.run_cli("list", "--ansible", "-H", explicit=False), "home01")
        self.run_cli("-h", explicit=False)
        self.run_cli("list", "-h", explicit=False)

    def test_crud_and_groups(self):
        self.init()
        self.run_cli("add", "server01", "--address", "192.0.2.10", "--user", "ops")
        self.run_cli("group", "add", "sasd_targets")
        self.run_cli("group", "assign", "server01", "sasd_targets")
        self.run_cli("edit", "server01", "--port", "2222")
        data = json.loads(self.run_cli("show", "server01", "--format", "json"))["data"]
        self.assertEqual(data["variables"]["ansible_port"], 2222)
        self.assertEqual(data["groups"], ["sasd_targets"])
        self.assertEqual(self.run_cli("list"), "server01")
        self.run_cli("validate")
        self.run_cli("remove", "server01", expected=3)
        self.run_cli("remove", "server01", "--apply")
        self.assertEqual(self.run_cli("list"), "")
        self.assertIn("server01", (self.directory / ".hosts.yml.previous").read_text())
        self.run_cli("validate")
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_refusals_do_not_change_file(self):
        self.init()
        self.run_cli("add", "node01")
        before = self.path.read_bytes()
        for args in [("add", "node01"), ("add", "all"), ("add", "*"),
                     ("add", "node02", "--port", "99999"),
                     ("group", "assign", "node01", "absent"),
                     ("edit", "node01", "--address", "{{ unsafe }}")]:
            self.run_cli(*args, expected=3)
            self.assertEqual(self.path.read_bytes(), before)
        self.run_cli("init", expected=3)

    def test_unmanaged_and_duplicate_yaml(self):
        self.path.write_text("all:\n  hosts: {}\n  children: {}\n")
        self.run_cli("list")
        self.run_cli("add", "node01", expected=3)
        self.path.write_text("all:\n  hosts: {}\n  hosts: {}\n  children: {}\n")
        self.run_cli("validate", expected=3)

    def test_symlink_refused(self):
        target = self.directory / "other.yml"
        target.write_text("untouched")
        self.path.symlink_to(target)
        self.run_cli("list", expected=3)
        self.run_cli("init", expected=3)
        self.assertEqual(target.read_text(), "untouched")

    @unittest.skipUnless(shutil.which("ansible-inventory"), "ansible-core not installed")
    def test_native_ansible_interop(self):
        self.init()
        self.run_cli("add", "node01", "--address", "192.0.2.1")
        self.run_cli("group", "add", "sasd_targets")
        self.run_cli("group", "assign", "node01", "sasd_targets")
        result = subprocess.run(["ansible-inventory", "-i", str(self.path), "--list"],
                                cwd=self.directory, capture_output=True, text=True,
                                timeout=30, check=True)
        data = json.loads(result.stdout)
        self.assertEqual(data["sasd_targets"]["hosts"], ["node01"])
        self.assertEqual(data["_meta"]["hostvars"]["node01"]["ansible_host"], "192.0.2.1")

if __name__ == "__main__":
    unittest.main()

