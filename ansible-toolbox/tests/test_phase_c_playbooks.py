"""Phase C SSH incident contract; no real target contact."""
from pathlib import Path
import json
import subprocess
import tempfile
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sasd_admin import inventory, playbook_catalog, playbook_runner
from sasd_admin.playbook_review import TASKS
from sasd_admin.security_probes import ACCOUNT_PROBE, SSH_KEYS_PROBE, SSH_CONFIG_PROBE, PROCESS_EXE_PROBE

ROOT = Path(__file__).resolve().parents[1]


class PhaseCPlaybookTests(unittest.TestCase):
    def test_exact_ssh_authentication_probes(self):
        catalog, blobs = playbook_catalog.load(ROOT)
        identity = "diagnose/security/ssh-authentication"
        blob = blobs[identity]
        play = inventory.load_yaml(blob)[0]
        self.assertTrue(playbook_catalog.exact(catalog, identity)["execution_enabled"])
        self.assertEqual(set(play), {"name", "hosts", "gather_facts", "any_errors_fatal", "tasks"})
        self.assertEqual(play["hosts"], "sasd_targets")
        self.assertIs(play["gather_facts"], False)
        self.assertIs(play["any_errors_fatal"], True)
        tasks = play["tasks"]
        self.assertEqual(tuple(task["name"] for task in tasks), TASKS)
        self.assertEqual(tasks[0]["ansible.builtin.assert"]["that"],
                         ["ansible_play_hosts_all | length == 1"])
        journal = ["journalctl", "--boot=0", "--no-pager", "--lines=100",
                   "--output=short-iso", "--unit=ssh.service", "--unit=sshd.service",
                   "--unit=sasd-sshd.service", "--case-sensitive=yes"]
        specs = [
            ("Recent visible SSH authentication failures", journal + [
                "--grep=Failed (password|publickey|keyboard-interactive)|Invalid user|authentication failure|maximum authentication attempts exceeded"], False),
            ("Recent visible SSH accepted authentication", journal + [
                "--grep=Accepted (publickey|password|keyboard-interactive|hostbased|gssapi-with-mic)"], False),
            ("Loaded SSH service units", [
                "systemctl", "--no-pager", "--full", "--plain", "--no-legend",
                "list-units", "--all", "--type=service", "--",
                "ssh.service", "sshd.service", "sasd-sshd.service"], False),
            ("Listening TCP sockets", ["ss", "-H", "-lnt"], True),
        ]
        expected = [{"label": label, "required": required,
                     "argv": ["/usr/bin/timeout", "--kill-after=2s", "20s"] + argv}
                    for label, argv, required in specs]
        probe = tasks[1]
        self.assertEqual(probe["loop"], expected)
        self.assertEqual(probe["ansible.builtin.command"], {"argv": "{{ item.argv }}"})
        self.assertIs(probe["changed_when"], False)
        self.assertIs(probe["failed_when"], False)
        self.assertIs(probe["check_mode"], False)
        for task in tasks:
            self.assertNotIn("become", task)
            self.assertNotIn("ansible.builtin.shell", task)
        self.assertEqual(playbook_runner.approved(identity, blob),
                         [(row["label"], row["required"]) for row in expected])

    def test_exact_outgoing_connection_probes(self):
        catalog, blobs = playbook_catalog.load(ROOT)
        identity = "diagnose/security/outgoing-connections"
        blob = blobs[identity]
        play = inventory.load_yaml(blob)[0]
        self.assertTrue(playbook_catalog.exact(catalog, identity)["execution_enabled"])
        self.assertEqual(set(play), {"name", "hosts", "gather_facts", "any_errors_fatal", "tasks"})
        self.assertEqual(play["hosts"], "sasd_targets")
        self.assertIs(play["gather_facts"], False)
        self.assertIs(play["any_errors_fatal"], True)
        tasks = play["tasks"]
        self.assertEqual(tuple(task["name"] for task in tasks), TASKS)
        self.assertEqual(tasks[0]["ansible.builtin.assert"]["that"],
                         ["ansible_play_hosts_all | length == 1"])
        specs = [
            ("Visible non-listening TCP sockets", ["ss", "-H", "-ntp"]),
            ("Visible non-listening UDP sockets", ["ss", "-H", "-nup"]),
            ("Visible TCP listeners", ["ss", "-H", "-lntp"]),
            ("Local interface addresses", ["ip", "-brief", "address"]),
        ]
        expected = [{"label": label, "required": True,
                     "argv": ["/usr/bin/timeout", "--kill-after=2s", "20s"] + argv}
                    for label, argv in specs]
        probe = tasks[1]
        self.assertEqual(probe["loop"], expected)
        self.assertEqual(probe["ansible.builtin.command"], {"argv": "{{ item.argv }}"})
        self.assertIs(probe["changed_when"], False)
        self.assertIs(probe["failed_when"], False)
        self.assertIs(probe["check_mode"], False)
        for task in tasks:
            self.assertNotIn("become", task)
            self.assertNotIn("ansible.builtin.shell", task)
        self.assertEqual(playbook_runner.approved(identity, blob),
                         [(row["label"], True) for row in expected])

    def test_exact_privileged_account_probes(self):
        catalog, blobs = playbook_catalog.load(ROOT)
        identity = "diagnose/security/privileged-accounts"
        blob = blobs[identity]
        play = inventory.load_yaml(blob)[0]
        self.assertTrue(playbook_catalog.exact(catalog, identity)["execution_enabled"])
        self.assertEqual(set(play), {"name", "hosts", "gather_facts", "any_errors_fatal", "tasks"})
        self.assertEqual(play["hosts"], "sasd_targets")
        self.assertIs(play["gather_facts"], False)
        self.assertIs(play["any_errors_fatal"], True)
        tasks = play["tasks"]
        self.assertEqual(tuple(task["name"] for task in tasks), TASKS)
        self.assertEqual(tasks[0]["ansible.builtin.assert"]["that"],
                         ["ansible_play_hosts_all | length == 1"])
        fmt = "--format=%n|%F|%u|%g|%a|%s|%Y|%Z"
        specs = [
            ("Local account and administrative group metadata",
             ["python3", "-I", "-c", ACCOUNT_PROBE], True),
            ("Local account file metadata",
             ["stat", fmt, "--", "/etc/passwd", "/etc/group"], True),
            ("Sudo policy path metadata",
             ["stat", fmt, "--", "/etc/sudoers", "/etc/sudoers.d"], False),
        ]
        expected = [{"label": label, "required": required,
                     "argv": ["/usr/bin/timeout", "--kill-after=2s", "20s"] + argv}
                    for label, argv, required in specs]
        probe = tasks[1]
        # Pin the self-contained playbook to the existing ad-hoc collector.
        self.assertEqual(probe["loop"], expected)
        self.assertEqual(probe["ansible.builtin.command"], {"argv": "{{ item.argv }}"})
        self.assertIs(probe["changed_when"], False)
        self.assertIs(probe["failed_when"], False)
        self.assertIs(probe["check_mode"], False)
        for task in tasks:
            self.assertNotIn("become", task)
            self.assertNotIn("ansible.builtin.shell", task)
        self.assertEqual(playbook_runner.approved(identity, blob),
                         [(row["label"], row["required"]) for row in expected])

    def test_exact_authorized_keys_probes(self):
        catalog, blobs = playbook_catalog.load(ROOT)
        identity = "diagnose/security/authorized-keys"
        blob = blobs[identity]
        play = inventory.load_yaml(blob)[0]
        self.assertTrue(playbook_catalog.exact(catalog, identity)["execution_enabled"])
        self.assertEqual(set(play), {"name", "hosts", "gather_facts", "any_errors_fatal", "tasks"})
        self.assertEqual(play["hosts"], "sasd_targets")
        self.assertIs(play["gather_facts"], False)
        self.assertIs(play["any_errors_fatal"], True)
        tasks = play["tasks"]
        self.assertEqual(tuple(task["name"] for task in tasks), TASKS)
        self.assertEqual(tasks[0]["ansible.builtin.assert"]["that"],
                         ["ansible_play_hosts_all | length == 1"])
        specs = [
            ("Current account default authorized_keys fingerprints",
             ["python3", "-I", "-c", SSH_KEYS_PROBE], True),
            ("Selected default SSH daemon settings",
             ["python3", "-I", "-c", SSH_CONFIG_PROBE], False),
        ]
        expected = [{"label": label, "required": required,
                     "argv": ["/usr/bin/timeout", "--kill-after=2s", "20s"] + argv}
                    for label, argv, required in specs]
        probe = tasks[1]
        # Both self-contained probes must remain identical to secctl.
        self.assertEqual(probe["loop"], expected)
        self.assertEqual(probe["ansible.builtin.command"], {"argv": "{{ item.argv }}"})
        self.assertIs(probe["changed_when"], False)
        self.assertIs(probe["failed_when"], False)
        self.assertIs(probe["check_mode"], False)
        for task in tasks:
            self.assertNotIn("become", task)
            self.assertNotIn("ansible.builtin.shell", task)
        self.assertEqual(playbook_runner.approved(identity, blob),
                         [(row["label"], row["required"]) for row in expected])

    def test_exact_process_autostart_probes(self):
        catalog, blobs = playbook_catalog.load(ROOT)
        identity = "diagnose/security/process-autostart"
        blob = blobs[identity]
        play = inventory.load_yaml(blob)[0]
        self.assertTrue(playbook_catalog.exact(catalog, identity)["execution_enabled"])
        self.assertEqual(set(play), {"name", "hosts", "gather_facts", "any_errors_fatal", "tasks"})
        self.assertEqual(play["hosts"], "sasd_targets")
        self.assertIs(play["gather_facts"], False)
        self.assertIs(play["any_errors_fatal"], True)
        tasks = play["tasks"]
        self.assertEqual(tuple(task["name"] for task in tasks), TASKS)
        self.assertEqual(tasks[0]["ansible.builtin.assert"]["that"],
                         ["ansible_play_hosts_all | length == 1"])
        specs = [
            ("Visible process identity metadata",
             ["ps", "-eo", "pid,ppid,ruid,euid,stat,comm", "--sort=pid"], True),
            ("System service timer socket and path unit files",
             ["systemctl", "--no-pager", "--no-legend", "--full", "list-unit-files",
              "--type=service,timer,socket,path"], False),
            ("Visible system timers",
             ["systemctl", "--no-pager", "--no-legend", "--full", "list-timers", "--all"], False),
            ("Executable link suffix observations",
             ["python3", "-I", "-c", PROCESS_EXE_PROBE], True),
        ]
        expected = [{"label": label, "required": required,
                     "argv": ["/usr/bin/timeout", "--kill-after=2s", "20s"] + argv}
                    for label, argv, required in specs]
        probe = tasks[1]
        self.assertEqual(probe["loop"], expected)
        self.assertEqual(probe["ansible.builtin.command"], {"argv": "{{ item.argv }}"})
        self.assertIs(probe["changed_when"], False)
        self.assertIs(probe["failed_when"], False)
        self.assertIs(probe["check_mode"], False)
        for task in tasks:
            self.assertNotIn("become", task)
            self.assertNotIn("ansible.builtin.shell", task)
        self.assertEqual(playbook_runner.approved(identity, blob),
                         [(row["label"], row["required"]) for row in expected])

    def test_exe_link_projection_and_limits(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            for pid in ("123", "456", "789"):
                (root / pid).mkdir()
            (root / "123/exe").symlink_to("/synthetic/private-name (deleted)")
            (root / "456/exe").symlink_to("/synthetic/normal")
            script = PROCESS_EXE_PROBE.replace("os.scandir('/proc')",
                                               "os.scandir("+repr(work)+")")
            def run(source):
                return subprocess.run([sys.executable, "-I", "-c", source],
                                      capture_output=True, text=True, timeout=5)
            result = run(script)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(json.loads(result.stdout), {
                "visible_pid_entries": 3, "readable_exe_links": 2,
                "unavailable_exe_links": 1, "deleted_suffix_pids": [123]})
            self.assertNotIn("private-name", result.stdout)
            self.assertEqual(result.stderr, "")
            # Lower only the fixed limits in the synthetic test to avoid
            # creating thousands of filesystem entries.
            for limited in (script.replace("seen > 4096", "seen > 2"),
                            script.replace("len(deleted) > 512", "len(deleted) > 0")):
                result = run(limited)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")

    def test_exact_integrity_alert_probes(self):
        catalog, blobs = playbook_catalog.load(ROOT)
        identity = "diagnose/security/integrity-alert"
        blob = blobs[identity]
        play = inventory.load_yaml(blob)[0]
        self.assertTrue(playbook_catalog.exact(catalog, identity)["execution_enabled"])
        self.assertEqual(set(play), {"name", "hosts", "gather_facts", "any_errors_fatal", "tasks"})
        self.assertEqual(play["hosts"], "sasd_targets")
        self.assertIs(play["gather_facts"], False)
        self.assertIs(play["any_errors_fatal"], True)
        tasks = play["tasks"]
        self.assertEqual(tuple(task["name"] for task in tasks), TASKS)
        self.assertEqual(tasks[0]["ansible.builtin.assert"]["that"],
                         ["ansible_play_hosts_all | length == 1"])
        specs = [
            ("SASD integrity service state",
             ["systemctl", "--no-pager", "--all", "show",
              "--property=Id,LoadState,ActiveState,SubState,Result,ExecMainCode,ExecMainStatus",
              "--", "sasd-integrity.service"], False),
            ("Known integrity timers",
             ["systemctl", "--no-pager", "--full", "list-timers", "--all", "--",
              "sasd-integrity.timer", "aidecheck.timer", "aide.timer"], False),
            ("SASD integrity report metadata",
             ["stat", "--format=%n|%F|%u|%g|%a|%s|%Y|%Z", "--",
              "/var/lib/sasd-security/integrity.json"], True),
        ]
        expected = [{"label": label, "required": required,
                     "argv": ["/usr/bin/timeout", "--kill-after=2s", "20s"] + argv}
                    for label, argv, required in specs]
        probe = tasks[1]
        self.assertEqual(probe["loop"], expected)
        self.assertEqual(probe["ansible.builtin.command"], {"argv": "{{ item.argv }}"})
        self.assertIs(probe["changed_when"], False)
        self.assertIs(probe["failed_when"], False)
        self.assertIs(probe["check_mode"], False)
        for task in tasks:
            self.assertNotIn("become", task)
            self.assertNotIn("ansible.builtin.shell", task)
        self.assertEqual(playbook_runner.approved(identity, blob),
                         [(row["label"], row["required"]) for row in expected])


if __name__ == "__main__":
    unittest.main()
