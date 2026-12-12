"""Service CLI tests; no service changes, production targets or credentials."""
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
from sasd_admin import remote, svcctl
from sasd_admin.inventory import InventoryError, serialize


def state(active="active", loaded="loaded", sub="running"):
    return f"Id=example.service\nLoadState={loaded}\nActiveState={active}\nSubState={sub}"


def outcome(stdout, rc=0):
    return {"status": "ok" if rc == 0 else "failed",
            "exit_code": 0 if rc == 0 else 7, "backend_rc": 0 if rc == 0 else 2,
            "data": {"stdout": stdout, "stderr": "", "rc": rc}}


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "hosts.yml"
        self.path.write_bytes(serialize({"hosts": {
            "lab01": {"ansible_host": "192.0.2.1", "ansible_user": "ops"}},
            "children": {}}, {"off01": {"variables": {"ansible_user": "ops"}, "groups": []}}))

    def test_fixed_registry(self):
        self.assertEqual({"service." + name for name in svcctl.DESCRIPTIONS},
                         set(remote.SERVICE_OPERATIONS) | set(remote.SERVICE_UNIT_OPERATIONS))
        for operation in remote.SERVICE_OPERATIONS:
            module, args = remote.operation_spec(operation)
            self.assertEqual(module, "ansible.builtin.command")
            self.assertEqual(args["argv"][:6], ["/usr/bin/timeout", "--kill-after=2s",
                              "20s", "/usr/bin/env", "LC_ALL=C", "systemctl"])
            with self.assertRaises(InventoryError):
                remote.operation_spec(operation, unit="example.service")
        for operation in remote.SERVICE_UNIT_OPERATIONS:
            module, args = remote.operation_spec(operation, unit="example@lab-01.service")
            self.assertEqual(module, "ansible.builtin.command")
            self.assertEqual(args["argv"][-2:], ["--", "example@lab-01.service"])
            for bad in (None, "ssh", "example.*", "*.service", "--help.service",
                        "/etc/test.service", "x;id.service", "x@.service", "x.timer",
                        "x\n.service", "x\\x2f.service", "x"*250+".service"):
                with self.assertRaises(InventoryError):
                    remote.operation_spec(operation, unit=bad)
        with self.assertRaises(InventoryError):
            remote.operation_spec("cpu.load", unit="example.service")

    def test_status_distinguishes_observation_from_health(self):
        for active, loaded, expected_failed in [
            ("active", "loaded", False), ("inactive", "loaded", False),
            ("failed", "loaded", True), ("inactive", "not-found", False)]:
            result = outcome(state(active, loaded))
            svcctl.transform("status", result)
            self.assertEqual(result["exit_code"], 0)
            self.assertEqual(result["data"]["active"], active == "active")
            self.assertEqual(result["data"]["failed"], expected_failed)
            self.assertEqual(result["data"]["unit_found"], loaded != "not-found")
        result = outcome(state(), rc=1)
        svcctl.transform("status", result)
        self.assertEqual(result["exit_code"], 7)
        self.assertNotIn("active", result["data"])

    def test_status_preserves_distinct_relationships_and_conditions(self):
        module, args = remote.operation_spec("service.status", unit="example.service")
        requested = next(arg for arg in args["argv"] if arg.startswith("--property="))
        fields = {"Requires": "database.service", "Wants": "cache.service",
                  "Requisite": "", "BindsTo": "device.mount",
                  "After": "network.target database.service", "Before": "",
                  "PartOf": "example.target", "Conflicts": "other.service",
                  "ConditionResult": "no", "AssertResult": "yes"}
        self.assertTrue(set(fields).issubset(set(requested.split("=", 1)[1].split(","))))
        result = outcome(state("failed", "loaded", "failed") + "\n" +
                         "\n".join(f"{key}={value}" for key, value in fields.items()))
        svcctl.transform("status", result)
        self.assertEqual(result["exit_code"], 0)
        self.assertTrue(result["data"]["failed"])
        for key, value in fields.items():
            self.assertEqual(result["data"]["properties"][key], value)
        # Missing fields on an older manager stay absent, not false or empty.
        result = outcome(state())
        svcctl.transform("status", result)
        self.assertNotIn("Requires", result["data"]["properties"])
        self.assertNotIn("ConditionResult", result["data"]["properties"])

    def test_verify_state_only(self):
        for active, loaded, passed in [
            ("active", "loaded", True), ("inactive", "loaded", False),
            ("failed", "loaded", False), ("active", "not-found", False)]:
            result = outcome(state(active, loaded))
            svcctl.transform("verify", result)
            self.assertEqual(result["data"]["verification_passed"], passed)
            self.assertEqual(result["exit_code"], 0 if passed else 7)
        result = outcome("", rc=124)
        svcctl.transform("verify", result)
        self.assertEqual(result["exit_code"], 6)
        self.assertNotIn("verification_passed", result["data"])

    def test_resource_and_restart_counters(self):
        result = outcome(state()+"\nMemoryCurrent=1024\nTasksCurrent=0\n"
                         "TasksMax=infinity\nCPUUsageNSec=18446744073709551615\nIOReadBytes=[not set]")
        svcctl.transform("resources", result)
        counters = result["data"]["counters"]
        self.assertEqual(counters["MemoryCurrent"], 1024)
        self.assertEqual(counters["TasksCurrent"], 0)
        for key in ("TasksMax", "CPUUsageNSec", "IOReadBytes", "MemoryPeak"):
            self.assertIsNone(counters[key])
        result = outcome(state()+"\nNRestarts=3")
        svcctl.transform("restart-count", result)
        self.assertEqual(result["data"]["automatic_restarts"], 3)
        result = outcome(state())
        svcctl.transform("restart-count", result)
        self.assertEqual(result["exit_code"], 7)
        self.assertIsNone(result["data"]["automatic_restarts"])

    def test_invalid_properties_fail_closed(self):
        for bad in ("", "ActiveState=active", state()+"\nActiveState=failed",
                    state()+"\nUnexpectedField=value", state()+"\nother output"):
            with self.assertRaises(remote.RemoteError):
                svcctl.transform("status", outcome(bad))

    def test_cli_orders_and_rejections(self):
        with patch.object(svcctl, "ansible_probe", side_effect=lambda *a, **k: outcome(state())) as probe:
            for args in (["-i", str(self.path), "status", "lab01"],
                         ["status", "lab01", "-i", str(self.path)]):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    rc = svcctl.main([*args, "--unit", "example.service", "--format", "json"])
                self.assertEqual(rc, 0, out.getvalue())
                data = json.loads(out.getvalue())
                self.assertEqual(data["unit"], "example.service")
                self.assertFalse(data["changed"])
                self.assertTrue(data["data"]["active"])
            self.assertEqual(probe.call_args.kwargs["unit"], "example.service")
            for host, unit in (("off01", "example.service"), ("all", "example.service"),
                               ("lab01", "*.service")):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    rc = svcctl.main(["status", host, "-i", str(self.path),
                                      "--unit", unit, "--format", "json"])
                self.assertEqual(rc, 3, out.getvalue())
            self.assertEqual(probe.call_count, 2)

    @unittest.skipUnless(shutil.which("ansible") and shutil.which("systemctl"),
                         "Native Ansible/systemctl unavailable")
    def test_native_systemd_local_fixture(self):
        # Manager must exist in the disposable runner; containers without
        # systemd are explicitly skipped, not counted as service tests.
        manager = remote.run_process([shutil.which("systemctl"), "show",
                                      "--property=Version", "--no-pager"], 5)
        if manager["rc"] != 0 or "Version=" not in manager["stdout"]:
            self.skipTest("No accessible systemd manager in disposable runner")
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            inventory, env = remote.prepare_ansible(directory, remote.select_target(self.path, "lab01"))
            inventory.write_text(json.dumps({"all": {"hosts": {"sasd_target": {
                "ansible_connection": "local", "ansible_python_interpreter": sys.executable}}}}))
            # Read-only queries against the runner's own manager.
            for command in ("list", "failed", "enabled", "timers", "sockets",
                            "status", "resources", "restart-count", "dependencies", "verify"):
                with self.subTest(command=command):
                    operation = "service." + command
                    unit = "systemd-journald.service" if operation in remote.SERVICE_UNIT_OPERATIONS else None
                    module, arguments = remote.operation_spec(operation, unit=unit)
                    run = remote.run_process([shutil.which("ansible"), "sasd_target", "-i", str(inventory),
                        "-c", "local", "-m", module, "-a", json.dumps(arguments)], 30, cwd=directory, env=env)
                    path = directory / "result.json"
                    native = json.loads(path.read_text())
                    path.unlink()
                    self.assertEqual(run["rc"], 0, (command, native))
                    self.assertEqual(native["status"], "ok")
                    result = {"exit_code": 0, "data": native["data"]}
                    svcctl.transform(command, result)
                    if command == "verify":
                        self.assertIn("verification_passed", result["data"])
                    elif command == "restart-count":
                        self.assertIsInstance(result["data"]["automatic_restarts"], int)
                    else:
                        self.assertEqual(result["exit_code"], 0)


if __name__ == "__main__":
    unittest.main()

