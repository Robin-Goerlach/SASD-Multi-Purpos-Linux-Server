"""H05 candidate contract and native approval-denial test; never clean CI."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sasd_admin import inventory, playbook_catalog

ROOT = Path(__file__).resolve().parents[1]
ID = "maintain/filesystem/apt-cache-cleanup"


class AptMaintenanceTests(unittest.TestCase):
    def test_native_candidate_is_not_runner_enabled(self):
        catalog, blobs = playbook_catalog.load(ROOT)
        record = playbook_catalog.exact(catalog, ID)
        self.assertEqual(record["status"], "implemented-unverified")
        self.assertFalse(record["execution_enabled"])
        play = inventory.load_yaml(blobs[ID])[0]
        self.assertEqual(play["hosts"], "sasd_targets")
        self.assertIs(play["gather_facts"], False)
        self.assertNotIn("become", play)
        tasks = play["tasks"]
        gate = tasks[0]["ansible.builtin.assert"]["that"]
        self.assertIn("ansible_play_hosts_all | length == 1", gate)
        for flag in ("sasd_allow_apt_cache_cleanup", "sasd_apt_disposable_lab",
                     "sasd_apt_cache_disposable", "sasd_apt_lab_host",
                     "sasd_apt_expected_mount", "sasd_apt_min_available_bytes"):
            self.assertTrue(any(flag in rule for rule in gate))
        mutation = [task for task in tasks if task.get("changed_when") is True]
        self.assertEqual(len(mutation), 1)
        action = mutation[0]
        self.assertIn("not ansible_check_mode", action["when"])
        self.assertNotIn("check_mode", action)
        self.assertIs(action["failed_when"], False)
        self.assertIs(action["no_log"], True)
        self.assertEqual(action["ansible.builtin.command"]["argv"], [
            "/usr/bin/timeout", "--kill-after=2s", "60s", "/usr/bin/apt-get",
            "-o", "Dir::Cache::archives=/var/cache/apt/archives/",
            "-o", "Dir::Cache::pkgcache=", "-o", "Dir::Cache::srcpkgcache=",
            "-o", "Debug::NoLocking=false", "-o", "APT::Get::Simulate=false",
            "-o", "APT::Clean-Installed=false", "autoclean"])
        for task in tasks:
            self.assertNotIn("become", task)
            self.assertNotIn("ansible.builtin.shell", task)
            if task.get("check_mode") is False:
                self.assertIs(task["changed_when"], False)
        self.assertTrue(any("apt_df_after" == task.get("register") for task in tasks))
        self.assertTrue(any("apt_cleanup.rc" in rule
                            for rule in tasks[-1]["ansible.builtin.assert"]["that"]))
        self.assertTrue(any("apt_df_after" in rule and "sasd_apt_min_available_bytes" in rule
                            for rule in tasks[-1]["ansible.builtin.assert"]["that"]))

    @unittest.skipUnless(shutil.which("ansible-playbook"), "Ansible unavailable")
    def test_native_missing_approval_denied_before_target_probes(self):
        # Local disposable CI inventory, no become, no approval vars.
        # Both invocations must stop at the controller-side assert.
        with tempfile.TemporaryDirectory() as work:
            inv = Path(work) / "hosts.ini"
            inv.write_text("[sasd_targets]\nlab01 ansible_connection=local\n")
            for mode in ([], ["--check"]):
                with self.subTest(mode=mode):
                    result = subprocess.run(
                        [shutil.which("ansible-playbook"), "-i", str(inv),
                         str(ROOT / "playbooks/maintain/filesystem/apt-cache-cleanup.yml"),
                         "--limit", "lab01", *mode],
                        cwd=work, capture_output=True, text=True, timeout=30)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("Lab approval", result.stdout)
                    self.assertNotIn("TASK [Observe effective account]", result.stdout)
                    self.assertIn("changed=0", result.stdout)


if __name__ == "__main__":
    unittest.main()
