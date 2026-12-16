"""Phase C SSH incident contract; no real target contact."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sasd_admin import inventory, playbook_catalog, playbook_runner
from sasd_admin.playbook_review import TASKS
from sasd_admin.security_probes import ACCOUNT_PROBE, SSH_KEYS_PROBE, SSH_CONFIG_PROBE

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


if __name__ == "__main__":
    unittest.main()
