"""Explicit runtime intent and pinned read-only activation review."""
import contextlib
import io
import json
from datetime import datetime,timezone
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import service_activation as activation, service_recovery as recovery
from sasd_admin import inventory,maintenance_policy,playbook_catalog,playbookctl,remote
from test_service_recovery import ROOT,UNIT,KEY,state,native

CONSTRAINTS={"unit":UNIT,"action":"review-activation","desired_state":"running"}


def observation(**changes):
    values=dict(ActiveState="inactive",SubState="dead",Result="success",MainPID="0",
                Job="0",TriggeredBy="",StopWhenUnneeded="no")
    values.update(changes)
    extras={key:values.pop(key) for key in activation.EXTRA}
    return state(**values)+"\n"+"\n".join(f"{key}={value}" for key,value in extras.items())


class ActivationTests(unittest.TestCase):
    def assess(self,desired="running",**changes):
        return activation.assess(activation.decode(observation(**changes),UNIT),
                                 {**CONSTRAINTS,"desired_state":desired})

    def test_only_explicit_running_intent_is_candidate(self):
        for desired,decision in (("running","review_candidate_only"),
                                 ("stopped","desired_state_observed"),
                                 ("on-demand","on_demand_no_action")):
            value=self.assess(desired)
            self.assertEqual(value["decision"],decision)
            for key in ("approval_granted","execution_enabled","apply_enabled",
                        "preconditions_verified","privileges_verified","dependencies_verified",
                        "administrator_intent_verified"):
                self.assertIs(value[key],False)
            self.assertIsNone(value["verification_passed"])

    def test_running_does_not_imply_boot_enablement_or_functional_health(self):
        for desired,decision in (("running","desired_state_observed"),
                                 ("stopped","unexpected_running_review"),
                                 ("on-demand","on_demand_no_action")):
            value=self.assess(desired,ActiveState="active",SubState="running",MainPID="42",
                              UnitFileState="disabled")
            self.assertEqual(value["decision"],decision)
            self.assertIsNone(value["verification_passed"])

    def test_fail_closed_and_h14_separation(self):
        for changes in (dict(LoadState="not-found"),dict(LoadState="masked"),
                        dict(UnitFileState="masked-runtime"),dict(UnitFileState="disabled"),
                        dict(UnitFileState="static"),dict(UnitFileState="enabled-runtime"),
                        dict(ActiveState="failed",SubState="failed",Result="exit-code"),
                        dict(ActiveState="activating"),dict(ActiveState="deactivating"),
                        dict(Job="42"),dict(TriggeredBy="lab.socket"),dict(StopWhenUnneeded="yes"),
                        dict(RefuseManualStart="yes"),dict(CanStart="no"),
                        dict(NeedDaemonReload="yes"),dict(NRestarts="1"),dict(Restart="always"),
                        dict(Type="oneshot"),dict(Result="exit-code"),dict(MainPID="9"),
                        dict(ActiveState="active",SubState="exited")):
            with self.subTest(changes=changes):
                self.assertEqual(self.assess(**changes)["decision"],"blocked")
        h14=recovery.assess(recovery.decode(state(),UNIT),{"unit":UNIT,"action":"start-failed"})
        self.assertEqual(h14["decision"],"candidate")
        self.assertEqual(self.assess(ActiveState="failed",SubState="failed",Result="exit-code")
                         ["blockers"],["failed_state_requires_separate_recovery_review"])

    def test_strict_schema_and_private_trigger_names(self):
        data=activation.decode(observation(TriggeredBy="private.socket"),UNIT)
        self.assertTrue(data["trigger_source_hint"])
        self.assertNotIn("private.socket",str(data))
        for raw in (observation(Id="alias.service"),observation()+"\nJob=0",
                    observation()+"\nExecStart=private",observation().replace("Job=0\n",""),
                    observation(StopWhenUnneeded="maybe"),observation(MainPID="-1"),
                    observation()+"\n"+"a"*8192,""):
            with self.assertRaises(remote.RemoteError):
                activation.decode(raw,UNIT)
        for changes in ({"pending_job_hint":0},{"trigger_source_hint":"no"},{"extra":True}):
            with self.assertRaises(remote.RemoteError):
                activation.assess({**data,**changes},CONSTRAINTS)
        self.assertFalse(activation.decode(observation(Job=""),UNIT)["pending_job_hint"])

    def test_fixed_read_only_route_and_pin(self):
        module,args=remote.operation_spec(activation.OPERATION,unit=UNIT)
        self.assertEqual(module,"ansible.builtin.command")
        self.assertEqual(args["argv"][-2:],["--",UNIT])
        self.assertIn("show",args["argv"])
        for word in ("start","restart","enable","disable","unmask","stop"):
            self.assertNotIn(word,args["argv"])
        for unit in ("ssh.service","nginx.service","*.service",None,["lab.service"]):
            with self.assertRaises(inventory.InventoryError):
                remote.operation_spec(activation.OPERATION,unit=unit)
        with patch.object(remote,"executable",side_effect=AssertionError("not dispatched")):
            with self.assertRaises(inventory.InventoryError):
                remote.ansible_probe({},activation.OPERATION,30,unit=UNIT)

    def test_pinned_observation_and_warning_timeout(self):
        with patch.object(remote,"ansible_probe",return_value=native(observation())) as probe:
            value=activation.run({},CONSTRAINTS,30,host_key=KEY)
            self.assertEqual(value["status"],"planned")
            probe.assert_called_once_with({},activation.OPERATION,30,unit=UNIT,host_key=KEY)
        for response,code in ((native("",124),6),(native("",1),7),
                              (native(observation(),stderr="warning"),7)):
            with patch.object(remote,"ansible_probe",return_value=response):
                value=activation.run({},CONSTRAINTS,30,host_key=KEY)
                self.assertEqual(value["exit_code"],code)
                self.assertEqual(value["data"]["decision"],"unknown")

    def test_exact_policy_and_catalog(self):
        catalog,_=playbook_catalog.load(ROOT)
        row=playbook_catalog.exact(catalog,activation.ID)
        self.assertFalse(row["execution_enabled"])
        grant={"host":"lab01","address":"192.0.2.10","ssh_user":"ops","ssh_port":22,
               "controller_uid":1001,"ssh_host_ed25519":KEY,"playbook_id":activation.ID,
               "playbook_sha256":row["sha256"],"approval_ref":"ACTIVATION-LAB",
               "not_before_utc":"2026-12-10T00:00:00Z","expires_at_utc":"2026-12-11T00:00:00Z",
               "constraints":CONSTRAINTS}
        def raw(g):
            return json.dumps({"schema_version":2,"grants":[g]}).encode()
        self.assertEqual(maintenance_policy.parse(raw(grant),catalog),[grant])
        for bad in ({"action":"start"},{"unit":"ssh.service"},{"desired_state":"enabled"},
                    {"desired_state":[]},{"apply":True}):
            with self.assertRaises(inventory.InventoryError):
                maintenance_policy.parse(raw({**grant,"constraints":{**CONSTRAINTS,**bad}}),catalog)

    def test_cli_precheck_only(self):
        catalog,_=playbook_catalog.load(ROOT)
        row=playbook_catalog.exact(catalog,activation.ID)
        grant={"host":"lab01","address":"192.0.2.10","ssh_user":"ops","ssh_port":22,
               "controller_uid":1001,"ssh_host_ed25519":KEY,"playbook_id":activation.ID,
               "playbook_sha256":row["sha256"],"approval_ref":"ACTIVATION-LAB",
               "not_before_utc":"2026-12-10T00:00:00Z","expires_at_utc":"2026-12-11T00:00:00Z",
               "constraints":CONSTRAINTS}
        raw=json.dumps({"schema_version":2,"grants":[grant]}).encode()
        evaluate=maintenance_policy.evaluate
        now=datetime(2026,12,10,12,tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/"hosts.yml"
            path.write_bytes(inventory.serialize({"hosts":{"lab01":{"ansible_host":"192.0.2.10",
                 "ansible_user":"ops"}},"children":{"sasd_targets":{"hosts":{"lab01":None}}}},{}))
            def call(command,flag):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    rc=playbookctl.main([command,activation.ID,"lab01","-i",str(path),
                         "--source-root",str(ROOT),flag,"--format","json"])
                    data=json.loads(out.getvalue())
                    self.assertEqual(rc,data["exit_code"])
                    self.assertFalse(data["changed"])
                    self.assertFalse(data["execution_enabled"])
                    self.assertNotIn(KEY,out.getvalue())
                    return data
            with patch.object(maintenance_policy,"read_policy",return_value=raw), \
                 patch.object(maintenance_policy,"evaluate",side_effect=lambda g,d,t,r,u,n:
                              evaluate(g,d,t,r,1001,now)), \
                 patch.object(remote,"ansible_probe",return_value=native(observation())) as probe:
                value=call("precheck","--confirm-precheck")
                self.assertEqual(value["status"],"planned")
                self.assertTrue(value["target_contacted"])
                self.assertFalse(value["data"]["approval_granted"])
                for command in ("maintenance-check","postcheck","run"):
                    flag="--confirm-diagnostic" if command=="run" else "--confirm-"+command
                    self.assertNotEqual(call(command,flag)["exit_code"],0)
                with patch("sasd_admin.service_activation_privileged.run",return_value={
                        "status":"blocked","exit_code":7,"data":{"decision":"administrative_block",
                        "target_readiness":"observed","approval_granted":False}}) as privileged:
                    value=call("privileged-precheck","--confirm-privileged-precheck")
                    self.assertEqual(value["data"]["decision"],"administrative_block")
                    privileged.assert_called_once()
                probe.assert_called_once()


if __name__=="__main__":
    unittest.main()
