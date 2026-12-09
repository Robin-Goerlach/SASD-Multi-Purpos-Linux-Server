"""Regression checks for hardening, health, logging, and integrity profiles."""

import json
from pathlib import Path
import tempfile
import unittest

import sasd_health
import sasd_backup
import sasd_logging
import sasd_security


ROOT = Path(__file__).resolve().parents[1]


class SecurityProfileTests(unittest.TestCase):
    def setUp(self):
        self.security = json.loads((ROOT / "config/security.example.json").read_text())
        self.logging = json.loads((ROOT / "config/logging.example.json").read_text())
        self.backup = json.loads((ROOT / "config/backup.example.json").read_text())

    def test_security_inventory_and_rendered_invariants(self):
        sasd_health.validate_config(self.security)
        files = sasd_security.render(self.security)
        self.assertTrue(files["libexec/sasd-health"].startswith("#!/usr/bin/env python3"))
        self.assertEqual(self.security, json.loads(files["security/security.json"]))
        sysctl = files["sysctl/90-sasd-security.conf"]
        self.assertIn("net.ipv4.ip_forward = 0", sysctl)
        self.assertIn("net.ipv6.conf.all.forwarding = 0", sysctl)
        audit = files["audit/90-sasd.rules"]
        self.assertIn("-w /etc/ssh -p wa -k ssh_config", audit)
        self.assertNotIn("-D\n", audit)
        self.assertNotIn("-e 2\n", audit)
        self.assertIn("NoNewPrivileges=yes", files[
            "systemd/drop-ins/sasd-hostapd.service.d/90-sasd-hardening.conf"
        ])

    def test_rejects_unsafe_security_thresholds(self):
        with self.assertRaises(ValueError):
            sasd_health.validate_config(self.security | {
                "disk_warning_percent": 95,
                "disk_critical_percent": 85,
            })
        with self.assertRaises(ValueError):
            sasd_health.validate_config(self.security | {"expected_tcp_ports": [22, 22]})

    def test_listener_parser_ignores_loopback(self):
        value = (
            "LISTEN 0 128 127.0.0.1:9999 0.0.0.0:*\n"
            "LISTEN 0 128 192.168.21.1:22 0.0.0.0:*\n"
            "UNCONN 0 0 0.0.0.0:67 0.0.0.0:*\n"
        )
        self.assertEqual({22, 67}, sasd_health.listener_ports(value))
        self.assertEqual(
            {22: {"192.168.21.1"}, 67: {"0.0.0.0"}},
            sasd_health.listener_bindings(value),
        )

    def test_journal_upload_is_tls_and_has_no_secret_content(self):
        files = sasd_logging.render(self.logging)
        upload = files["journal-upload.conf"]
        self.assertIn("URL=https://mon01.kle.rnd.sasd.de:19532", upload)
        self.assertIn("TrustedCertificateFile=", upload)
        self.assertNotIn("BEGIN PRIVATE KEY", upload)

    def test_rsyslog_relp_uses_queue_and_tls(self):
        config = self.logging | {"mode": "rsyslog"}
        rendered = sasd_logging.render(config)["60-sasd-remote.conf"]
        self.assertIn('type="omrelp"', rendered)
        self.assertIn('tls="on"', rendered)
        self.assertIn('queue.saveOnShutdown="on"', rendered)

    def test_render_refuses_existing_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                sasd_security.write_files({}, Path(directory))

    def test_backup_inventory_contains_no_embedded_secret(self):
        sasd_backup.validate(self.backup)
        self.assertTrue(self.backup["password_file"].startswith("/"))
        self.assertNotIn("password_value", self.backup)


if __name__ == "__main__":
    unittest.main()
