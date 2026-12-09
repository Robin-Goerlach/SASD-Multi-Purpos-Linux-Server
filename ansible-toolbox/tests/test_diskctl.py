"""Disk CLI and real local Ansible tests; no production targets or scans."""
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
from sasd_admin import diskctl, remote
from sasd_admin.inventory import serialize

class DiskTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "hosts.yml"
        self.path.write_bytes(serialize({"hosts": {
            "lab01": {"ansible_host": "192.0.2.1", "ansible_user": "ops"}},
            "children": {}}, {"off01": {"variables": {"ansible_user": "ops"}, "groups": []}}))

    def call(self, operation, fake, expected=0, prefix=False, name="lab01"):
        scope = ["-i", str(self.path)]
        args = scope + [operation, name] if prefix else [operation, name] + scope
        with patch.object(diskctl, "ansible_probe", return_value=fake) as probe:
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(diskctl.main([*args, "--format", "json"]), expected)
            result = json.loads(out.getvalue())
        return result, probe

    def outcome(self, stdout="", rc=0):
        return {"status": "ok" if rc == 0 else "failed",
                "exit_code": 0 if rc == 0 else 7, "backend_rc": 0 if rc == 0 else 2,
                "duration_ms": 1, "data": {"rc": rc, "stdout": stdout, "stderr": ""}}

    def test_usage_orders(self):
        for prefix in (True, False):
            result, probe = self.call("usage", self.outcome("raw df"), prefix=prefix)
            self.assertEqual(result["tool_id"], "disk.usage")
            self.assertFalse(result["changed"])
            self.assertEqual(result["data"]["stdout"], "raw df")
            self.assertEqual(probe.call_args.args[1], "disk.usage")

    def test_exact_target_and_disabled(self):
        for name in ("all", "*", "off01", "missing"):
            result, probe = self.call("usage", self.outcome(), expected=3, name=name)
            probe.assert_not_called()
            self.assertEqual(result["status"], "error")

    def test_readonly_exact_option_and_empty(self):
        mounts = [{"target": "/boot", "fstype": "ext4", "vfs-options": "ro,nosuid"},
                  {"target": "/", "fstype": "ext4", "vfs-options": "rw,relatime"},
                  {"target": "/data", "fstype": "xfs", "vfs-options": "rw,noexec"}]
        result, _ = self.call("readonly", self.outcome(json.dumps({"filesystems": mounts})))
        self.assertEqual(result["data"]["filesystems"], [{"target": "/boot", "fstype": "ext4", "options": "ro,nosuid"}])
        self.assertNotIn("stdout", result["data"])
        result, _ = self.call("readonly", self.outcome(json.dumps({"filesystems": mounts[1:]})))
        self.assertEqual(result["data"]["filesystems"], [])

    def test_invalid_native_json_fails(self):
        for bad in ("garbage", '{"filesystems": null}', '{"filesystems": [{}]}'):
            result, _ = self.call("readonly", self.outcome(bad), expected=7)
            self.assertEqual(result["status"], "error")
            self.assertEqual(result["data"], {})
        secret = {"filesystems":[{"target":"/", "fstype":"cifs", "vfs-options":"rw", "options":"password=PRIVATE"}]}
        result, _ = self.call("mounts", self.outcome(json.dumps(secret)), expected=7)
        self.assertNotIn("PRIVATE", json.dumps(result))

    def test_device_json_and_command_failure(self):
        result, _ = self.call("devices", self.outcome('{"blockdevices":[{"name":"vda","size":100}]}'))
        self.assertEqual(result["data"]["blockdevices"][0]["size"], 100)
        result, _ = self.call("top", self.outcome("partial", 1), expected=7)
        self.assertEqual(result["data"]["stdout"], "partial")
        result, _ = self.call("top", self.outcome("partial", 124), expected=6)
        self.assertEqual(result["data"]["rc"], 124)
        result, _ = self.call("open-deleted", self.outcome("", 1), expected=7)
        self.assertIn("Not proof", result["note"])

    def test_fixed_registry(self):
        self.assertEqual(set(remote.DISK_OPERATIONS),
                         {"disk." + name for name in diskctl.DESCRIPTIONS if name not in {"health", "nvme"}})
        for module, args in remote.DISK_OPERATIONS.values():
            self.assertEqual(module, "ansible.builtin.command")
            self.assertEqual(args["argv"][:5], ["/usr/bin/timeout", "--kill-after=2s",
                                                "20s", "/usr/bin/env", "LC_ALL=C"])
        self.assertEqual(remote.DISK_OPERATIONS["disk.top"][1]["argv"][-1], "/")
        self.assertEqual(remote.DISK_OPERATIONS["disk.readonly"], remote.DISK_OPERATIONS["disk.mounts"])

    @unittest.skipUnless(shutil.which("ansible"), "ansible-core not installed")
    def test_real_native_local_commands(self):
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            inventory, env = remote.prepare_ansible(directory, remote.select_target(self.path, "lab01"))
            inventory.write_text(json.dumps({"all": {"hosts": {"sasd_target": {
                "ansible_connection": "local", "ansible_python_interpreter": sys.executable}}}}))
            # These commands are read-only and inexpensive; no recursive du or lsof on CI.
            for operation in ("usage", "inodes", "devices", "mounts", "tmp-usage"):
                with self.subTest(operation=operation):
                    module, arguments = remote.DISK_OPERATIONS["disk." + operation]
                    output = remote.run_process([shutil.which("ansible"), "sasd_target",
                        "-i", str(inventory), "-c", "local", "-m", module,
                        "-a", json.dumps(arguments)], 30, cwd=directory, env=env)
                    result_path = directory / "result.json"
                    data = json.loads(result_path.read_text())
                    result_path.unlink()
                    self.assertEqual(output["rc"], 0, (output, data))
                    self.assertEqual(data["status"], "ok")
                    outcome = self.outcome(data["data"]["stdout"])
                    diskctl.transform(operation, outcome)
                    self.assertEqual(outcome["exit_code"], 0)
                    if operation == "mounts":
                        self.assertTrue(outcome["data"]["filesystems"])
                        self.assertNotIn("stdout", outcome["data"])
                    else:
                        self.assertTrue(outcome["data"]["stdout"])

if __name__ == "__main__":
    unittest.main()
