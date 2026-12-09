"""DNS fixtures, private DHCP data handling and native local Ansible test."""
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
from sasd_admin import dnsctl, dhcpctl, dhcp_probes, remote
from sasd_admin.inventory import InventoryError, serialize

REPLY = """;; Got answer:
;; ->>HEADER<<- opcode: QUERY, status: NOERROR, id: 123
;; flags: qr rd ra ad; QUERY: 1, ANSWER: 1, AUTHORITY: 0, ADDITIONAL: 0

;; ANSWER SECTION:
lab.example. 60 IN A 192.0.2.10

;; Query time: 2 msec
;; SERVER: 192.0.2.53#53(192.0.2.53) (UDP)
"""
def outcome(stdout, rc=0):
    return {"status": "ok" if rc == 0 else "failed", "exit_code": 0 if rc == 0 else 7,
            "data": {"stdout": stdout, "rc": rc, "stderr": ""}}

class DNSDHCPTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.path = self.directory / "hosts.yml"
        self.path.write_bytes(serialize({"hosts": {"lab01": {"ansible_host": "192.0.2.1",
            "ansible_user": "ops"}}, "children": {}},
            {"off01": {"variables": {"ansible_user": "ops"}, "groups": []}}))

    def test_dns_fixed_registry(self):
        module, spec = remote.operation_spec("dns.records", query_name="lab.example",
                                               dns_server="192.0.2.53", record_type="AAAA")
        self.assertEqual(module, "ansible.builtin.command")
        self.assertEqual(spec["argv"][5:12], ["dig", "-r", "@192.0.2.53", "-q",
                                               "lab.example.", "-t", "AAAA"])
        _, spec = remote.operation_spec("dns.reverse", query_name="192.0.2.10", dns_server="::1")
        self.assertIn("10.2.0.192.in-addr.arpa.", spec["argv"])
        self.assertIn("PTR", spec["argv"])
        _, spec = remote.operation_spec("dns.dnssec", query_name="lab.example", dns_server="::1")
        self.assertIn("+dnssec", spec["argv"])
        for name, server, kind in (("-x", "::1", "A"), ("a;id", "::1", "A"),
                                   ("lab.example", "example.com", "A"),
                                   ("lab.example", "fe80::1%eth0", "A"),
                                   ("lab.example", "::1", "AXFR")):
            with self.assertRaises(InventoryError):
                remote.operation_spec("dns.records", query_name=name, dns_server=server, record_type=kind)
        with self.assertRaises(InventoryError):
            remote.operation_spec("cpu.load", dns_server="::1")

    def test_dns_response_and_failures(self):
        data = dnsctl.parse_dig(REPLY)
        self.assertEqual(data["answers"][0]["rdata"], "192.0.2.10")
        self.assertEqual(data["query_time_ms"], 2)
        self.assertTrue(data["authenticated_data"])
        self.assertFalse(data["local_dnssec_validation"])
        negative = REPLY.replace("NOERROR", "NXDOMAIN").replace("ANSWER: 1", "ANSWER: 0").replace(
            ";; ANSWER SECTION:\nlab.example. 60 IN A 192.0.2.10\n", "")
        self.assertEqual(dnsctl.parse_dig(negative)["answers"], [])
        self.assertEqual(dnsctl.parse_dig(negative)["rcode"], "NXDOMAIN")
        for bad in ("", REPLY.replace("ANSWER: 1", "ANSWER: 2"), REPLY + REPLY):
            with self.assertRaises(remote.RemoteError):
                dnsctl.parse_dig(bad)

    def test_dns_cli_scope_and_target(self):
        with patch.object(dnsctl, "ansible_probe", side_effect=lambda *a, **k: outcome(REPLY)) as probe:
            for args in (["-i", str(self.path), "records", "lab01"],
                         ["records", "lab01", "-i", str(self.path)]):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    rc = dnsctl.main([*args, "--name", "lab.example", "--server", "192.0.2.53",
                                       "--format", "json"])
                self.assertEqual(rc, 0, out.getvalue())
                self.assertEqual(json.loads(out.getvalue())["data"]["rcode"], "NOERROR")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(dnsctl.main(["records", "off01", "-i", str(self.path),
                    "--name", "lab.example", "--server", "192.0.2.53"]), 3)
            self.assertEqual(probe.call_count, 2)

    def test_dhcp_fixture_and_pool(self):
        config, leases = self.directory / "dnsmasq.conf", self.directory / "dnsmasq.leases"
        config.write_text("port=0\ninterface=wlan0\nbind-interfaces\ndhcp-authoritative\n"
                          "dhcp-range=192.0.2.100,192.0.2.149,255.255.255.0,12h\n"
                          "dhcp-option=option:router\ndhcp-leasefile="+str(leases)+"\n")
        leases.write_text("0 aa:bb:cc:dd:ee:ff 192.0.2.100 PRIVATE_HOST PRIVATE_CLIENT\n"
                          "1 aa:bb:cc:dd:ee:00 192.0.2.101 OLD_HOST OLD_CLIENT\n"
                          "0 aa:bb:cc:dd:ee:01 192.0.2.100 DUPLICATE DUPLICATE\n")
        script = dhcp_probes.DHCP_PROBE.replace("/etc/sasd-ap/dnsmasq.conf", str(config)).replace(
            "/var/lib/sasd-ap/dnsmasq.leases", str(leases))
        for command in remote.DHCP_FILE_COMMANDS:
            run = remote.run_process([sys.executable, "-I", "-c", script, command], 5)
            self.assertEqual(run["rc"], 0, run)
            self.assertNotIn("PRIVATE", run["stdout"])
            self.assertNotIn("aa:bb", run["stdout"])
            report = dhcpctl.report_view(command, run["stdout"])
            if command == "pool":
                self.assertEqual(report["configured_addresses"], 50)
                self.assertEqual(report["recorded_active_addresses"], 1)
                self.assertIsNone(report["actual_available_addresses"])
            elif command == "expired":
                self.assertEqual(len(report["leases"]), 1)
            elif command == "conflicts":
                self.assertEqual(report["duplicate_active_records"][0]["count"], 2)
                self.assertFalse(report["live_conflict_detection_performed"])
        config.write_text(config.read_text()+"conf-dir=/etc/dnsmasq.d\n")
        run = remote.run_process([sys.executable, "-I", "-c", script, "pool"], 5)
        self.assertNotEqual(run["rc"], 0)
        leases.unlink()
        run = remote.run_process([sys.executable, "-I", "-c", script, "leases"], 5)
        self.assertNotEqual(run["rc"], 0)

    def test_dhcp_invalid_and_service_reuse(self):
        for raw in ('{}', '{"observed_epoch":1,"leases":[{"address":"bad","expiry_epoch":0}]}',
                    '{"observed_epoch":1,"leases":[{"address":"192.0.2.1","expiry_epoch":true}]}'):
            with self.assertRaises(remote.RemoteError):
                dhcpctl.report_view("leases", raw)
        with patch.object(dhcpctl, "ansible_probe", return_value=outcome(
                "Id=sasd-dhcp.service\nLoadState=loaded\nActiveState=active\nSubState=running")) as probe:
            self.assertTrue(dhcpctl.execute({}, "status", 30)["data"]["active"])
            probe.assert_called_once_with({}, "service.status", 30, unit="sasd-dhcp.service")
        with patch.object(dhcpctl, "ansible_probe", return_value=outcome("PRIVATE", 124)):
            result = dhcpctl.execute({}, "leases", 30)
            self.assertEqual(result["exit_code"], 6)
            self.assertNotIn("PRIVATE", json.dumps(result))

    @unittest.skipUnless(shutil.which("ansible"), "Ansible unavailable")
    def test_native_local_nss(self):
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            inventory, env = remote.prepare_ansible(directory, remote.select_target(self.path, "lab01"))
            inventory.write_text(json.dumps({"all":{"hosts":{"sasd_target":{
                "ansible_connection":"local","ansible_python_interpreter":sys.executable}}}}))
            module, spec = remote.operation_spec("network.dns", query_name="localhost")
            run = remote.run_process([shutil.which("ansible"),"sasd_target","-i",str(inventory),
                "-c","local","-m",module,"-a",json.dumps(spec)],30,cwd=directory,env=env)
            data = json.loads((directory / "result.json").read_text())
            self.assertEqual(run["rc"], 0, run)
            with patch.object(dnsctl, "ansible_probe", return_value={"exit_code":0,"data":data["data"]}):
                report = dnsctl.execute({}, "lookup", 30, "localhost")
            self.assertTrue(report["data"]["addresses"])

if __name__ == "__main__":
    unittest.main()
