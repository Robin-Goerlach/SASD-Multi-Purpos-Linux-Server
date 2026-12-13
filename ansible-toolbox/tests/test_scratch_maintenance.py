"""Single-file candidate contract; CI does not unlink actual scratch data."""
from pathlib import Path
import json
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sasd_admin import inventory, playbook_catalog

ROOT = Path(__file__).resolve().parents[1]
ID = "maintain/filesystem/tmp-scratch-cleanup"

class ScratchMaintenanceTests(unittest.TestCase):
    def test_candidate_contract(self):
        catalog, blobs = playbook_catalog.load(ROOT)
        record = playbook_catalog.exact(catalog, ID)
        self.assertEqual(record["status"], "implemented-unverified")
        self.assertFalse(record["execution_enabled"])
        play = inventory.load_yaml(blobs[ID])[0]
        self.assertEqual(play["hosts"], "sasd_targets")
        self.assertNotIn("become", play)
        tasks = play["tasks"]
        gate = tasks[0]["ansible.builtin.assert"]["that"]
        for flag in ("sasd_allow_scratch_cleanup", "sasd_scratch_disposable_lab",
                     "sasd_scratch_producer_quiescent", "sasd_scratch_file_released",
                     "sasd_scratch_name", "sasd_scratch_lab_host"):
            self.assertTrue(any(flag in rule for rule in gate))
        mutations = [task for task in tasks if task.get("changed_when") is True]
        self.assertEqual(len(mutations), 1)
        action = mutations[0]
        self.assertEqual(action["ansible.builtin.command"]["argv"], ["/usr/bin/timeout","--kill-after=2s","20s","/usr/bin/unlink","--","/tmp/sasd-remediation/{{ sasd_scratch_name }}"])
        self.assertIn("not ansible_check_mode", action["when"])
        self.assertNotIn("check_mode", action)
        self.assertIs(action["failed_when"], False)
        for task in tasks:
            self.assertNotIn("become", task)
            self.assertNotIn("ansible.builtin.shell", task)
            self.assertNotIn("ansible.builtin.file", task)
        probe = next(t for t in tasks if t.get("register") == "scratch_open")
        self.assertEqual(probe["ansible.builtin.command"]["argv"], [
            "/usr/bin/timeout", "--kill-after=2s", "20s", "/usr/bin/lsof",
            "-nP", "+w", "-F", "p", "--", "/tmp/sasd-remediation/{{ sasd_scratch_name }}"])
        self.assertIs(probe["no_log"], True)
        self.assertTrue(any(t.get("register") == "scratch_recheck" for t in tasks))
        self.assertTrue(any("sasd_scratch_expected_identity" in r
                            for t in tasks for r in t.get("ansible.builtin.assert", {}).get("that", [])))
        self.assertEqual((ROOT / "examples/sasd-remediation.tmpfiles.conf").read_text(),
                         "d /tmp/sasd-remediation 0700 root root -\n")

    @unittest.skipUnless(shutil.which("ansible-playbook"), "Ansible unavailable")
    def test_missing_approval_and_invalid_name_denied_before_probes(self):
        with tempfile.TemporaryDirectory() as work:
            inv = Path(work) / "hosts.ini"
            inv.write_text("[sasd_targets]\nlab01 ansible_connection=local\n")
            approval = {
                "sasd_allow_scratch_cleanup": True,
                "sasd_scratch_disposable_lab": True,
                "sasd_scratch_producer_quiescent": True,
                "sasd_scratch_file_released": True,
                "sasd_scratch_lab_host": "lab01",
                "sasd_scratch_expected_mount": "/",
                "sasd_scratch_min_available_bytes": 1,
            }
            cases = [{}, *[dict(approval, sasd_scratch_name=name)
                          for name in ("../released-x.scratch", "released-*.scratch",
                                       "released-x.scratch\n", "released-x.log")]]
            for values in cases:
                for mode in ([], ["--check"]):
                    with self.subTest(values=values, mode=mode):
                        result = subprocess.run(
                            [shutil.which("ansible-playbook"), "-i", str(inv),
                             str(ROOT / "playbooks/maintain/filesystem/tmp-scratch-cleanup.yml"),
                             "--limit", "lab01", "-e", json.dumps(values), *mode],
                            cwd=work, capture_output=True, text=True, timeout=30)
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn("Lab approval", result.stdout)
                        self.assertNotIn("TASK [Observe effective account]", result.stdout)
                        self.assertIn("changed=0", result.stdout)

if __name__ == "__main__":
    unittest.main()
