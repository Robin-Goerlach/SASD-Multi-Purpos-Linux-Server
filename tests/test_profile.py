"""Regression checks for the isolation settings and secret handling."""

import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import sasd_ap


class ProfileTests(unittest.TestCase):
    def setUp(self):
        example = Path(__file__).resolve().parents[1] / "config/site.example.json"
        self.site = json.loads(example.read_text())
        self.passphrase = b"example-only-separate-secret"

    def test_isolated_default_configuration(self):
        files = sasd_ap.render(self.site, self.passphrase)
        dhcp = files[sasd_ap.CONFIG / "dnsmasq.conf"]
        self.assertIn("interface=wlan0\n", dhcp)
        self.assertIn("port=0\n", dhcp)
        self.assertIn("dhcp-option=option:router\n", dhcp)
        self.assertIn("dhcp-option=option:dns-server\n", dhcp)
        firewall = files[sasd_ap.CONFIG / "firewall.nft"]
        self.assertIn("hook forward priority filter; policy drop;", firewall)
        self.assertIn('iifname "wlan0" ip saddr 192.168.21.0/24 ip daddr 192.168.21.1 tcp dport 22',
                      firewall)
        ssh = files[sasd_ap.CONFIG / "sshd.conf"]
        self.assertIn("ListenAddress 192.168.21.1:22\n", ssh)
        self.assertIn("AuthenticationMethods publickey\n", ssh)
        self.assertIn("AllowTcpForwarding no\nPermitOpen none\n", ssh)

    def test_permitted_jump_uses_only_configured_ip_and_port(self):
        self.site["ssh_jump_targets"] = ["192.168.20.251", "192.168.20.10"]
        ssh = sasd_ap.render(self.site, self.passphrase)[sasd_ap.CONFIG / "sshd.conf"]
        self.assertIn("AllowTcpForwarding local\nPermitOpen 192.168.20.251:22 192.168.20.10:22\n", ssh)

    def test_wlan_secret_is_derived_and_never_used_as_plaintext(self):
        files = sasd_ap.render(self.site, self.passphrase)
        expected = hashlib.pbkdf2_hmac("sha1", self.passphrase, b"SASD-RND", 4096, 32).hex()
        self.assertIn(f"wpa_psk={expected}\n", files[sasd_ap.CONFIG / "hostapd.conf"])
        self.assertTrue(all(self.passphrase.decode() not in body for body in files.values()))
        self.assertTrue(all(expected not in body for path, body in files.items()
                            if path.name != "hostapd.conf"))

    def test_rejects_bad_subnets_and_input_injections(self):
        invalid_settings = (
            {"dhcp_start": "192.168.20.100"},
            {"dhcp_start": "192.168.21.1"},
            {"ap_interface": "eth0"},
            {"ap_interface": 'wlan0" accept'},
            {"ssid": "wifi\nwpa=0"},
            {"admin_user": "root"},
            {"ssh_jump_targets": ["192.168.21.5"]},
            {"ssh_jump_targets": ["example.org:2222"]},
            {"channel": True},
        )
        for change in invalid_settings:
            with self.subTest(change=change), self.assertRaises(ValueError):
                sasd_ap.validate_site(self.site | change)

    def test_rejects_secret_readable_by_other_users(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "wifi.pass"
            path.write_bytes(self.passphrase + b"\n")
            path.chmod(0o644)
            with self.assertRaises(ValueError):
                sasd_ap.read_passphrase(path)
            path.chmod(0o600)
            self.assertEqual(self.passphrase, sasd_ap.read_passphrase(path))


if __name__ == "__main__":
    unittest.main()
