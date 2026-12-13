"""Phase B network diagnostic contracts; no real target contact."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sasd_admin import inventory, playbook_catalog, playbook_runner
from sasd_admin.playbook_review import TASKS

ROOT = Path(__file__).resolve().parents[1]
ID = "diagnose/network/routes"


class PhaseBPlaybookTests(unittest.TestCase):
    def test_exact_route_and_policy_probes(self):
        catalog, blobs = playbook_catalog.load(ROOT)
        blob = blobs[ID]
        play = inventory.load_yaml(blob)[0]
        self.assertTrue(playbook_catalog.exact(catalog, ID)["execution_enabled"])
        self.assertEqual(set(play), {"name", "hosts", "gather_facts", "any_errors_fatal", "tasks"})
        self.assertEqual(play["hosts"], "sasd_targets")
        self.assertIs(play["gather_facts"], False)
        tasks = play["tasks"]
        self.assertEqual(tuple(task["name"] for task in tasks), TASKS)
        self.assertEqual(tasks[0]["ansible.builtin.assert"]["that"],
                         ["ansible_play_hosts_all | length == 1"])
        commands = [
            ["ip", "-4", "route", "show", "table", "all"],
            ["ip", "-6", "route", "show", "table", "all"],
            ["ip", "-4", "rule", "show"],
            ["ip", "-6", "rule", "show"],
        ]
        expected = [{"label": " ".join(argv), "required": True,
                     "argv": ["/usr/bin/timeout", "--kill-after=2s", "20s"] + argv}
                    for argv in commands]
        probe = tasks[1]
        self.assertEqual(probe["loop"], expected)
        self.assertEqual(probe["ansible.builtin.command"], {"argv": "{{ item.argv }}"})
        self.assertIs(probe["changed_when"], False)
        self.assertIs(probe["failed_when"], False)
        self.assertIs(probe["check_mode"], False)
        self.assertNotIn("become", probe)
        self.assertEqual(playbook_runner.approved(ID, blob),
                         [(row["label"], True) for row in expected])

    def test_exact_link_and_passive_neighbor_probes(self):
        catalog, blobs = playbook_catalog.load(ROOT)
        identity = "diagnose/network/interfaces"
        blob = blobs[identity]
        play = inventory.load_yaml(blob)[0]
        self.assertTrue(playbook_catalog.exact(catalog, identity)["execution_enabled"])
        self.assertEqual(set(play), {"name", "hosts", "gather_facts", "any_errors_fatal", "tasks"})
        self.assertEqual(play["hosts"], "sasd_targets")
        self.assertIs(play["gather_facts"], False)
        tasks = play["tasks"]
        self.assertEqual(tuple(task["name"] for task in tasks), TASKS)
        self.assertEqual(tasks[0]["ansible.builtin.assert"]["that"],
                         ["ansible_play_hosts_all | length == 1"])
        commands = [
            ["ip", "-brief", "link"],
            ["ip", "-brief", "address"],
            ["ip", "-details", "-statistics", "link", "show"],
            ["ip", "neigh", "show", "nud", "all"],
        ]
        expected = [{"label": " ".join(argv), "required": True,
                     "argv": ["/usr/bin/timeout", "--kill-after=2s", "20s"] + argv}
                    for argv in commands]
        probe = tasks[1]
        self.assertEqual(probe["loop"], expected)
        self.assertEqual(probe["ansible.builtin.command"], {"argv": "{{ item.argv }}"})
        self.assertIs(probe["changed_when"], False)
        self.assertIs(probe["failed_when"], False)
        self.assertIs(probe["check_mode"], False)
        self.assertNotIn("become", probe)
        self.assertEqual(playbook_runner.approved(identity, blob),
                         [(row["label"], True) for row in expected])

    def test_exact_local_dns_configuration_probes(self):
        catalog, blobs = playbook_catalog.load(ROOT)
        identity = "diagnose/network/dns-local"
        blob = blobs[identity]
        play = inventory.load_yaml(blob)[0]
        self.assertTrue(playbook_catalog.exact(catalog, identity)["execution_enabled"])
        self.assertEqual(set(play), {"name", "hosts", "gather_facts", "any_errors_fatal", "tasks"})
        self.assertEqual(play["hosts"], "sasd_targets")
        self.assertIs(play["gather_facts"], False)
        tasks = play["tasks"]
        self.assertEqual(tuple(task["name"] for task in tasks), TASKS)
        self.assertEqual(tasks[0]["ansible.builtin.assert"]["that"],
                         ["ansible_play_hosts_all | length == 1"])
        specs = [
            ("resolv.conf path", ["stat", "-c", "%N", "--", "/etc/resolv.conf"], True),
            ("cat /etc/resolv.conf", ["cat", "/etc/resolv.conf"], True),
            ("NSS hosts policy", ["grep", "-E", "^[[:blank:]]*hosts[[:blank:]]*:",
                                  "/etc/nsswitch.conf"], False),
            ("resolvectl status", ["resolvectl", "status"], False),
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
        self.assertNotIn("become", probe)
        self.assertEqual(playbook_runner.approved(identity, blob),
                         [(row["label"], row["required"]) for row in expected])

    def test_exact_time_provider_probes(self):
        catalog, blobs = playbook_catalog.load(ROOT)
        identity = "diagnose/network/time-sync"
        blob = blobs[identity]
        play = inventory.load_yaml(blob)[0]
        self.assertTrue(playbook_catalog.exact(catalog, identity)["execution_enabled"])
        self.assertEqual(set(play), {"name", "hosts", "gather_facts", "any_errors_fatal", "tasks"})
        self.assertEqual(play["hosts"], "sasd_targets")
        self.assertIs(play["gather_facts"], False)
        tasks = play["tasks"]
        self.assertEqual(tuple(task["name"] for task in tasks), TASKS)
        self.assertEqual(tasks[0]["ansible.builtin.assert"]["that"],
                         ["ansible_play_hosts_all | length == 1"])
        specs = [
            (["date", "--iso-8601=seconds"], True),
            (["timedatectl", "status"], False),
            (["timedatectl", "timesync-status"], False),
            (["chronyc", "-n", "tracking"], False),
        ]
        expected = [{"label": " ".join(argv), "required": required,
                     "argv": ["/usr/bin/timeout", "--kill-after=2s", "20s"] + argv}
                    for argv, required in specs]
        probe = tasks[1]
        self.assertEqual(probe["loop"], expected)
        self.assertEqual(probe["ansible.builtin.command"], {"argv": "{{ item.argv }}"})
        self.assertIs(probe["changed_when"], False)
        self.assertIs(probe["failed_when"], False)
        self.assertIs(probe["check_mode"], False)
        self.assertNotIn("become", probe)
        self.assertEqual(playbook_runner.approved(identity, blob),
                         [(row["label"], row["required"]) for row in expected])

if __name__ == "__main__":
    unittest.main()
