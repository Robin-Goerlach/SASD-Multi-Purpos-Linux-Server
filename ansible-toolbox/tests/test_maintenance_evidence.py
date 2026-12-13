"""Exercise native assertion gates only; never execute maintenance commands."""
import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sasd_admin import inventory, playbook_catalog

ROOT = Path(__file__).resolve().parents[1]


class MaintenanceEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.blobs = playbook_catalog.load(ROOT)

    def tasks(self, identity):
        return inventory.load_yaml(self.blobs[identity])[0]["tasks"]

    def gate(self, identity, name):
        return next(t for t in self.tasks(identity) if t["name"] == name)

    def run_matrix(self, cases):
        # Isolate each actual assertion with synthetic vars. The following
        # assertion checks its result. No target probes or mutation tasks.
        tasks = []
        for label, gate, evidence, allowed in cases:
            gate = copy.deepcopy(gate)
            self.assertIn("ansible.builtin.assert", gate)
            gate.update(name=label, vars=evidence, register="observed_gate",
                        ignore_errors=True)
            tasks += [gate, {"name": "Check expected result: " + label,
                             "ansible.builtin.assert": {"that": [
                                 "not (observed_gate.skipped | default(false))",
                                 "not observed_gate.failed" if allowed else
                                 "observed_gate.failed"]}}]
        with tempfile.TemporaryDirectory() as work:
            inv = Path(work) / "hosts.ini"
            inv.write_text("[sasd_targets]\nlab01 ansible_connection=local\n")
            play = Path(work) / "matrix.json"
            play.write_text(json.dumps([{"hosts": "sasd_targets",
                                        "gather_facts": False, "tasks": tasks}]))
            result = subprocess.run([shutil.which("ansible-playbook"),
                                     "-i", str(inv), str(play)],
                                    cwd=work, capture_output=True, text=True,
                                    timeout=120)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("changed=0", result.stdout)

    @unittest.skipUnless(shutil.which("ansible-playbook"), "Ansible unavailable")
    def test_capacity_action_skip_matrix(self):
        cases = []
        for p, identity, action in (
                ("apt", "maintain/filesystem/apt-cache-cleanup", "apt_cleanup"),
                ("dnf", "maintain/filesystem/dnf-cache-cleanup", "dnf_cleanup"),
                ("zypper", "maintain/filesystem/zypper-cache-cleanup", "zypper_cleanup"),
                ("scratch", "maintain/filesystem/tmp-scratch-cleanup", "scratch_unlink")):
            final = self.tasks(identity)[-1]
            for label, before, after, native, exists, allowed in (
                    ("sufficient skip", 100, 100, {"skipped": True}, True, True),
                    ("needed success", 20, 100, {"rc": 0}, False, True),
                    ("unexpected skip", 20, 100, {"skipped": True}, False, False),
                    ("unexpected action", 100, 100, {"rc": 0}, False, False),
                    ("native failure", 20, 100, {"rc": 1}, False, False),
                    ("missing native rc", 20, 100, {}, False, False),
                    ("insufficient after", 20, 90, {"rc": 0}, False, False)):
                values = {
                    "sasd_" + p + "_min_available_bytes": 100,
                    p + "_df_before": {"stdout_lines": ["Avail Mounted on", f"{before} /"]},
                    p + "_df_after": {"stdout_lines": ["Avail Mounted on", f"{after} /"]},
                    action: native,
                    "scratch_after_file": {"stat": {"exists": exists}},
                }
                cases.append((p + " " + label, final, values, allowed))
            if p == "scratch":
                cases.append(("scratch still present", final, {
                    "sasd_scratch_min_available_bytes": 100,
                    "scratch_df_before": {"stdout_lines": ["Avail Mounted on", "20 /"]},
                    "scratch_df_after": {"stdout_lines": ["Avail Mounted on", "100 /"]},
                    "scratch_unlink": {"rc": 0},
                    "scratch_after_file": {"stat": {"exists": True}},
                }, False))
        self.run_matrix(cases)

    @unittest.skipUnless(shutil.which("ansible-playbook"), "Ansible unavailable")
    def test_cache_mount_identity_matrix(self):
        cases = []
        for p in ("apt", "dnf", "zypper"):
            identity = "maintain/filesystem/" + p + "-cache-cleanup"
            before = self.gate(identity, "Require exact approved mount")
            approval = self.gate(identity, "Require reviewed mount identity before apply")
            recheck = self.gate(identity, "Require unchanged mount before cleanup")
            mount = {"stdout": "41 8:1 /", "stdout_lines": ["41 8:1 /"]}
            values = {p + "_mount_before": mount,
                      "sasd_" + p + "_expected_mount": "/",
                      "sasd_" + p + "_expected_mount_identity": mount["stdout"],
                      p + "_mount_recheck": {"stdout": mount["stdout"]}}
            for name, gate, data, ok in (
                    ("valid mount", before, values, True),
                    ("bad device", before, dict(values, **{
                        p + "_mount_before": {"stdout": "41 bad /",
                                               "stdout_lines": ["41 bad /"]}}), False),
                    ("reviewed", approval, values, True),
                    ("unreviewed", approval, {k: v for k, v in values.items()
                                             if k != "sasd_" + p + "_expected_mount_identity"}, False),
                    ("same identity", recheck, values, True),
                    ("same name changed ID", recheck, dict(values, **{
                        p + "_mount_recheck": {"stdout": "42 8:1 /"}}), False),
                    ("same name changed device", recheck, dict(values, **{
                        p + "_mount_recheck": {"stdout": "41 8:2 /"}}), False)):
                cases.append((p + " " + name, gate, data, ok))
        self.run_matrix(cases)

    @unittest.skipUnless(shutil.which("ansible-playbook"), "Ansible unavailable")
    def test_service_action_and_function_matrix(self):
        cases = []
        for p, identity, initial in (
                ("recovery", "maintain/services/failed-service-recovery", "failed"),
                ("activation", "maintain/services/inactive-service-activation", "inactive")):
            final = self.tasks(identity)[-1]
            common = ["Id=sasd-lab-recovery.service", "LoadState=loaded",
                      "UnitFileState=static", "FragmentPath=/etc/systemd/system/sasd-lab-recovery.service",
                      "DropInPaths=", "NeedDaemonReload=no", "Type=exec", "Restart=no",
                      "OnFailure=", "OnSuccess=", "ActiveState=active", "SubState=running",
                      "Result=success", "MainPID=123", "InvocationID=" + "a" * 32]
            for label, active_before, native, http, changed, ok in (
                    ("start success", False, {"rc": 0}, 200, False, True),
                    ("already active", True, {"skipped": True}, 200, False, True),
                    ("unexpected skip", False, {"skipped": True}, 200, False, False),
                    ("unexpected action", True, {"rc": 0}, 200, False, False),
                    ("failed start", False, {"rc": 1}, 200, False, False),
                    ("HTTP mismatch", False, {"rc": 0}, 500, False, False),
                    ("changed invocation during skip", True, {"skipped": True}, 200, True, False)):
                before = list(common) if active_before else ["ActiveState=" + initial]
                if changed:
                    before[-1] = "InvocationID=" + "b" * 32
                evidence = {p + "_before": {"stdout_lines": before},
                            p + "_after": {"stdout_lines": common},
                            p + "_final": {"stdout_lines": common},
                            p + "_start": native,
                            p + "_http": {"status": http, "content": "SASD recovery fixture\n"}}
                cases.append((p + " " + label, final, evidence, ok))
        self.run_matrix(cases)

    @unittest.skipUnless(shutil.which("ansible-playbook"), "Ansible unavailable")
    def test_log_descriptor_matrix(self):
        identity = "maintain/logging/deleted-open-log"
        final = self.tasks(identity)[-1]
        lines = ["Id=sasd-lab-reopen.service", "LoadState=loaded",
                 "ActiveState=active", "SubState=running", "UnitFileState=static",
                 "FragmentPath=/etc/systemd/system/sasd-lab-reopen.service",
                 "DropInPaths=", "NeedDaemonReload=no", "Type=exec", "Restart=no",
                 "Result=success", "CanReload=yes", "OnFailure=", "OnSuccess=",
                 "MainPID=123", "InvocationID=" + "a" * 32]
        state = {"stdout": "\n".join(lines), "stdout_lines": lines}
        stat = {"exists": True, "isreg": True, "islnk": False,
                "uid": 65534, "gid": 65534, "mode": "0600", "nlink": 1,
                "dev": 8, "inode": 10, "size": 20}
        good = {"reopen_action": {"rc": 0}, "reopen_before": state,
                "reopen_final": state, "reopen_new": {"stat": stat},
                "reopen_after_fd": {"stat": stat}, "reopen_after_file": {"stat": stat},
                "reopen_final_fd": {"stat": stat},
                "reopen_final_file": {"stat": dict(stat, size=40)}}
        self.run_matrix([
            ("reopen success", final, good, True),
            ("no growth", final, dict(good, reopen_final_file={"stat": stat}), False),
            ("old descriptor", final, dict(good, reopen_after_fd={
                "stat": dict(stat, inode=9)}), False),
            ("native timeout", final, dict(good, reopen_action={"rc": 124}), False),
            ("changed service", final, dict(good, reopen_final={
                "stdout": "different", "stdout_lines": lines}), False),
        ])

if __name__ == "__main__":
    unittest.main()
