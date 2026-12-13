"""Fixed service candidate contract; CI never starts a real unit."""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sasd_admin import inventory, playbook_catalog

ROOT = Path(__file__).resolve().parents[1]
ID = "maintain/services/failed-service-recovery"
UNIT = "sasd-lab-recovery.service"


class FailedServiceRecoveryTests(unittest.TestCase):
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
        self.assertIn("ansible_play_hosts_all | length == 1", gate)
        for flag in ("sasd_allow_failed_service_recovery", "sasd_recovery_unit",
                     "sasd_recovery_evidence_preserved", "sasd_recovery_quiescent"):
            self.assertTrue(any(flag in rule for rule in gate))
        mutations = [task for task in tasks if task.get("changed_when") is True]
        self.assertEqual(len(mutations), 1)
        action = mutations[0]
        self.assertEqual(action["ansible.builtin.command"]["argv"], ["/usr/bin/timeout","--kill-after=2s","30s","/usr/bin/systemctl","--job-mode=fail","start","--","sasd-lab-recovery.service"])
        self.assertIn("not ansible_check_mode", action["when"])
        self.assertIn("'ActiveState=failed' in recovery_before.stdout_lines", action["when"])
        self.assertNotIn("check_mode", action)
        self.assertIs(action["failed_when"], False)
        for task in tasks:
            self.assertNotIn("become", task)
            self.assertNotIn("ansible.builtin.shell", task)
        for name in (UNIT, "health.txt"):
            digest = hashlib.sha256((ROOT / "examples/service-recovery" / name).read_bytes()).hexdigest()
            self.assertIn(digest.encode(), blobs[ID])
        probe = next(t for t in tasks if "ansible.builtin.uri" in t)
        self.assertEqual(probe["ansible.builtin.uri"]["url"], "http://127.0.0.1:18765/health.txt")
        self.assertEqual(probe["ansible.builtin.uri"]["follow_redirects"], "none")
        self.assertFalse(probe["ansible.builtin.uri"]["use_proxy"])
        self.assertIs(probe["no_log"], True)
        self.assertEqual(probe["when"], "not ansible_check_mode")
        rules = tasks[-1]["ansible.builtin.assert"]["that"]
        self.assertTrue(any("recovery_http.status" in r for r in rules))
        self.assertTrue(any("recovery_http.content" in r for r in rules))
        self.assertTrue(any("InvocationID" in r for r in rules))

    @unittest.skipUnless(shutil.which("ansible-playbook"), "Ansible unavailable")
    def test_missing_approval_and_wrong_unit_reject_before_probes(self):
        with tempfile.TemporaryDirectory() as work:
            inv = Path(work) / "hosts.ini"
            inv.write_text("[sasd_targets]\nlab01 ansible_connection=local\n")
            wrong_unit = dict(sasd_allow_failed_service_recovery=True,
                sasd_recovery_disposable_lab=True, sasd_recovery_fixture_reviewed=True,
                sasd_recovery_quiescent=True, sasd_recovery_evidence_preserved=True,
                sasd_recovery_lab_host="lab01", sasd_recovery_unit="ssh.service")
            for values in ({}, wrong_unit):
                for mode in ([], ["--check"]):
                    with self.subTest(values=values, mode=mode):
                        result = subprocess.run(
                            [shutil.which("ansible-playbook"), "-i", str(inv),
                             str(ROOT / "playbooks/maintain/services/failed-service-recovery.yml"),
                             "--limit", "lab01", "-e", json.dumps(values), *mode],
                            cwd=work, capture_output=True, text=True, timeout=30)
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn("Lab approval", result.stdout)
                        self.assertNotIn("TASK [Observe effective account]", result.stdout)
                        self.assertIn("changed=0", result.stdout)

if __name__ == "__main__":
    unittest.main()
