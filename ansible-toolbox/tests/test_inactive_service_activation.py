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
ID = "maintain/services/inactive-service-activation"
UNIT = "sasd-lab-recovery.service"


class InactiveServiceActivationTests(unittest.TestCase):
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
        for flag in ("sasd_allow_inactive_service_activation", "sasd_activation_unit",
                     "sasd_activation_no_admin_hold", "sasd_activation_quiescent"):
            self.assertTrue(any(flag in rule for rule in gate))
        self.assertTrue(any("sasd_activation_desired_state" in r for r in gate))
        state_gate = next(t for t in tasks if t["name"] ==
                          "Require reviewed loaded static fixture and supported state")
        self.assertIn("SubState=dead", state_gate["ansible.builtin.assert"]["that"][-1])
        self.assertIn("Result=success", state_gate["ansible.builtin.assert"]["that"][-1])
        self.assertNotIn("ActiveState=failed", state_gate["ansible.builtin.assert"]["that"][-1])
        mutations = [task for task in tasks if task.get("changed_when") is True]
        self.assertEqual(len(mutations), 1)
        action = mutations[0]
        self.assertEqual(action["ansible.builtin.command"]["argv"], ["/usr/bin/timeout","--kill-after=2s","30s","/usr/bin/systemctl","--job-mode=fail","start","--","sasd-lab-recovery.service"])
        self.assertIn("not ansible_check_mode", action["when"])
        self.assertIn("'ActiveState=inactive' in activation_before.stdout_lines", action["when"])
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
        self.assertTrue(any("activation_http.status" in r for r in rules))
        self.assertTrue(any("activation_http.content" in r for r in rules))
        self.assertTrue(any("InvocationID" in r for r in rules))

    @unittest.skipUnless(shutil.which("ansible-playbook"), "Ansible unavailable")
    def test_missing_approval_and_wrong_unit_reject_before_probes(self):
        with tempfile.TemporaryDirectory() as work:
            inv = Path(work) / "hosts.ini"
            inv.write_text("[sasd_targets]\nlab01 ansible_connection=local\n")
            wrong_unit = dict(sasd_allow_inactive_service_activation=True,
                sasd_activation_disposable_lab=True, sasd_activation_fixture_reviewed=True,
                sasd_activation_quiescent=True, sasd_activation_no_admin_hold=True,
                sasd_activation_desired_state="running",
                sasd_activation_lab_host="lab01", sasd_activation_unit="ssh.service")
            valid = dict(wrong_unit, sasd_activation_unit=UNIT)
            for values in ({}, wrong_unit,
                           dict(valid, sasd_activation_no_admin_hold=False),
                           dict(valid, sasd_activation_desired_state="stopped"),
                           dict(valid, sasd_activation_desired_state="running", sasd_activation_no_admin_hold="true")):
                for mode in ([], ["--check"]):
                    with self.subTest(values=values, mode=mode):
                        result = subprocess.run(
                            [shutil.which("ansible-playbook"), "-i", str(inv),
                             str(ROOT / "playbooks/maintain/services/inactive-service-activation.yml"),
                             "--limit", "lab01", "-e", json.dumps(values), *mode],
                            cwd=work, capture_output=True, text=True, timeout=30)
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn("Lab approval", result.stdout)
                        self.assertNotIn("TASK [Observe effective account]", result.stdout)
                        self.assertIn("changed=0", result.stdout)

    @unittest.skipUnless(shutil.which("ansible-playbook"), "Ansible unavailable")
    def test_native_state_gate_matrix(self):
        _, blobs = playbook_catalog.load(ROOT)
        tasks = inventory.load_yaml(blobs[ID])[0]["tasks"]
        gate = next(t for t in tasks if t["name"] ==
                    "Require reviewed loaded static fixture and supported state")
        baseline = ["Id=" + UNIT, "LoadState=loaded", "UnitFileState=static",
                    "FragmentPath=/etc/systemd/system/" + UNIT, "DropInPaths=",
                    "NeedDaemonReload=no", "Type=exec", "Restart=no",
                    "OnFailure=", "OnSuccess="]
        cases = [
            ("inactive", "dead", "success", 0, True),
            ("active", "running", "success", 123, True),
            ("inactive", "dead", "exit-code", 0, False),
            ("inactive", "dead", "success", 123, False),
            ("failed", "failed", "exit-code", 0, False),
            ("activating", "start", "success", 123, False),
            ("deactivating", "stop", "success", 123, False),
        ]
        with tempfile.TemporaryDirectory() as work:
            inv = Path(work) / "hosts.ini"
            inv.write_text("[sasd_targets]\nlab01 ansible_connection=local\n")
            play = Path(work) / "gate.json"
            play.write_text(json.dumps([{"hosts": "sasd_targets",
                                        "gather_facts": False, "tasks": [gate]}]))
            for active, sub, result, pid, allowed in cases:
                with self.subTest(active=active, sub=sub, result=result, pid=pid):
                    lines = baseline + ["ActiveState=" + active, "SubState=" + sub,
                                        "Result=" + result, "MainPID=" + str(pid)]
                    run = subprocess.run(
                        [shutil.which("ansible-playbook"), "-i", str(inv), str(play),
                         "-e", json.dumps({"activation_before": {"stdout_lines": lines}})],
                        cwd=work, capture_output=True, text=True, timeout=30)
                    self.assertEqual(run.returncode == 0, allowed, run.stdout)
                    self.assertIn("changed=0", run.stdout)

if __name__ == "__main__":
    unittest.main()
