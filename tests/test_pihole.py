"""Regression checks for the native Pi-hole integration profile."""

import json
from pathlib import Path
import unittest

import sasd_pihole


class PiholeProfileTests(unittest.TestCase):
    def setUp(self):
        example = Path(__file__).resolve().parents[1] / "config/pihole.example.json"
        self.site = json.loads(example.read_text())

    def settings(self):
        return dict(sasd_pihole.render_settings(self.site))

    def test_binds_dns_and_https_to_wlan(self):
        settings = self.settings()
        self.assertEqual("wlan0", settings["dns.interface"])
        self.assertEqual("BIND", settings["dns.listeningMode"])
        self.assertEqual("53", settings["dns.port"])
        self.assertEqual("false", settings["dhcp.active"])
        self.assertEqual("192.168.21.1:8443s", settings["webserver.port"])
        self.assertEqual("+127.0.0.1,+192.168.21.0/24", settings["webserver.acl"])

    def test_local_records_and_aliases_are_declarative(self):
        settings = self.settings()
        self.assertEqual(
            "inf01.kle.rnd.sasd.de,inf01,pihole.kle.rnd.sasd.de,pihole,192.168.21.1",
            settings["dns.hostRecord"],
        )
        hosts = json.loads(settings["dns.hosts"])
        self.assertIn("192.168.20.251 rndpc01.kle.rnd.sasd.de rndpc01", hosts)
        self.assertIn("192.168.20.254 fritz01.kle.rnd.sasd.de fritz01", hosts)
        self.assertEqual(
            [
                "dns.kle.rnd.sasd.de,inf01.kle.rnd.sasd.de",
                "jump.kle.rnd.sasd.de,inf01.kle.rnd.sasd.de",
            ],
            json.loads(settings["dns.cnameRecords"]),
        )

    def test_rejects_unsafe_or_ambiguous_inventory(self):
        invalid_settings = (
            {"web_domain": "pihole.example.org"},
            {"web_https_port": 53},
            {"upstream_dns": []},
            {"upstream_dns": ["192.168.21.1"]},
            {"local_records": []},
            {"cname_records": [{
                "alias": "inf01.kle.rnd.sasd.de",
                "target": "inf01.kle.rnd.sasd.de",
            }]},
        )
        for change in invalid_settings:
            with self.subTest(change=change), self.assertRaises(ValueError):
                sasd_pihole.validate_site(self.site | change)


if __name__ == "__main__":
    unittest.main()
