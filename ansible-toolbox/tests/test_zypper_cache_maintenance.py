"""Zypper candidate contract and native approval denial; never clean CI."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sasd_admin import inventory, playbook_catalog

ROOT = Path(__file__).resolve().parents[1]
ID = "maintain/filesystem/zypper-cache-cleanup"

class ZypperMaintenanceTests(unittest.TestCase):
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
        for flag in ("sasd_allow_zypper_cache_cleanup", "sasd_zypper_disposable_lab",
                     "sasd_zypper_cache_disposable", "sasd_zypper_lab_host",
                     "sasd_zypper_expected_mount", "sasd_zypper_min_available_bytes"):
            self.assertTrue(any(flag in rule for rule in gate))
        mutations = [task for task in tasks if task.get("changed_when") is True]
        self.assertEqual(len(mutations), 1)
        action = mutations[0]
        self.assertEqual(action["ansible.builtin.command"]["argv"], ["/usr/bin/timeout","--kill-after=2s","60s","/usr/bin/zypper","--non-interactive","--no-refresh","--no-cd","--pkg-cache-dir","/var/cache/zypp/packages","clean"])
        self.assertIn("not ansible_check_mode", action["when"])
        self.assertNotIn("check_mode", action)
        self.assertIs(action["failed_when"], False)
        for task in tasks:
            self.assertNotIn("become", task)
            self.assertNotIn("ansible.builtin.shell", task)
            if task.get("check_mode") is False:
                self.assertIs(task["changed_when"], False)
                self.assertNotIn("/usr/bin/zypper", task.get("ansible.builtin.command", {}).get("argv", []))
        self.assertTrue(any(t.get("register") == "zypper_df_after" for t in tasks))
        self.assertTrue(any(t.get("register") == "zypper_extra_entries" for t in tasks))
        self.assertTrue(any(t["name"] == "Refuse to clean separate downloaded RPMs" for t in tasks))
        self.assertTrue(any("*.rpm" in t.get("ansible.builtin.command", {}).get("argv", [])
                            for t in tasks))
        self.assertTrue(any("zypper_cleanup.rc" in r for r in tasks[-1]["ansible.builtin.assert"]["that"]))

    @unittest.skipUnless(shutil.which("ansible-playbook"), "Ansible unavailable")
    def test_missing_approval_denied(self):
        with tempfile.TemporaryDirectory() as work:
            inv = Path(work) / "hosts.ini"
            inv.write_text("[sasd_targets]\nlab01 ansible_connection=local\n")
            for mode in ([], ["--check"]):
                with self.subTest(mode=mode):
                    result = subprocess.run(
                        [shutil.which("ansible-playbook"), "-i", str(inv),
                         str(ROOT / "playbooks/maintain/filesystem/zypper-cache-cleanup.yml"),
                         "--limit", "lab01", *mode],
                        cwd=work, capture_output=True, text=True, timeout=30)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("Lab approval", result.stdout)
                    self.assertNotIn("TASK [Observe effective account]", result.stdout)
                    self.assertIn("changed=0", result.stdout)

if __name__ == "__main__":
    unittest.main()
