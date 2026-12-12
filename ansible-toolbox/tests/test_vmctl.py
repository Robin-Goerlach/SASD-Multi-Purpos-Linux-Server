"""VM CLI fixtures and optional native libvirt test-driver checks."""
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
from sasd_admin import remote, vmctl
from sasd_admin.inventory import InventoryError, serialize


def outcome(stdout, rc=0):
    return {"status": "ok" if rc == 0 else "failed",
            "exit_code": 0 if rc == 0 else 7,
            "data": {"stdout": stdout, "stderr": "", "rc": rc}}


class VMTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "hosts.yml"
        self.path.write_bytes(serialize({"hosts": {"lab01": {
            "ansible_host": "192.0.2.1", "ansible_user": "ops"}}, "children": {}},
            {"off01": {"variables": {"ansible_user": "ops"}, "groups": []}}))

    def test_registry_and_no_unrestricted_options(self):
        self.assertEqual(set(vmctl.DESCRIPTIONS), set(remote.VM_QUERIES) | set(remote.VM_DOMAIN_QUERIES))
        for command in vmctl.DESCRIPTIONS:
            vm = "lab-guest01" if command in remote.VM_DOMAIN_QUERIES else None
            module, args = remote.operation_spec("vm."+command, vm_name=vm)
            self.assertEqual(module, "ansible.builtin.command")
            self.assertEqual(args["argv"][5:9], ["virsh", "--readonly", "--connect", "qemu:///system"])
            if vm:
                self.assertEqual(args["argv"][-1], vm)
        for bad in (None, "1", "*", "--help", "guest;list", "a b", "a\nb",
                    "qemu+ssh://host/system", "{{ lookup('pipe','id') }}"):
            with self.assertRaises(InventoryError):
                remote.operation_spec("vm.status", vm_name=bad)
        with self.assertRaises(InventoryError):
            remote.operation_spec("vm.list", vm_name="guest")
        with self.assertRaises(InventoryError):
            remote.operation_spec("cpu.load", vm_name="guest")
        with self.assertRaises(InventoryError):
            remote.operation_spec("vm.status", vm_name="guest", unit="ssh.service")

    def test_counters_and_missing(self):
        result = outcome("Domain: 'guest'\n  cpu.time=100\n  vcpu.current=2\n  vcpu.0.time=80\n")
        vmctl.transform("cpu", result)
        self.assertEqual(result["data"]["counters"]["cpu.time"], 100)
        result = outcome("actual 1048576\nrss 123\nunused 0")
        vmctl.transform("memory", result)
        self.assertEqual(result["data"]["counters"]["unused"], 0)
        result = outcome("")
        vmctl.transform("memory", result)
        self.assertEqual(result["exit_code"], 5)
        for bad in ("rss invalid", "rss 1\nrss 2", "rss -1"):
            with self.assertRaises(remote.RemoteError):
                vmctl.transform("memory", outcome(bad))
        with self.assertRaises(remote.RemoteError):
            vmctl.transform("cpu", outcome("garbage"))

    def test_list_state_and_storage_redaction(self):
        result = outcome("")
        vmctl.transform("list", result)
        self.assertEqual(result["data"]["names"], [])
        result = outcome("shut off (shutdown)")
        vmctl.transform("status", result)
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(result["data"]["observed_state"], "shut off (shutdown)")
        result = outcome("Type Device Target Source\n---------------------------------\n"
                         "file disk vda /private/path with spaces\nnetwork disk vdb user:secret@backend")
        vmctl.transform("storage", result)
        self.assertEqual(result["data"]["targets"][1]["target"], "vdb")
        self.assertNotIn("secret", json.dumps(result))
        self.assertNotIn("/private", json.dumps(result))
        with self.assertRaises(remote.RemoteError):
            vmctl.transform("storage", outcome("bad"))

    def test_cli_orders_and_failures(self):
        with patch.object(vmctl, "ansible_probe", side_effect=lambda *a, **k: outcome("running (booted)")) as probe:
            for args in (["-i", str(self.path), "status", "lab01"],
                         ["status", "lab01", "-i", str(self.path)]):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    code = vmctl.main([*args, "--vm", "guest01", "--format", "json"])
                self.assertEqual(code, 0, out.getvalue())
                self.assertEqual(json.loads(out.getvalue())["vm"], "guest01")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(vmctl.main(["status", "off01", "-i", str(self.path), "--vm", "guest01"]), 3)
                self.assertEqual(vmctl.main(["status", "lab01", "-i", str(self.path), "--vm", "*"]), 3)
            self.assertEqual(probe.call_count, 2)
        with patch.object(vmctl, "ansible_probe", return_value=outcome("PRIVATE", 124)):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                code = vmctl.main(["list", "lab01", "-i", str(self.path)])
            self.assertEqual(code, 6)
            self.assertNotIn("PRIVATE", out.getvalue())

    @unittest.skipUnless(shutil.which("virsh"), "libvirt client unavailable")
    def test_native_test_driver(self):
        # The in-memory test driver is used only here, never by the CLI.
        base = [shutil.which("virsh"), "--readonly", "--connect", "test:///default"]
        run = remote.run_process([*base, "list", "--all", "--name"], 10)
        if run["rc"] != 0:
            self.skipTest("libvirt test driver unavailable")
        result = outcome(run["stdout"])
        vmctl.transform("list", result)
        self.assertTrue(result["data"]["names"])
        name = result["data"]["names"][0]
        run = remote.run_process([*base, "domstate", "--reason", name], 10)
        self.assertEqual(run["rc"], 0)
        result = outcome(run["stdout"])
        vmctl.transform("status", result)
        self.assertTrue(result["data"]["observed_state"])
        run = remote.run_process([*base, "domblklist", "--details", name], 10)
        self.assertEqual(run["rc"], 0)
        vmctl.transform("storage", outcome(run["stdout"]))


if __name__ == "__main__":
    unittest.main()

