"""Independent target policy, hold and delegated report tests; no systemd calls."""
from datetime import datetime,timezone
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import apt_target as trust, inventory, remote
from sasd_admin import service_activation_target as target, service_activation_helper as helper
from sasd_admin import service_activation_bundle as bundle, service_activation_privileged as privileged
from test_service_activation import CONSTRAINTS,KEY

NOW=datetime(2026,12,11,12,tzinfo=timezone.utc)
WINDOW={"not_before_utc":"2026-12-11T00:00:00Z","expires_at_utc":"2026-12-12T00:00:00Z"}
GRANT={**CONSTRAINTS,**WINDOW,"account":"ops","uid":1001,"approval_ref":"ACT-REVIEW",
       "stop_disposition":"reviewed-restart-permitted"}
HOLD={"schema_version":1,"unit":target.UNIT,"mode":"clear","review_ref":"ACT-REVIEW",**WINDOW}
CALLER=("ops",1001)
HOST={"user":"ops"}

def raw(value):
    return json.dumps(value).encode()

def policy(grant):
    return raw({"schema_version":1,"grant":grant})

def check(grant=GRANT,hold=HOLD,caller=CALLER):
    def read(path,limit,mode=None):
        return {target.POLICY:policy(grant),target.HOLD:raw(hold),
                "/etc/passwd":b"ops:x:1001:1001::/home/ops:/bin/sh\n"}[path]
    with patch.object(trust,"read_trusted",side_effect=read):
        return target.check(caller,now=lambda:NOW)

def report(data):
    return {"schema_version":1,"helper_version":helper.VERSION,"operation":"service-activation-check",
            "changed":False,"apply_enabled":False,"approval_granted":False,"verification_passed":None,
            "caller_identity_verified":True,"caller_account":"ops","status":"observed","exit_code":0,
            "helper_sha256":hashlib.sha256(bundle.build()).hexdigest(),"data":data}


class PolicyTests(unittest.TestCase):
    def test_explicit_clear_and_matching_reference_only_candidate(self):
        value=check()
        self.assertEqual(value["decision"],"intent_review_candidate_only")
        self.assertTrue(value["intent_review_eligible"])
        self.assertFalse(value["administrator_intent_verified"])
        self.assertFalse(value["shared_service_lock_verified"])
        self.assertNotIn("ACT-REVIEW",str(value))

    def test_all_holds_block_even_after_expiration(self):
        for mode in target.MODES-{"clear"}:
            for expires in (WINDOW["expires_at_utc"],"2026-12-11T01:00:00Z"):
                value=check(hold={**HOLD,"mode":mode,"expires_at_utc":expires})
                self.assertEqual(value["decision"],"administrative_block")
                self.assertFalse(value["intent_review_eligible"])

    def test_expired_future_or_unmatched_clear_blocks(self):
        for changes in ({"expires_at_utc":"2026-12-11T01:00:00Z"},
                        {"not_before_utc":"2026-12-11T13:00:00Z"},
                        {"review_ref":"OTHER"}):
            self.assertEqual(check(hold={**HOLD,**changes})["decision"],"administrative_block")

    def test_intent_and_stop_disposition_blocks(self):
        for changes in ({"desired_state":"stopped"},{"desired_state":"on-demand"},
                        {"stop_disposition":"do-not-start"},{"stop_disposition":"unknown"}):
            self.assertEqual(check(grant={**GRANT,**changes})["decision"],"administrative_block")

    def test_invalid_policy_or_identity_denied(self):
        for changes in ({"account":"root"},{"uid":True},{"unit":"ssh.service"},{"action":"start"},
                        {"desired_state":[]},{"stop_disposition":"ignore"},
                        {"expires_at_utc":"2026-12-11T01:00:00Z"},{"approval_ref":"bad space"},
                        {"extra":True}):
            with self.assertRaises(trust.Blocked):
                target.parse_policy(policy({**GRANT,**changes}),NOW)
        with self.assertRaises(trust.Blocked):
            target.parse_policy(policy(None),NOW)
        with self.assertRaises(trust.Blocked):
            check(caller=("ops",1002))
        with self.assertRaises(trust.Blocked):
            check(caller=("ops",True))

    def test_missing_invalid_or_changed_hold_denied(self):
        for changes in ({"mode":"ignore"},{"unit":"ssh.service"},{"schema_version":True},
                        {"review_ref":""},{"extra":True},{"expires_at_utc":"2027-03-01T00:00:00Z"}):
            with self.assertRaises(trust.Blocked):
                target.parse_hold(raw({**HOLD,**changes}),NOW)
        with patch.object(trust,"read_trusted",side_effect=FileNotFoundError("private")):
            with self.assertRaises(FileNotFoundError):
                target.check(CALLER,now=lambda:NOW)
        first=(GRANT,HOLD,True,True,"a"*64,"b"*64)
        second=(GRANT,{**HOLD,"mode":"maintenance"},True,True,"a"*64,"c"*64)
        with patch.object(target,"snapshot",side_effect=[first,second]):
            with self.assertRaises(trust.Blocked):
                target.check(CALLER,now=lambda:NOW)


class DelegatedTests(unittest.TestCase):
    def test_report_never_grants_activation(self):
        for data in (check(),check(hold={**HOLD,"mode":"maintenance"})):
            result=privileged.interpret(json.dumps(report(data)),HOST,CONSTRAINTS)
            self.assertEqual(result["exit_code"],7)
            self.assertFalse(result["data"]["approval_granted"])
            self.assertTrue(result["data"]["privileged_check_completed"])
            self.assertFalse(result["data"]["manager_state_verified"])

    def test_tampering_and_controller_target_mismatch(self):
        for changes in ({"hold_mode":"maintenance"},{"hold_window_current":1},
                        {"hold_review_matches":False},{"desired_state":"stopped"},
                        {"shared_service_lock_verified":True},{"hold_sha256":"bad"},
                        {"extra":"secret"}):
            with self.assertRaises(remote.RemoteError):
                privileged.interpret(json.dumps(report({**check(),**changes})),HOST,CONSTRAINTS)
        for changes in ({"helper_sha256":"0"*64},{"caller_account":"other"},{"apply_enabled":True}):
            with self.assertRaises(remote.RemoteError):
                privileged.interpret(json.dumps({**report(check()),**changes}),HOST,CONSTRAINTS)

    def test_deterministic_bundle_and_denied_arguments(self):
        data=bundle.build()
        self.assertEqual(data,bundle.build())
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertEqual(set(archive.namelist()),{"__main__.py",*("sasd_admin/"+m for m in bundle.MODULES)})
        with tempfile.TemporaryDirectory() as work:
            app=Path(work)/"helper"
            app.write_bytes(data)
            for args in ([],["--apply"],["--check-delegated","--start"]):
                result=subprocess.run([sys.executable,"-IS",str(app),*args],capture_output=True,timeout=10)
                self.assertEqual(result.returncode,3)
                self.assertFalse(json.loads(result.stdout)["apply_enabled"])

    def test_fixed_pinned_route(self):
        module,args=remote.operation_spec(helper.OPERATION)
        self.assertEqual(module,"ansible.builtin.command")
        self.assertEqual(args["argv"][-5:],["/usr/bin/sudo","-n","--",helper.INSTALLED,"--check-delegated"])
        with self.assertRaises(inventory.InventoryError):
            remote.operation_spec(helper.OPERATION,unit="ssh.service")
        with patch.object(remote,"executable",side_effect=AssertionError("not dispatched")):
            with self.assertRaises(inventory.InventoryError):
                remote.ansible_probe(HOST,helper.OPERATION,30)
        value={"exit_code":0,"data":{"rc":0,"stderr":"","stdout":json.dumps(report(check()))}}
        with patch.object(remote,"ansible_probe",return_value=value) as probe:
            self.assertEqual(privileged.run(HOST,CONSTRAINTS,30,host_key=KEY)["exit_code"],7)
            probe.assert_called_once_with(HOST,helper.OPERATION,30,host_key=KEY)


if __name__=="__main__":
    unittest.main()
