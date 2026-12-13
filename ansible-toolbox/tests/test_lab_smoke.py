"""Local smoke harness regression tests; no real target is contacted."""
import contextlib
import copy
import importlib.util
import io
import json
from pathlib import Path
import stat
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sasd_admin import __version__

SPEC = importlib.util.spec_from_file_location("sasd_lab_smoke", ROOT / "tests/lab_smoke.py")
smoke = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(smoke)


class LabSmokeTests(unittest.TestCase):
    def setUp(self):
        self.rows, self.catalog_hash = smoke.prepare_playbooks(ROOT)
        self.row = self.rows[0]
        self.good = self.evidence(self.row)

    def evidence(self, row):
        return {
            "schema_version": 1, "toolbox_version": __version__,
            "tool_id": "playbook.run", "execution_mode": "diagnostic",
            "host": "lab01", "playbook_id": row["id"],
            "playbook_sha256": row["sha256"], "catalog_sha256": self.catalog_hash,
            "execution_enabled": True, "dispatch_attempted": True,
            "target_contacted": True, "changed": False, "status": "ok",
            "exit_code": 0, "data": {"diagnosis_complete": True,
                                    "verification_passed": None,
                                    "health_verified": False},
        }

    def test_exact_reviewed_read_only_scope(self):
        self.assertEqual([r["id"] for r in self.rows], [
            "diagnose/filesystem/disk-usage", "diagnose/system/process-limits"])
        self.assertTrue(all(r["execution_enabled"] is True for r in self.rows))
        with self.assertRaises(ValueError):
            smoke.prepare_playbooks(Path("."))
        with patch.object(smoke.playbook_catalog, "exact",
                          return_value=dict(self.row, kind="maintain")):
            with self.assertRaises(ValueError):
                smoke.prepare_playbooks(ROOT)

    def test_strict_envelope(self):
        valid = lambda data, rc=0: smoke.valid_playbook_result(
            data, rc, self.row, self.catalog_hash, "lab01")
        self.assertTrue(valid(self.good))
        self.assertFalse(valid(self.good, 7))
        for key, value in {
            "schema_version": True, "toolbox_version": "wrong", "host": "other",
            "tool_id": "host.ping", "execution_mode": "local-only",
            "playbook_id": self.rows[1]["id"], "playbook_sha256": "wrong",
            "catalog_sha256": "wrong", "execution_enabled": False,
            "dispatch_attempted": False, "target_contacted": None,
            "changed": None, "status": "partial", "exit_code": False,
        }.items():
            with self.subTest(key=key):
                self.assertFalse(valid(dict(self.good, **{key: value})))
        for key, value in {
            "diagnosis_complete": False, "verification_passed": True,
            "health_verified": True,
        }.items():
            modified = copy.deepcopy(self.good)
            modified["data"][key] = value
            self.assertFalse(valid(modified))
        modified = copy.deepcopy(self.good)
        del modified["data"]["verification_passed"]
        self.assertFalse(valid(modified))

    def test_two_fixed_calls_private_evidence_and_stop_on_partial(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            args = SimpleNamespace(host="lab01", inventory=folder / "inventory.yml",
                                   playbook_source_root=ROOT)
            def response(row, **changes):
                return {"rc": 0, "stdout": json.dumps(dict(self.evidence(row), **changes))}
            with patch.object(smoke.remote, "executable", return_value="/mock/playbookctl"), \
                 patch.object(smoke.remote, "run_process", side_effect=[
                     response(self.rows[0]), response(self.rows[1])]) as run, \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(smoke.run_playbooks(args, folder, self.rows,
                                                     self.catalog_hash), 0)
                self.assertEqual(run.call_count, 2)
                for call, row in zip(run.call_args_list, self.rows):
                    argv, timeout = call.args
                    self.assertEqual(argv, ["/mock/playbookctl", "run", row["id"],
                        "lab01", "-i", str(args.inventory), "--source-root", str(ROOT),
                        "--confirm-diagnostic", "--format", "json", "--timeout", "90"])
                    self.assertEqual(timeout, 105)
            files = list(folder.glob("live-playbook-*.json"))
            self.assertEqual(len(files), 2)
            for path in files:
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            # Use a fresh directory; never overwrite earlier evidence.
            other = folder / "partial"
            other.mkdir()
            with patch.object(smoke.remote, "executable", return_value="/mock/playbookctl"), \
                 patch.object(smoke.remote, "run_process", return_value=
                              response(self.rows[0], status="partial")) as run, \
                 contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(smoke.run_playbooks(args, other, self.rows,
                                                     self.catalog_hash), 7)
                self.assertEqual(run.call_count, 1)
                self.assertEqual(len(list(other.glob("*.json"))), 1)

    def test_invalid_source_stops_before_probes(self):
        with tempfile.TemporaryDirectory() as work:
            inv = Path(work) / "inventory.yml"
            inv.touch()
            with patch.object(smoke.remote, "select_target"), \
                 patch.object(smoke.remote, "run_process") as run, \
                 contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(smoke.main(["--inventory", str(inv), "--host", "lab01",
                    "--confirm-disposable-lab", "--playbook-source-root", "relative"]), 3)
                run.assert_not_called()

    def test_local_version_preflight(self):
        for include in (False, True):
            with self.subTest(include=include), \
                 patch.object(smoke.remote, "executable", side_effect=lambda tool: "/mock/" + tool), \
                 patch.object(smoke.remote, "run_process", return_value={
                     "rc": 0, "stdout": __version__ + "\n"}) as run:
                smoke.check_tool_versions(include)
                expected = ["hostctl", "diskctl", "cpuctl", "memctl", "svcctl"]
                if include:
                    expected.append("playbookctl")
                self.assertEqual([call.args for call in run.call_args_list],
                                 [(["/mock/" + tool, "--version"], 10) for tool in expected])

    def test_version_mismatch_stops_before_preview_or_live(self):
        with tempfile.TemporaryDirectory() as work:
            inv = Path(work) / "inventory.yml"
            inv.touch()
            with patch.object(smoke.remote, "select_target"), \
                 patch.object(smoke.remote, "executable", return_value="/mock/hostctl"), \
                 patch.object(smoke.remote, "run_process", return_value={
                     "rc": 0, "stdout": "0.29.0\n"}) as run, \
                 contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(smoke.main(["--inventory", str(inv), "--host", "lab01",
                    "--confirm-disposable-lab"]), 3)
                run.assert_called_once_with(["/mock/hostctl", "--version"], 10)

    def test_ad_hoc_numeric_envelope_is_not_boolean(self):
        data = {"schema_version": 1, "exit_code": 0, "tool_id": "host.ping",
                "host": "lab01", "changed": False, "execution_mode": "preview",
                "probe_invoked": False, "status": "planned",
                "data": {"local_validation_passed": True, "verification_passed": None}}
        valid = lambda d, rc=0: smoke.valid_result(d, rc, "host.ping", "lab01", True)
        self.assertTrue(valid(data))
        self.assertFalse(valid(dict(data, schema_version=True)))
        self.assertFalse(valid(dict(data, exit_code=False)))
        self.assertFalse(valid(data, False))


if __name__ == "__main__":
    unittest.main()
