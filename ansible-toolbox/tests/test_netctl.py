"""Network CLI tests: synthetic results and local read-only native probes."""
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
from sasd_admin import netctl, remote
from sasd_admin.inventory import InventoryError, serialize


def outcome(stdout, rc=0):
    return {"status": "ok" if rc == 0 else "failed",
            "exit_code": 0 if rc == 0 else 7,
            "data": {"stdout": stdout, "stderr": "", "rc": rc}}


class NetworkTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "hosts.yml"
        self.path.write_bytes(serialize({"hosts": {
            "lab01": {"ansible_host": "192.0.2.1", "ansible_user": "ops"}},
            "children": {}}, {"off01": {"variables": {"ansible_user": "ops"}, "groups": []}}))

    def test_fixed_registry(self):
        self.assertEqual({"network." + name for name in netctl.DESCRIPTIONS},
                         set(remote.NETWORK_OPERATIONS) | {"network.dns"})
        for operation in remote.NETWORK_OPERATIONS:
            module, args = remote.operation_spec(operation)
            self.assertEqual(module, "ansible.builtin.command")
            self.assertEqual(args["argv"][:5], ["/usr/bin/timeout", "--kill-after=2s",
                              "20s", "/usr/bin/env", "LC_ALL=C"])
            with self.assertRaises(InventoryError):
                remote.operation_spec(operation, query_name="localhost")
        for value in ("localhost", "example.test", "example.test.", "xn--bcher-kva.example"):
            module, args = remote.operation_spec("network.dns", query_name=value)
            self.assertEqual(module, "ansible.builtin.command")
            self.assertEqual(args["argv"][-3:], ["ahosts", "--", value])
        for bad in (None, "", "-x", "a..b", "a;id", "a\nb", "*", "a/b",
                    "{{ lookup('pipe','id') }}", "x"*64+".test", ".",
                    "https://example.test", "a"*254):
            with self.assertRaises(InventoryError):
                remote.operation_spec("network.dns", query_name=bad)

    def test_interface_counters(self):
        records = [{"ifname": "eth0", "stats64": {"rx": {"errors": 3, "dropped": 0,
                    "packets": 100}, "tx": {"errors": 0, "dropped": 1, "packets": 20}}},
                   {"ifname": "eth1", "stats": {"rx": {"errors": 1}}},
                   {"ifname": "lo"}]
        result = outcome(json.dumps(records))
        netctl.transform("errors", result)
        rows = result["data"]["interface_errors"]
        self.assertEqual(rows[0]["rx_errors"], 3)
        self.assertEqual(rows[0]["rx_dropped"], 0)
        self.assertEqual(rows[1]["rx_errors"], 1)
        self.assertIsNone(rows[1]["tx_errors"])
        self.assertIsNone(rows[2]["rx_packets"])
        self.assertNotIn("stdout", result["data"])
        for bad in ("{}", "null", "[1]", "[{}]"):
            with self.assertRaises(remote.RemoteError):
                netctl.transform("errors", outcome(bad))

    def test_forwarding_and_time_sync(self):
        result = outcome("net.ipv4.ip_forward = 0\nnet.ipv6.conf.all.forwarding = 1")
        netctl.transform("forwarding", result)
        self.assertFalse(result["data"]["ipv4_forwarding"])
        self.assertTrue(result["data"]["ipv6_global_forwarding"])
        for bad in ("net.ipv4.ip_forward = 0", "net.ipv4.ip_forward=2\nnet.ipv6.conf.all.forwarding=0",
                    "net.ipv4.ip_forward=0\nnet.ipv4.ip_forward=1\nnet.ipv6.conf.all.forwarding=0"):
            with self.assertRaises(remote.RemoteError):
                netctl.transform("forwarding", outcome(bad))
        result = outcome("CanNTP=yes\nNTP=yes\nNTPSynchronized=no")
        netctl.transform("time-sync", result)
        self.assertTrue(result["data"]["ntp_enabled"])
        self.assertFalse(result["data"]["ntp_synchronized"])
        with self.assertRaises(remote.RemoteError):
            netctl.transform("time-sync", outcome("CanNTP=yes\nNTP=yes"))

    def test_resolver_and_firewall_failure(self):
        result = outcome("192.0.2.1 STREAM example.test\n192.0.2.1 DGRAM\n2001:db8::1 STREAM")
        netctl.transform("dns", result)
        self.assertEqual(result["data"]["addresses"], ["192.0.2.1", "2001:db8::1"])
        result = outcome("", 2)
        netctl.transform("dns", result)
        self.assertEqual(result["exit_code"], 7)
        self.assertNotIn("addresses", result["data"])
        result = outcome('{"nftables":[{"metainfo":{"json_schema_version":1}}]}')
        netctl.transform("firewall-status", result)
        self.assertEqual(len(result["data"]["nftables"]), 1)
        for bad in ("{}", '{"nftables":null}', '{"nftables":[1]}'):
            with self.assertRaises(remote.RemoteError):
                netctl.transform("firewall-status", outcome(bad))
        result = outcome("", 1)
        netctl.transform("firewall-status", result)
        self.assertEqual(result["exit_code"], 7)
        self.assertNotIn("nftables", result["data"])
        result = outcome("", 124)
        netctl.transform("routes", result)
        self.assertEqual(result["exit_code"], 6)

    def test_cli_orders_and_invalid_targets(self):
        with patch.object(netctl, "ansible_probe", side_effect=lambda *a, **k: outcome("[]")) as probe:
            for args in (["-i", str(self.path), "routes", "lab01"],
                         ["routes", "lab01", "-i", str(self.path)]):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    rc = netctl.main([*args, "--format", "json"])
                self.assertEqual(rc, 0, out.getvalue())
                data = json.loads(out.getvalue())
                self.assertEqual(data["tool_id"], "network.routes")
                self.assertEqual(data["data"]["routes"], [])
                self.assertFalse(data["changed"])
            for name in ("all", "off01", "*"):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(netctl.main(["routes", name, "-i", str(self.path)]), 3)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(netctl.main(["dns", "lab01", "-i", str(self.path),
                                             "--name", "a;id"]), 3)
            self.assertEqual(probe.call_count, 2)

    @unittest.skipUnless(shutil.which("ansible") and shutil.which("ip") and shutil.which("ss"),
                         "Native Ansible/iproute2 unavailable")
    def test_native_local_network_probes(self):
        # No external DNS, port scans, firewall privilege or network changes.
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            inventory, env = remote.prepare_ansible(directory, remote.select_target(self.path, "lab01"))
            inventory.write_text(json.dumps({"all": {"hosts": {"sasd_target": {
                "ansible_connection": "local", "ansible_python_interpreter": sys.executable}}}}))
            for command in ("interfaces", "addresses", "routes", "routes6", "listeners",
                            "connections", "statistics", "errors", "neighbors", "bridges",
                            "dns-config", "dns"):
                with self.subTest(command=command):
                    operation = "network." + command
                    module, arguments = remote.operation_spec(
                        operation, query_name="localhost" if command == "dns" else None)
                    run = remote.run_process([shutil.which("ansible"), "sasd_target", "-i", str(inventory),
                        "-c", "local", "-m", module, "-a", json.dumps(arguments)], 30, cwd=directory, env=env)
                    path = directory / "result.json"
                    native = json.loads(path.read_text())
                    path.unlink()
                    self.assertEqual(run["rc"], 0, (command, native))
                    self.assertEqual(native["status"], "ok")
                    result = {"exit_code": 0, "data": native["data"]}
                    netctl.transform(command, result)
                    self.assertEqual(result["exit_code"], 0)

if __name__ == "__main__":
    unittest.main()

