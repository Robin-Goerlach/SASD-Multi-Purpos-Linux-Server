"""Security diagnostic fixtures; no privileged access or production targets."""
import base64
import contextlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sasd_admin import remote, secctl, security_probes
from sasd_admin.inventory import serialize

ACCOUNTS = {"accounts": [{"name": "root", "uid": 0, "gid": 0, "shell": "/bin/bash"},
                        {"name": "ops", "uid": 1000, "gid": 27, "shell": "/bin/bash"},
                        {"name": "worker", "uid": 1001, "gid": 1001, "shell": "/bin/false"}],
            "admin_groups": [{"name": "sudo", "gid": 27, "members": ["other"]}]}


def outcome(stdout, rc=0):
    return {"status": "ok" if rc == 0 else "failed",
            "exit_code": 0 if rc == 0 else 7, "data": {"stdout": stdout, "rc": rc, "stderr": ""}}


class SecurityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.path = self.directory / "hosts.yml"
        self.path.write_bytes(serialize({"hosts": {"lab01": {
            "ansible_host": "192.0.2.1", "ansible_user": "ops"}}, "children": {}},
            {"off01": {"variables": {"ansible_user": "ops"}, "groups": []}}))

    def test_accounts_and_group_candidates(self):
        data = secctl.accounts_view(json.dumps(ACCOUNTS), "privileged-users")
        self.assertEqual(data["uid_zero_accounts"], ["root"])
        self.assertEqual(data["group_candidates"], ["ops", "other"])
        self.assertFalse(data["effective_sudo_policy_verified"])
        self.assertEqual(len(secctl.accounts_view(json.dumps(ACCOUNTS), "users")["accounts"]), 3)
        for bad in ("{}", '{"accounts":[],"admin_groups":[]}', '{"accounts":[{}],"admin_groups":[]}'):
            with self.assertRaises(remote.RemoteError):
                secctl.accounts_view(bad, "users")

    def test_ssh_metadata_and_hardening(self):
        config = {"permitrootlogin": "no", "passwordauthentication": "no",
                  "pubkeyauthentication": "yes", "strictmodes": "yes"}
        self.assertFalse(secctl.ssh_config_view(json.dumps(config))["running_daemon_verified"])
        with self.assertRaises(remote.RemoteError):
            secctl.ssh_config_view(json.dumps(dict(config, authorizedkeyscommand="secret")))
        keys = {"account": "ops", "records": [{"type": "ssh-ed25519",
                 "fingerprint": "SHA256:"+"A"*43, "options_present": True}],
                "unsupported_lines": 1, "mode": 384}
        self.assertFalse(secctl.ssh_keys_view(json.dumps(keys))["effective_authorization_verified"])
        keys["records"][0]["comment"] = "secret"
        with self.assertRaises(remote.RemoteError):
            secctl.ssh_keys_view(json.dumps(keys))
        data = outcome("\n".join(key+" = 0" for key in security_probes.HARDENING_KEYS))
        secctl.transform("hardening", data)
        self.assertEqual(len(data["data"]["settings"]), len(security_probes.HARDENING_KEYS))
        with self.assertRaises(remote.RemoteError):
            secctl.transform("hardening", outcome("kernel.kptr_restrict=1"))

    def test_cli_orders_and_private_failure(self):
        with patch.object(secctl, "ansible_probe", side_effect=lambda *a: outcome(json.dumps(ACCOUNTS))) as probe:
            for args in (["-i", str(self.path), "users", "lab01"],
                         ["users", "lab01", "-i", str(self.path)]):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    rc = secctl.main([*args, "--format", "json"])
                self.assertEqual(rc, 0, out.getvalue())
                self.assertEqual(json.loads(out.getvalue())["data"]["scope"], "local_files_only")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(secctl.main(["users", "off01", "-i", str(self.path)]), 3)
            self.assertEqual(probe.call_count, 2)
        for rc in (0, 1, 124):
            with patch.object(secctl, "ansible_probe", return_value=outcome("DO_NOT_DISCLOSE", rc)):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    code = secctl.main(["ssh-status", "lab01", "-i", str(self.path)])
                self.assertEqual(code, 6 if rc == 124 else 7)
                self.assertNotIn("DO_NOT_DISCLOSE", out.getvalue())

    def test_reuse_and_fixed_operations(self):
        with patch.object(secctl, "ansible_probe", return_value=outcome('{"nftables":[]}')) as probe:
            result = secctl.execute({}, "firewall", 30)
            self.assertEqual(result["data"]["nftables"], [])
            probe.assert_called_once_with({}, "network.firewall-status", 30)
        with patch.object(secctl.pkgctl, "execute", return_value={
                "exit_code": 5, "status": "not_supported"}) as probe:
            self.assertEqual(secctl.execute({}, "updates", 30)["exit_code"], 5)
            probe.assert_called_once_with({}, "security-updates", 30)
        for operation, spec in remote.SECURITY_OPERATIONS.items():
            self.assertEqual(remote.operation_spec(operation), spec)
            self.assertEqual(spec[0], "ansible.builtin.command")
            self.assertEqual(spec[1]["argv"][0], "/usr/bin/timeout")
        report = secctl.execute
        with patch.object(secctl, "ansible_probe", return_value=outcome("")):
            self.assertIn("not a complete", report({}, "failed-logins", 30)["note"])

    def test_native_key_parser_fixture(self):
        # Exercise only a disposable home directory, not actual user keys.
        directory = self.directory / ".ssh"
        directory.mkdir(mode=0o700)
        key = directory / "authorized_keys"
        kind = b"ssh-ed25519"
        blob = len(kind).to_bytes(4, "big") + kind + (32).to_bytes(4, "big") + b"A"*32
        encoded = base64.b64encode(blob).decode()
        key.write_text('command="echo private-comment" ssh-ed25519 '+encoded+
                       ' ignored-comment\ninvalid line\n')
        key.chmod(0o600)
        script = security_probes.SSH_KEYS_PROBE.replace("Path(account.pw_dir)", "Path("+repr(str(self.directory))+")")
        run = remote.run_process([sys.executable, "-I", "-c", script], 5)
        self.assertEqual(run["rc"], 0, run)
        report = secctl.ssh_keys_view(run["stdout"])
        self.assertEqual(len(report["records"]), 1)
        self.assertTrue(report["records"][0]["options_present"])
        self.assertEqual(report["unsupported_lines"], 1)
        self.assertNotIn("private-comment", run["stdout"])
        self.assertNotIn("ignored-comment", run["stdout"])
        key.unlink()
        key.symlink_to(self.path)
        run = remote.run_process([sys.executable, "-I", "-c", script], 5)
        self.assertNotEqual(run["rc"], 0)
        self.assertEqual(run["stdout"], "")

    def test_native_key_parser_empty_and_unsafe_fixtures(self):
        directory = self.directory / ".ssh"
        directory.mkdir(mode=0o700)
        key = directory / "authorized_keys"
        script = security_probes.SSH_KEYS_PROBE.replace(
            "Path(account.pw_dir)", "Path("+repr(str(self.directory))+")")

        def run():
            return remote.run_process([sys.executable, "-I", "-c", script], 5)

        key.write_text("")
        key.chmod(0o600)
        result = run()
        self.assertEqual(result["rc"], 0)
        self.assertEqual(secctl.ssh_keys_view(result["stdout"])["records"], [])
        key.write_text("x" * 131073)
        result = run()
        self.assertNotEqual(result["rc"], 0)
        self.assertEqual(result["stdout"], "")
        key.write_text("synthetic private marker")
        key.chmod(0o666)
        result = run()
        self.assertNotEqual(result["rc"], 0)
        self.assertEqual(result["stdout"], "")
        key.unlink()
        result = run()
        self.assertNotEqual(result["rc"], 0)
        self.assertEqual(result["stdout"], "")

    @unittest.skipUnless(shutil.which("ansible"), "Ansible unavailable")
    def test_native_local_accounts(self):
        # No privileged commands or access to actual SSH keys in CI.
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            inventory, env = remote.prepare_ansible(directory, remote.select_target(self.path, "lab01"))
            inventory.write_text(json.dumps({"all":{"hosts":{"sasd_target":{
                "ansible_connection":"local","ansible_python_interpreter":sys.executable}}}}))
            module, args = remote.operation_spec("security.accounts")
            run = remote.run_process([shutil.which("ansible"), "sasd_target", "-i", str(inventory),
                "-c", "local", "-m", module, "-a", json.dumps(args)], 30, cwd=directory, env=env)
            data = json.loads((directory / "result.json").read_text())
            self.assertEqual(run["rc"], 0, (run["rc"], data["status"]))
            result = {"exit_code": 0, "data": data["data"]}
            secctl.transform("privileged-users", result)
            self.assertIn("root", result["data"]["uid_zero_accounts"])


if __name__ == "__main__":
    unittest.main()

