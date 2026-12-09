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


    def test_inactive_lifecycle(self):
        self.init()
        self.run_cli("add", "node01", "--address", "192.0.2.10")
        self.run_cli("group", "add", "sasd_targets")
        self.run_cli("group", "assign", "node01", "sasd_targets")
        self.run_cli("disable", "node01", expected=3)
        self.run_cli("disable", "node01", "--apply")
        self.assertEqual(self.run_cli("list"), "")
        self.assertEqual(self.run_cli("list", "--all"), "node01")
        result = json.loads(self.run_cli("show", "node01", "--format", "json"))["data"]
        self.assertFalse(result["active"])
        self.assertEqual(result["groups"], ["sasd_targets"])
        self.run_cli("add", "node01", expected=3)
        self.run_cli("edit", "node01", "--port", "2222")
        if shutil.which("ansible-inventory"):
            raw = subprocess.run(["ansible-inventory", "-i", str(self.path), "--list"],
                                 cwd=self.directory, capture_output=True, text=True,
                                 timeout=30, check=True)
            data = json.loads(raw.stdout)
            self.assertNotIn("node01", data["_meta"]["hostvars"])
            self.assertNotIn("node01", data.get("sasd_targets", {}).get("hosts", []))
        self.run_cli("enable", "node01", "--apply")
        self.assertEqual(self.run_cli("list"), "node01")
        result = json.loads(self.run_cli("show", "node01", "--format", "json"))["data"]
        self.assertTrue(result["active"])
        self.assertEqual(result["variables"]["ansible_port"], 2222)
        self.assertEqual(result["groups"], ["sasd_targets"])

    def test_snapshot_restore_compare_export(self):
        self.init()
        self.run_cli("add", "node01")
        self.run_cli("backup")
        self.run_cli("backup", expected=3)
        self.run_cli("add", "node02")
        before = self.path.read_bytes()
        preview = json.loads(self.run_cli("restore", "--format", "json"))["data"]
        self.assertTrue(preview["would_change"])
        self.assertFalse(preview["changed"])
        self.assertEqual(self.path.read_bytes(), before)
        snapshot = self.directory / ".hosts.yml.snapshot"
        comparison = json.loads(self.run_cli("compare", "--against", str(snapshot),
                                            "--format", "json"))["data"]
        self.assertEqual(comparison["only_here"], ["node02"])
        self.run_cli("restore", "--apply")
        self.assertEqual(self.run_cli("list"), "node01")
        self.assertEqual((self.directory / ".hosts.yml.previous").read_bytes(), before)
        export = json.loads(self.run_cli("export", "--type", "json"))
        self.assertEqual(list(export["all"]["hosts"]), ["node01"])
        self.run_cli("disable", "node01", "--apply")
        export = json.loads(self.run_cli("export", "--type", "json"))
        self.assertEqual(export["all"]["hosts"], {})
        self.run_cli("permissions")
        self.run_cli("backup", "--replace")
        self.run_cli("enable", "node01", "--apply")
        self.run_cli("restore", "--apply")
        self.assertEqual(self.run_cli("list"), "")
        self.assertEqual(self.run_cli("list", "--all"), "node01")

    def test_legacy_migration_and_inactive_metadata_error(self):
        self.path.write_text("# Managed by SASD inventory v1\nall:\n  hosts: {}\n  children: {}\n")
        self.run_cli("add", "node01")
        self.assertTrue(self.path.read_text().startswith("# Managed by SASD inventory v2\n"))
        self.path.write_text("# Managed by SASD inventory v2\nall:\n  hosts: {}\n  children: {}\n")
        before = self.path.read_bytes()
        self.run_cli("validate", expected=3)
        self.run_cli("add", "node01", expected=3)
        self.assertEqual(self.path.read_bytes(), before)

    def test_inactive_group_changes_and_remove(self):
        self.init()
        self.run_cli("add", "node01")
        self.run_cli("group", "add", "old")
        self.run_cli("group", "assign", "node01", "old")
        self.run_cli("disable", "node01", "--apply")
        self.run_cli("group", "remove", "old", "--apply")
        self.run_cli("group", "add", "new")
        self.run_cli("group", "assign", "node01", "new")
        self.run_cli("enable", "node01", "--apply")
        result = json.loads(self.run_cli("show", "node01", "--format", "json"))["data"]
        self.assertEqual(result["groups"], ["new"])
        self.run_cli("disable", "node01", "--apply")
        self.run_cli("remove", "node01", "--apply")
        self.assertEqual(self.run_cli("list", "--all"), "")



    def test_import_preview_normalize_and_conflict(self):
        source_dir = self.directory / "source"
        source_dir.mkdir()
        source = source_dir / "inventory.yml"
        source.write_text("all:\n  hosts:\n    lab01: {ansible_host: '192.0.2.1'}\n  children:\n    sasd_targets:\n      hosts:\n        lab01: {ansible_user: ops}\n        lab02:\n")
        original = source.read_bytes()
        self.run_cli("import", "--file", str(source))
        self.assertFalse(self.path.exists())
        self.run_cli("import", "--file", str(source), "--apply")
        self.assertEqual(self.run_cli("list"), "lab01\nlab02")
        self.assertEqual(source.read_bytes(), original)
        result = json.loads(self.run_cli("show", "lab01", "--format", "json"))["data"]
        self.assertEqual(result["groups"], ["sasd_targets"])
        self.assertEqual(result["variables"]["ansible_user"], "ops")
        self.run_cli("import", "--file", str(source), "--apply", expected=3)

    def test_import_refuses_loss(self):
        source_dir = self.directory / "source"
        source_dir.mkdir()
        source = source_dir / "inventory.yml"
        self.init()
        before = self.path.read_bytes()
        for contents in [
            "all:\n  vars: {ansible_user: ops}\n  hosts: {}\n",
            "all:\n  hosts:\n    lab01: {ansible_host: '192.0.2.1'}\n  children:\n    group1:\n      hosts:\n        lab01: {ansible_host: '192.0.2.2'}\n",
            "all:\n  hosts:\n    lab01: {ansible_password: secret}\n",
            "plugin: aws_ec2\n",
        ]:
            source.write_text(contents)
            self.run_cli("import", "--file", str(source), "--apply", expected=3)
            self.assertEqual(self.path.read_bytes(), before)
        source.write_text("all:\n  hosts:\n    lab01:\n")
        (source_dir / "host_vars").mkdir()
        self.run_cli("import", "--file", str(source), "--apply", expected=3)
        self.assertEqual(self.path.read_bytes(), before)

    def test_named_profiles_and_doctor(self):
        self.init()
        self.run_cli("add", "node01")
        self.run_cli("profile", "add", "lab", "--path", str(self.path), explicit=False)
        self.assertEqual(self.run_cli("--profile", "lab", "list", explicit=False), "node01")
        self.assertEqual(self.run_cli("list", "--profile", "lab", explicit=False), "node01")
        self.run_cli("list", "--profile", "lab", "-g", expected=2, explicit=False)
        self.run_cli("profile", "show", "lab", explicit=False)
        self.run_cli("profile", "list", explicit=False)
        self.run_cli("profile", "remove", "lab", expected=3, explicit=False)
        report = json.loads(self.run_cli("doctor", "--format", "json"))["data"]
        self.assertTrue(report["inventory_ready"])
        self.run_cli("profile", "remove", "lab", "--apply", explicit=False)
        self.run_cli("list", "--profile", "lab", expected=3, explicit=False)
        self.assertTrue(self.path.exists())
        self.path.unlink()
        self.run_cli("doctor", expected=3)

    def test_import_preserves_inactive_managed_hosts(self):
        self.init()
        self.run_cli("add", "node01")
        self.run_cli("disable", "node01", "--apply")
        source_dir = self.directory / "source"
        source_dir.mkdir()
        source = source_dir / "inventory.yml"
        source.write_bytes(self.path.read_bytes())
        self.path.unlink()
        self.run_cli("import", "--file", str(source), "--apply")
        self.assertEqual(self.run_cli("list"), "")
        self.assertEqual(self.run_cli("list", "--all"), "node01")



    def test_damaged_and_missing_recovery(self):
        self.init()
        self.run_cli("add", "node01")
        self.run_cli("backup")
        broken = b"# Managed by SASD inventory v2\ninvalid: [\n"
        self.path.write_bytes(broken)
        self.run_cli("restore", "--apply", expected=3)
        self.assertEqual(self.path.read_bytes(), broken)
        preview = json.loads(self.run_cli("restore", "--recover", "--format", "json"))["data"]
        self.assertTrue(preview["recovery_required"])
        self.assertFalse(preview["changed"])
        self.assertEqual(self.path.read_bytes(), broken)
        result = json.loads(self.run_cli("restore", "--recover", "--apply", "--format", "json"))["data"]
        self.assertEqual(Path(result["preserved"]).read_bytes(), broken)
        self.assertEqual(self.run_cli("list"), "node01")
        self.path.unlink()
        self.run_cli("restore", "--apply", expected=3)
        self.run_cli("restore", "--recover", "--apply")
        self.assertEqual(self.run_cli("list"), "node01")

    def test_unsafe_snapshot_and_parent(self):
        self.init()
        self.run_cli("add", "node01")
        self.run_cli("backup")
        snapshot = self.path.with_name(".hosts.yml.snapshot")
        old = self.path.read_bytes()
        snapshot.chmod(0o644)
        self.run_cli("restore", "--recover", "--apply", expected=3)
        self.assertEqual(self.path.read_bytes(), old)
        snapshot.chmod(0o600)
        snapshot.write_bytes(b"not valid inventory")
        self.run_cli("restore", "--recover", "--apply", expected=3)
        self.assertEqual(self.path.read_bytes(), old)
        self.directory.chmod(0o777)
        try:
            self.run_cli("add", "node02", expected=3)
            self.assertEqual(self.path.read_bytes(), old)
        finally:
            self.directory.chmod(0o700)


if __name__ == "__main__":
    unittest.main()

