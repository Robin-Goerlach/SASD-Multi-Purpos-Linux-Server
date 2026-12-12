"""H15 fixture contract and actual local synthetic process; no systemd mutation."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sasd_admin import inventory, playbook_catalog

ROOT = Path(__file__).resolve().parents[1]
ID = "maintain/logging/deleted-open-log"
EXAMPLES = ROOT / "examples/log-reopen"
UNIT = "sasd-lab-reopen.service"
SCRIPT = EXAMPLES / "reopen_fixture.py"


class DeletedOpenLogTests(unittest.TestCase):
    def test_contract(self):
        catalog, blobs = playbook_catalog.load(ROOT)
        record = playbook_catalog.exact(catalog, ID)
        self.assertEqual(record["status"], "implemented-unverified")
        self.assertFalse(record["execution_enabled"])
        play = inventory.load_yaml(blobs[ID])[0]
        self.assertNotIn("become", play)
        tasks = play["tasks"]
        gate = tasks[0]["ansible.builtin.assert"]["that"]
        for flag in ("sasd_allow_deleted_open_log", "sasd_reopen_synthetic_only",
                     "sasd_reopen_evidence_preserved", "sasd_reopen_unit"):
            self.assertTrue(any(flag in rule for rule in gate))
        mutations = [t for t in tasks if t.get("changed_when") is True]
        self.assertEqual(len(mutations), 1)
        self.assertEqual(mutations[0]["ansible.builtin.command"]["argv"], ["/usr/bin/timeout","--kill-after=2s","30s","/usr/bin/systemctl","--job-mode=fail","reload","--","sasd-lab-reopen.service"])
        self.assertEqual(mutations[0]["when"], "not ansible_check_mode")
        for t in tasks:
            self.assertNotIn("become", t)
            self.assertNotIn("ansible.builtin.shell", t)
            self.assertNotIn("ansible.builtin.file", t)
        for file in (SCRIPT, EXAMPLES / UNIT):
            self.assertIn(hashlib.sha256(file.read_bytes()).hexdigest().encode(), blobs[ID])
        self.assertTrue(any("reopen_final_file.stat.size > reopen_after_file.stat.size" in r
                            for r in tasks[-1]["ansible.builtin.assert"]["that"]))

    @unittest.skipUnless(sys.platform == "linux", "Linux procfs required")
    def test_actual_synthetic_writer_reopens_without_restart(self):
        with tempfile.TemporaryDirectory() as work:
            log = Path(work) / "fixture.log"
            log.touch(mode=0o600)
            child = subprocess.Popen([sys.executable, "-c",
                'import runpy,sys; runpy.run_path(sys.argv[1])["run"](sys.argv[2])',
                str(SCRIPT), str(log)], stderr=subprocess.DEVNULL)
            try:
                def wait_for(predicate):
                    deadline = time.monotonic() + 5
                    while time.monotonic() < deadline:
                        if predicate():
                            return
                        time.sleep(0.05)
                    self.fail("fixture observation timeout")
                wait_for(lambda: log.stat().st_size > 0)
                fd = Path("/proc") / str(child.pid) / "fd/3"
                old = fd.stat().st_ino
                # A linked log must not be reopened, even on signal.
                child.send_signal(signal.SIGHUP)
                time.sleep(0.5)
                self.assertEqual(fd.stat().st_ino, old)
                # Only this disposable synthetic fixture is unlinked.
                log.unlink()
                log.touch(mode=0o600)
                self.assertEqual(fd.stat().st_nlink, 0)
                child.send_signal(signal.SIGHUP)
                wait_for(lambda: fd.stat().st_ino == log.stat().st_ino and log.stat().st_size > 0)
                self.assertNotEqual(fd.stat().st_ino, old)
                initial = log.stat().st_size
                wait_for(lambda: log.stat().st_size > initial)
                self.assertIsNone(child.poll())
                self.assertIn(b"SASD synthetic fixture", log.read_bytes())
            finally:
                child.terminate()
                child.wait(timeout=5)

    @unittest.skipUnless(shutil.which("ansible-playbook"), "Ansible unavailable")
    def test_missing_approval_stops_before_probes(self):
        with tempfile.TemporaryDirectory() as work:
            inv = Path(work) / "hosts.ini"
            inv.write_text("[sasd_targets]\nlab01 ansible_connection=local\n")
            for mode in ([], ["--check"]):
                result = subprocess.run(
                    [shutil.which("ansible-playbook"), "-i", str(inv),
                     str(ROOT / "playbooks/maintain/logging/deleted-open-log.yml"),
                     "--limit", "lab01", *mode],
                    cwd=work, capture_output=True, text=True, timeout=30)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Lab approval", result.stdout)
                self.assertNotIn("TASK [Observe effective account]", result.stdout)
                self.assertIn("changed=0", result.stdout)

if __name__ == "__main__":
    unittest.main()
