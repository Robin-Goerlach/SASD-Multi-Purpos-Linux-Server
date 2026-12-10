"""H14 candidate tests; no target contacts or systemd mutations."""
import base64
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sasd_admin import (host_pin, inventory, maintenance_policy, playbook_catalog,
                        playbookctl, remote, service_recovery as recovery)

ROOT = Path(__file__).resolve().parents[1]
UNIT = "sasd-recovery-lab.service"
CONSTRAINTS = {"unit": UNIT, "action": "start-failed"}
KEY = base64.b64encode(host_pin.WIRE_PREFIX + b"x"*32).decode("ascii")


def state(**changes):
    values = dict(Id=UNIT, LoadState="loaded", ActiveState="failed", SubState="failed",
                  UnitFileState="enabled", Result="exit-code", MainPID="0", NRestarts="0",
                  Type="simple", CanStart="yes", RefuseManualStart="no",
                  NeedDaemonReload="no", Restart="no")
    values.update(changes)
    return "\n".join(f"{key}={value}" for key, value in values.items())


def native(stdout, rc=0, stderr=""):
    return {"exit_code": 0 if rc == 0 else 7,
            "data": {"stdout": stdout, "stderr": stderr, "rc": rc}}


class RecoveryTests(unittest.TestCase):
    def assess(self, **changes):
        return recovery.assess(recovery.decode(state(**changes), UNIT), CONSTRAINTS)

    def test_candidate_not_authority(self):
        result = self.assess()
        self.assertEqual(result["decision"], "candidate")
        for field in ("approval_granted", "execution_enabled", "preconditions_verified",
                      "privileges_verified"):
            self.assertIs(result[field], False)
        self.assertIsNone(result["verification_passed"])
        self.assertEqual(self.assess(ActiveState="active", SubState="running", MainPID="12",
                                     Result="success")["decision"], "not_needed")

    def test_fail_closed_states(self):
        for changes in (dict(LoadState="masked"), dict(UnitFileState="disabled"),
                        dict(UnitFileState="static"), dict(Type="oneshot"),
                        dict(ActiveState="inactive", SubState="dead"), dict(ActiveState="activating"),
                        dict(ActiveState="active", SubState="running"), dict(NRestarts="1"),
                        dict(Restart="on-failure"), dict(Result="start-limit-hit"),
                        dict(Result="oom-kill"), dict(Result="core-dump"), dict(MainPID="55"),
                        dict(CanStart="no"), dict(RefuseManualStart="yes"), dict(NeedDaemonReload="yes")):
            with self.subTest(changes=changes):
                self.assertEqual(self.assess(**changes)["decision"], "blocked")

    def test_strict_native_evidence(self):
        for output in (state(Id="alias.service"), state(NRestarts="infinity"),
                       state(MainPID="-1"), state(CanStart="true"), state()+"\nResult=success",
                       state()+"\nExecStart=secret", state().replace("Type=simple\n", ""), "",
                       state(MainPID="18446744073709551615"), state()+"\n"+ "x"*9000):
            with self.subTest(output=output[:70]), self.assertRaises(remote.RemoteError):
                recovery.decode(output, UNIT)

    def test_fixed_argv_and_exclusions(self):
        module, args = remote.operation_spec(recovery.OPERATION, unit=UNIT)
        self.assertEqual(module, "ansible.builtin.command")
        self.assertEqual(args["argv"][-2:], ["--", UNIT])
        self.assertIn("show", args["argv"])
        self.assertNotIn("start", args["argv"])
        for unit in ("ssh.service", "nftables.service", "pihole-FTL.service", "postgresql.service",
                     "network.service", "*.service", "--help.service", None, ["nginx.service"]):
            with self.subTest(unit=unit), self.assertRaises(inventory.InventoryError):
                remote.operation_spec(recovery.OPERATION, unit=unit)
        with patch.object(remote, "executable", side_effect=AssertionError("no dispatch")):
            with self.assertRaises(inventory.InventoryError):
                remote.ansible_probe({}, recovery.OPERATION, 30, unit=UNIT)

    def test_pinned_probe_and_errors(self):
        with patch.object(remote, "ansible_probe", return_value=native(state())) as probe:
            result = recovery.run({}, CONSTRAINTS, 30, host_key=KEY)
            probe.assert_called_once_with({}, recovery.OPERATION, 30, unit=UNIT, host_key=KEY)
            self.assertEqual(result["status"], "planned")
            self.assertTrue(result["data"]["host_key_verified"])
        for response, code in ((native("",124),6), (native("",1),7),
                               (native(state(),stderr="warning"),7)):
            with patch.object(remote, "ansible_probe", return_value=response):
                result = recovery.run({}, CONSTRAINTS, 30, host_key=KEY)
                self.assertEqual(result["exit_code"], code)
                self.assertEqual(result["data"]["decision"], "unknown")

    def test_independent_postcondition(self):
        after = recovery.decode(state(ActiveState="active", SubState="running",
                                      MainPID="42", Result="success"), UNIT)
        for complete, functional, expected in ((True,True,"condition_met"),
                (True,False,"verification_failed"), (True,None,"unknown"),
                (False,True,"native_failed"), (None,True,"unknown")):
            result = recovery.postcondition(UNIT,after,native_completed=complete,
                                            functional_passed=functional)
            self.assertEqual(result["decision"],expected)
            self.assertEqual(result["verification_passed"] is True,expected=="condition_met")
        result = recovery.postcondition(UNIT,recovery.decode(state(),UNIT),
                                        native_completed=True,functional_passed=True)
        self.assertEqual(result["decision"],"verification_failed")

    def test_catalog_policy_and_cli(self):
        catalog,_ = playbook_catalog.load(ROOT)
        row = playbook_catalog.exact(catalog,recovery.ID)
        self.assertFalse(row["execution_enabled"])
        grant = {"host":"lab01","address":"192.0.2.10","ssh_user":"ops","ssh_port":22,
                 "controller_uid":1001,"ssh_host_ed25519":KEY,"playbook_id":recovery.ID,
                 "playbook_sha256":row["sha256"],"approval_ref":"H14-LAB",
                 "not_before_utc":"2026-12-10T00:00:00Z","expires_at_utc":"2026-12-11T00:00:00Z",
                 "constraints":CONSTRAINTS}
        def raw(grant):
            return json.dumps({"schema_version":2,"grants":[grant]}).encode()
        self.assertEqual(maintenance_policy.parse(raw(grant),catalog),[grant])
        for bad in ({"unit":UNIT,"action":"restart"}, {"unit":"ssh.service","action":"start-failed"},
                    {**CONSTRAINTS,"apply":True}, {"unit":[],"action":"start-failed"}):
            with self.assertRaises(inventory.InventoryError):
                maintenance_policy.parse(raw({**grant,"constraints":bad}),catalog)
        from datetime import datetime, timezone
        original = maintenance_policy.evaluate
        now = datetime(2026,12,10,12,tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)/"hosts.yml"
            path.write_bytes(inventory.serialize({"hosts":{"lab01":{"ansible_host":"192.0.2.10",
                "ansible_user":"ops"}},"children":{"sasd_targets":{"hosts":{"lab01":None}}}},{}))
            def call(command, flag):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    rc=playbookctl.main([command,recovery.ID,"lab01","-i",str(path),
                         "--source-root",str(ROOT),flag,"--format","json"])
                data=json.loads(out.getvalue())
                self.assertEqual(rc,data["exit_code"])
                self.assertFalse(data["changed"])
                self.assertFalse(data["execution_enabled"])
                self.assertNotIn(KEY,out.getvalue())
                return data
            with patch.object(maintenance_policy,"read_policy",return_value=raw(grant)), \
                 patch.object(maintenance_policy,"evaluate",side_effect=lambda g,d,t,r,u,n:
                              original(g,d,t,r,1001,now)), \
                 patch.object(remote,"ansible_probe",return_value=native(state())) as probe:
                result=call("precheck","--confirm-precheck")
                self.assertEqual(result["status"],"planned")
                self.assertTrue(result["target_contacted"])
                self.assertFalse(result["data"]["approval_granted"])
                with patch("sasd_admin.service_workflow.check",return_value={
                        "status":"planned","exit_code":0,"data":{"decision":"candidate_only",
                        "target_readiness":"observed"}}) as combined:
                    self.assertEqual(call("maintenance-check","--confirm-maintenance-check")["exit_code"],0)
                    combined.assert_called_once()
                with patch("sasd_admin.service_privileged.run",return_value={
                        "status":"planned","exit_code":0,"data":{"decision":"candidate",
                        "target_readiness":"observed","privileged_check_completed":True}}) as delegated:
                    privileged=call("privileged-precheck","--confirm-privileged-precheck")
                    self.assertTrue(privileged["data"]["privileged_check_completed"])
                    delegated.assert_called_once()
                with patch("sasd_admin.service_postcheck.run",return_value={
                        "status":"ok","exit_code":0,"data":{"decision":"condition_observed",
                        "verification_passed":True,"target_readiness":"observed"}}) as postcheck:
                    observed=call("postcheck","--confirm-postcheck")
                    self.assertTrue(observed["data"]["verification_passed"])
                    postcheck.assert_called_once()
                self.assertEqual(call("run","--confirm-diagnostic")["exit_code"],3)
                self.assertEqual(probe.call_count,1)
            with patch.object(maintenance_policy,"read_policy",return_value=b'{"schema_version":2,"grants":[]}'), \
                 patch.object(remote,"ansible_probe",side_effect=AssertionError("no grant")):
                self.assertEqual(call("precheck","--confirm-precheck")["status"],"denied")
                self.assertEqual(call("postcheck","--confirm-postcheck")["status"],"denied")


if __name__ == "__main__":
    unittest.main()
