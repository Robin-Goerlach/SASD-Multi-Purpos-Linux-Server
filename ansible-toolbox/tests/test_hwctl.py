"""Hardware diagnostics with artificial sysfs trees and local Ansible fixtures."""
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
from sasd_admin import hardware_probes, hwctl, remote
from sasd_admin.inventory import serialize


def outcome(document):
    return {"status": "ok", "exit_code": 0, "data": {"stdout": json.dumps(document), "rc": 0}}


class HardwareTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.sysfs = self.directory / "sys"
        self.sysfs.mkdir()
        self.path = self.directory / "hosts.yml"
        self.path.write_bytes(serialize({"hosts": {"lab01": {
            "ansible_host": "192.0.2.1", "ansible_user": "ops"}}, "children": {}},
            {"off01": {"variables": {"ansible_user": "ops"}, "groups": []}}))

    def put(self, name, value):
        path = self.sysfs / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value)

    def fixture(self, command):
        script = hardware_probes.HARDWARE_PROBE.replace('SYS = Path("/sys")',
                                      "SYS = Path(" + repr(str(self.sysfs)) + ")")
        run = remote.run_process([sys.executable, "-I", "-c", script, command], 5)
        self.assertEqual(run["rc"], 0, run)
        result = outcome(json.loads(run["stdout"]))
        hwctl.transform(command, result)
        return result

    def test_temperature_and_fan(self):
        self.put("class/thermal/thermal_zone0/type", "cpu-thermal\n")
        self.put("class/thermal/thermal_zone0/temp", "46500\n")
        self.put("class/thermal/thermal_zone0/trip_point_0_temp", "80000")
        self.put("class/thermal/thermal_zone0/trip_point_0_type", "critical")
        self.put("class/hwmon/hwmon0/name", "test")
        self.put("class/hwmon/hwmon0/temp1_input", "47000")
        self.put("class/hwmon/hwmon0/fan1_input", "0")
        rows = self.fixture("temperature")["data"]["records"]
        self.assertEqual(rows[0]["temperature_millicelsius"], 46500)
        self.assertEqual(rows[1]["raw_temp_input"], 47000)
        self.assertEqual(self.fixture("thermal-zones")["data"]["records"][0]["trips"][0]
                         ["temperature_millicelsius"], 80000)
        self.assertEqual(self.fixture("fans")["data"]["records"][0]["rpm"], 0)
        self.put("class/hwmon/hwmon0/fan1_input", "unavailable")
        result = self.fixture("fans")
        self.assertEqual(result["exit_code"], 7)
        self.assertIsNone(result["data"]["records"][0]["rpm"])

    def test_battery_ecc_watchdog(self):
        self.put("class/power_supply/BAT0/type", "Battery")
        self.put("class/power_supply/BAT0/capacity", "75")
        self.put("class/power_supply/BAT0/energy_full", "40000000")
        self.put("class/power_supply/AC/type", "Mains")
        self.put("class/power_supply/AC/online", "1")
        self.assertEqual(len(self.fixture("power")["data"]["records"]), 2)
        row = self.fixture("battery")["data"]["records"][0]
        self.assertEqual(row["capacity_percent"], 75)
        self.assertIsNone(row["charge_full_microamp_hour"])
        self.put("devices/system/edac/mc/mc0/ce_count", "0")
        self.put("devices/system/edac/mc/mc0/ue_count", "2")
        self.assertEqual(self.fixture("ecc")["data"]["records"][0]["uncorrected_errors"], 2)
        self.put("class/watchdog/watchdog0/state", "inactive")
        self.put("class/watchdog/watchdog0/timeout", "30")
        self.assertEqual(self.fixture("watchdog")["data"]["records"][0]["timeout_seconds"], 30)

    def test_unavailable_and_throttle_bits(self):
        for command in ("fans", "battery", "ecc", "watchdog", "throttling", "firmware"):
            self.assertEqual(self.fixture(command)["exit_code"], 5)
        report = hwctl.decode_throttle((1<<0)|(1<<18)|(1<<30))
        self.assertTrue(report["flags"]["undervoltage_now"])
        self.assertTrue(report["flags"]["throttling_occurred"])
        self.assertFalse(report["flags"]["throttled_now"])
        self.assertEqual(report["unknown_bits"], 1<<30)
        result = outcome({"records": [{"mask": 0}], "read_errors": 0})
        hwctl.transform("throttling", result)
        self.assertEqual(result["exit_code"], 0)
        self.assertFalse(any(result["data"]["throttling"]["flags"].values()))
        # No firmware executable needed: substitute a synthetic query result.
        self.put("firmware/devicetree/base/model", "Raspberry Pi 4 Model B\n")
        script = hardware_probes.HARDWARE_PROBE.replace('SYS = Path("/sys")',
            "SYS = Path(" + repr(str(self.sysfs)) + ")").replace(
            'value = firmware_command("get_throttled")', 'value = "throttled=0x50001"')
        run = remote.run_process([sys.executable, "-I", "-c", script, "throttling"], 5)
        self.assertEqual(run["rc"], 0, run)
        self.assertEqual(json.loads(run["stdout"])["records"][0]["mask"], 0x50001)

    def test_validation_and_registry(self):
        for bad in ({"records": [{"mask": True}], "read_errors": 0},
                    {"records": [{"mask": -1}], "read_errors": 0},
                    {"records": [{"mask": 0, "secret": "x"}], "read_errors": 0},
                    {"records": [], "read_errors": True}):
            with self.assertRaises(remote.RemoteError):
                hwctl.transform("throttling", outcome(bad))
        self.assertEqual(set(remote.HARDWARE_OPERATIONS),
                         {"hardware." + name for name in hwctl.DESCRIPTIONS})
        for name in hardware_probes.HARDWARE_COMMANDS:
            module, spec = remote.operation_spec("hardware." + name)
            self.assertEqual(module, "ansible.builtin.command")
            self.assertEqual(spec["argv"][5:8], ["python3", "-I", "-c"])
            self.assertEqual(spec["argv"][-1], name)
        self.assertEqual(remote.operation_spec("hardware.virtualization"), remote.OPERATIONS["facts"])

    def test_cli_orders_and_private_failure(self):
        with patch.object(hwctl, "ansible_probe", side_effect=lambda *a: outcome({
                "records": [{"mask": 0}], "read_errors": 0})) as probe:
            for args in (["-i", str(self.path), "throttling", "lab01"],
                         ["throttling", "lab01", "-i", str(self.path)]):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    code = hwctl.main([*args, "--format", "json"])
                self.assertEqual(code, 0, out.getvalue())
                self.assertFalse(json.loads(out.getvalue())["changed"])
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(hwctl.main(["fans", "off01", "-i", str(self.path)]), 3)
            self.assertEqual(probe.call_count, 2)
        with patch.object(hwctl, "ansible_probe", return_value={"status": "failed",
                "exit_code": 7, "data": {"stdout": "PRIVATE", "stderr": "PRIVATE", "rc": 124}}):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                code = hwctl.main(["fans", "lab01", "-i", str(self.path)])
            self.assertEqual(code, 6)
            self.assertNotIn("PRIVATE", out.getvalue())

    @unittest.skipUnless(shutil.which("ansible"), "Ansible unavailable")
    def test_native_local_callback(self):
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            inventory, env = remote.prepare_ansible(directory, remote.select_target(self.path, "lab01"))
            inventory.write_text(json.dumps({"all":{"hosts":{"sasd_target":{
                "ansible_connection":"local","ansible_python_interpreter":sys.executable}}}}))
            module, spec = remote.operation_spec("hardware.info")
            run = remote.run_process([shutil.which("ansible"), "sasd_target", "-i", str(inventory),
                "-c", "local", "-m", module, "-a", json.dumps(spec)], 30, cwd=directory, env=env)
            data = json.loads((directory / "result.json").read_text())
            self.assertEqual(run["rc"], 0, (run["rc"], data["status"]))
            result = {"exit_code": 0, "data": data["data"]}
            hwctl.transform("info", result)
            self.assertTrue(result["data"]["records"][0]["architecture"])
            # Optional DMI access can fail on the runner; preserve the observed fields.


if __name__ == "__main__":
    unittest.main()

