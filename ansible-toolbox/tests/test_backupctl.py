"""Synthetic backup evidence and native bounded local Ansible query tests."""
import contextlib
import copy
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sasd_admin import backupctl, backup_evidence as evidence, remote
from sasd_admin.inventory import InventoryError, serialize

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/backup-evidence.example.json"
NOW = datetime(2026, 1, 3, 10, tzinfo=timezone.utc)


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.path = self.directory / "hosts.yml"
        self.path.write_bytes(serialize({"hosts": {"lab01": {
            "ansible_host": "192.0.2.1", "ansible_user": "ops"}}, "children": {}},
            {"off01": {"variables": {"ansible_user": "ops"}, "groups": []}}))
        self.document = evidence.load(EXAMPLE.read_bytes())

    def test_strict_schema(self):
        for modification in (
            lambda d: d.update(schema_version=True),
            lambda d: d.update(secret="should not appear"),
            lambda d: d["jobs"][0].update(repository_id="https://user:secret@example"),
            lambda d: d["jobs"][0]["events"][0].update(snapshot_id=None),
            lambda d: d["jobs"][0]["events"][0].update(kind=[]),
            lambda d: d["jobs"][0]["events"][0].update(completed_at_utc="2027-01-01T00:00:00Z"),
            lambda d: d["jobs"][0]["events"][0].update(coverage="full"),
            lambda d: d["jobs"][0].update(capacity={"observed_at_utc":"2026-01-02T00:00:00Z",
                  "total_bytes": 1, "available_bytes": 2}),
            lambda d: d["jobs"].append(copy.deepcopy(d["jobs"][0])),
        ):
            bad = copy.deepcopy(self.document)
            modification(bad)
            with self.assertRaises(evidence.EvidenceError):
                evidence.load(json.dumps(bad))
        for raw in ('{"schema_version":1,"schema_version":2}', "NaN", "x"*262145):
            with self.assertRaises(evidence.EvidenceError):
                evidence.load(raw)

    def test_status_age_restore_and_check(self):
        status = backupctl.view("status", self.document, now=NOW)
        row = status["jobs"][0]
        self.assertEqual(row["age_seconds"], 31*3600)
        self.assertTrue(row["same_snapshot_reported"])
        self.assertEqual(row["last_check"]["coverage"], "subset")
        self.assertFalse(row["live_check_performed"])
        self.assertFalse(status["authenticity_verified"])
        self.assertIsNone(backupctl.view("capacity", self.document, now=NOW)["jobs"][0]["capacity"])
        self.assertTrue(backupctl.view("verify-age", self.document, max_hours=48, now=NOW)
                        ["verification_passed"])
        self.assertFalse(backupctl.view("verify-age", self.document, max_hours=24, now=NOW)
                         ["verification_passed"])
        self.document["jobs"][0]["events"].append({
            "kind": "backup", "outcome": "failed", "completed_at_utc": "2026-01-03T07:00:00Z",
            "snapshot_id": None, "coverage": "unknown", "error_code": "io"})
        self.assertFalse(backupctl.view("verify-age", self.document, max_hours=48, now=NOW)
                         ["verification_passed"])
        self.assertEqual(len(backupctl.view("errors", self.document, now=NOW)["jobs"][0]["events"]), 1)
        with self.assertRaises(InventoryError):
            backupctl.view("status", self.document, "missing", now=NOW)
        with self.assertRaises(remote.RemoteError):
            backupctl.view("status", self.document, now=datetime(2025, 1, 1, tzinfo=timezone.utc))

    def test_restic_adapter_minimal(self):
        report = {"action": "backup", "completed_at_utc": "2026-01-02T03:00:00Z",
                  "output": 'truncated text\n{"message_type":"summary","snapshot_id":"0123456789abcdef","secret":"never emit"}'}
        event = evidence.restic_event(report)
        self.assertEqual(event["snapshot_id"], "0123456789abcdef")
        self.assertNotIn("secret", json.dumps(event))
        for changed in (dict(report, action="check"), dict(report, output="no summary"),
                        dict(report, output=report["output"]+"\n"+report["output"])):
            with self.assertRaises(evidence.EvidenceError):
                evidence.restic_event(changed)

    def test_cli_target_and_no_raw_report_on_failure(self):
        def fake(*args, **kwargs):
            return {"status": "ok", "exit_code": 0, "data": {"stdout": json.dumps(self.document), "rc": 0}}
        with patch.object(backupctl, "ansible_probe", side_effect=fake) as probe:
            for args in (["-i", str(self.path), "history", "lab01"],
                         ["history", "lab01", "-i", str(self.path)]):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    rc = backupctl.main([*args, "--job", "lab-system", "--format", "json"])
                self.assertEqual(rc, 0, out.getvalue())
                self.assertNotIn("stdout", json.loads(out.getvalue())["data"])
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(backupctl.main(["status", "off01", "-i", str(self.path)]), 3)
            self.assertEqual(probe.call_count, 2)
        with patch.object(backupctl, "ansible_probe", return_value={"status":"ok","exit_code":0,
                "data":{"stdout":'{"password":"DO_NOT_DISCLOSE"}',"rc":0}}):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                rc = backupctl.main(["status","lab01","-i",str(self.path),"--format","json"])
            self.assertEqual(rc, 7)
            self.assertNotIn("DO_NOT_DISCLOSE", out.getvalue())

    def test_fixed_reader_and_native_failure(self):
        module, spec = remote.operation_spec("backup.evidence")
        self.assertEqual(module, "ansible.builtin.command")
        self.assertEqual(spec["argv"][5:8], ["python3", "-I", "-c"])
        self.assertIn("/var/lib/sasd-backup-evidence/status.json", spec["argv"][8])
        with self.assertRaises(InventoryError):
            remote.operation_spec("backup.evidence", certificate_path="/etc/shadow")
        with patch.object(backupctl, "ansible_probe", return_value={
                "status":"failed","exit_code":7,"data":{"rc":124,"stdout":"private","stderr":"private"}}):
            result = backupctl.execute({}, "status", 30, None, None)
        self.assertEqual(result["exit_code"], 6)
        self.assertEqual(result["data"], {"rc":124})

    @unittest.skipUnless(shutil.which("ansible"), "Ansible unavailable")
    def test_native_callback_reader_missing_fixture(self):
        # Substitute only the test constant to exercise a guaranteed missing
        # file. The production registry never accepts a path argument.
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            inventory, env = remote.prepare_ansible(directory, remote.select_target(self.path, "lab01"))
            inventory.write_text(json.dumps({"all":{"hosts":{"sasd_target":{
                "ansible_connection":"local","ansible_python_interpreter":sys.executable}}}}))
            module, spec = remote.operation_spec("backup.evidence")
            spec = copy.deepcopy(spec)
            spec["argv"][-1] = spec["argv"][-1].replace(
                "/var/lib/sasd-backup-evidence/status.json", str(directory / "missing.json"))
            run = remote.run_process([shutil.which("ansible"), "sasd_target", "-i", str(inventory),
                "-c", "local", "-m", module, "-a", json.dumps(spec)], 30, cwd=directory, env=env)
            data = json.loads((directory / "result.json").read_text())
            self.assertNotEqual(run["rc"], 0)
            self.assertEqual(data["data"]["rc"], 1)
            self.assertEqual(data["data"]["stdout"], "")
            self.assertIn("evidence", data["data"]["stderr"])


if __name__ == "__main__":
    unittest.main()

