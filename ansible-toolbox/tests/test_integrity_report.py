"""Synthetic reports only; never execute scanners or use real evidence."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sasd_admin import integrity_report as report


class IntegrityReportTests(unittest.TestCase):
    def setUp(self):
        self.base = {
            "schema_version": 1, "checked_at_utc": "2026-12-17T06:00:00+00:00",
            "baseline_updated": False, "status": "ok",
            "checks": [{"name": name, "status": "ok", "exit_code": 0,
                        "summary": "PRIVATE-MARKER"} for name in sorted(report.BASE)],
        }

    def project(self, doc):
        return report.project(json.dumps(doc).encode())

    def test_projection_and_missing_scanner(self):
        data = self.project(self.base)
        self.assertTrue(data["all_listed_checks_returned"])
        self.assertFalse(data["source_authenticity_verified"])
        self.assertFalse(data["integrity_verified"])
        self.assertNotIn("PRIVATE-MARKER", json.dumps(data))
        self.base["checks"][0] = {"name": "aide", "status": "not-installed"}
        data = self.project(self.base)
        self.assertEqual(data["reported_status"], "ok")
        self.assertFalse(data["all_listed_checks_returned"])
        self.base["checks"][1] = {"name": "check-support-status", "status": "error",
                                  "reason": "timeout"}
        self.base["status"] = "finding"
        self.assertEqual(self.project(self.base)["reported_status"], "finding")

    def test_reject_inconsistent_reports(self):
        for changes in ({"schema_version": True}, {"baseline_updated": True},
                        {"status": "finding"}, {"checked_at_utc": "2026-12-17T06:00:00"},
                        {"checks": self.base["checks"][:-1]},
                        {"checks": self.base["checks"] + [self.base["checks"][0]]}):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    self.project(dict(self.base, **changes))
        malformed = copy.deepcopy(self.base)
        malformed["checks"][0]["exit_code"] = True
        with self.assertRaises(ValueError):
            self.project(malformed)
        with self.assertRaises(ValueError):
            report.project(json.dumps(self.base).replace(
                '"schema_version": 1', '"schema_version": 1, "schema_version": 1').encode())

    def test_private_file_and_cli_rejection(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "report.json"
            path.write_text(json.dumps(self.base))
            path.chmod(0o600)
            self.assertEqual(report.read_private(path)["reported_status"], "ok")
            def reject(candidate):
                result = subprocess.run([sys.executable, "-I", report.__file__, str(candidate)],
                                        capture_output=True, timeout=5)
                self.assertEqual(result.returncode, 3)
                self.assertEqual(result.stdout, b"")
                self.assertNotIn(b"PRIVATE-MARKER", result.stderr)
            path.chmod(0o644)
            reject(path)
            path.chmod(0o600)
            alias = Path(work) / "alias"
            alias.symlink_to(path)
            reject(alias)
            alias.unlink()
            os.link(path, alias)
            reject(path)
            alias.unlink()
            os.mkfifo(alias, 0o600)
            reject(alias)
            alias.unlink()
            reject(alias)
            path.write_bytes(b"x" * (report.LIMIT + 1))
            reject(path)


if __name__ == "__main__":
    unittest.main()
