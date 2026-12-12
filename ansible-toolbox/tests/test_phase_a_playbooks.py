"""Focused Phase A playbook contracts; no target connection or device changes."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sasd_admin import inventory, playbook_catalog, playbook_runner
from sasd_admin.playbook_review import TASKS

ROOT = Path(__file__).resolve().parents[1]
TIMEOUT = ["/usr/bin/timeout", "--kill-after=2s", "20s"]


class PhaseAPlaybookTests(unittest.TestCase):
    def test_exact_read_only_probes(self):
        catalog, blobs = playbook_catalog.load(ROOT)
        expected = {
            "diagnose/services/failed-units": [
                (["systemctl", "--failed", "--no-pager", "--plain"], True),
                (["systemctl", "list-jobs", "--no-pager", "--full", "--no-legend"], False),
            ],
            "diagnose/filesystem/tmp-usage": [
                (["df","-P","-B1","/","/tmp","/var/tmp"], True),
                (["df","-Pi","/","/tmp","/var/tmp"], True),
                (["du","-x","-B1","-d1","/tmp"], False),
                (["du","-x","-B1","-d1","/var/tmp"], False),
            ],
            "diagnose/logging/rotation-status": [
                (["systemctl","show","--no-pager","--property=LoadState,ActiveState,SubState,UnitFileState,LastTriggerUSec,NextElapseUSecRealtime","logrotate.timer"], False),
                (["systemctl","show","--no-pager","--property=LoadState,ActiveState,SubState,Result,ExecMainCode,ExecMainStatus,ExecMainStartTimestamp,ExecMainExitTimestamp","logrotate.service"], False),
            ],
            "diagnose/system/process-limits": [
                (["cat","/proc/sys/fs/file-nr"], True),
                (["cat","/proc/sys/kernel/threads-max"], True),
                (["cat","/proc/sys/kernel/pid_max"], True),
            ],
            "diagnose/packages/reboot-hints": [
                (["uname", "-r"], True),
                (["cat", "/etc/os-release"], True),
                (["find", "/run", "-maxdepth", "1", "(", "-name", "reboot-required",
                  "-o", "-name", "reboot-required.pkgs", ")", "-printf", r"%f %y\n"], True),
                (["find", "-H", "/lib/modules", "-mindepth", "1", "-maxdepth", "1",
                  "-type", "d", "-printf", r"%f\n"], False),
            ],
            "diagnose/hardware/raid-status": [
                (["cat", "/proc/mdstat"], True),
                (["lsblk", "-o", "NAME,TYPE,SIZE,RO,TRAN,ROTA"], False),
            ],
        }
        for identity, specs in expected.items():
            with self.subTest(identity=identity):
                blob = blobs[identity]
                playbook_runner.approved(identity, blob)
                play = inventory.load_yaml(blob)[0]
                self.assertEqual(set(play), {"name", "hosts", "gather_facts", "any_errors_fatal", "tasks"})
                self.assertEqual(play["hosts"], "sasd_targets")
                self.assertIs(play["gather_facts"], False)
                tasks = play["tasks"]
                self.assertEqual(tuple(t["name"] for t in tasks), TASKS)
                self.assertEqual(tasks[0]["ansible.builtin.assert"]["that"],
                                 ["ansible_play_hosts_all | length == 1"])
                probe = tasks[1]
                self.assertEqual(probe["ansible.builtin.command"], {"argv": "{{ item.argv }}"})
                self.assertIs(probe["changed_when"], False)
                self.assertIs(probe["check_mode"], False)
                self.assertIs(probe["failed_when"], False)
                self.assertNotIn("become", play)
                self.assertNotIn("become", probe)
                self.assertEqual([(p["argv"], p["required"]) for p in probe["loop"]],
                                 [(TIMEOUT + argv, required) for argv, required in specs])
                self.assertTrue(playbook_catalog.exact(catalog, identity)["execution_enabled"])


if __name__ == "__main__":
    unittest.main()
