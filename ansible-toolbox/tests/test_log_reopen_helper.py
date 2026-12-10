"""H15 privileged check boundary and lab fixture tests, no target changes."""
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
from sasd_admin import apt_target as trust, log_reopen_helper as helper
from sasd_admin import log_reopen_bundle as bundle, log_reopen_privileged as privileged
from sasd_admin import log_reopen_probe as probe, log_reopen_holders as holders, log_reopen as log, remote, inventory
from test_log_reopen import CONSTRAINTS,TARGET,REPORT,KEY

ROOT=Path(__file__).resolve().parents[1]
NOW=datetime(2026,12,10,12,tzinfo=timezone.utc)
GRANT={**CONSTRAINTS,"account":"ops","uid":1001,"approval_ref":"H15-LAB",
       "not_before_utc":"2026-12-10T00:00:00Z","expires_at_utc":"2026-12-11T00:00:00Z"}
CALLER=("ops",1001)
DIGEST="a"*64
REFERENCES={"scope":holders.SCOPE,"scan_status":"observed","observed_process_count":5,
            "holder_process_count":1,"main_fd_count":2,"other_fd_count":0,
            "main_mapping_count":0,"other_mapping_count":0,"snapshot_unchanged":True}


def raw(grant=GRANT):
    return json.dumps({"schema_version":1,"grant":grant}).encode()


def report():
    return {"schema_version":1,"helper_version":helper.VERSION,"operation":"log-reopen-check",
            "changed":False,"apply_enabled":False,"approval_granted":False,
            "caller_identity_verified":True,"verification_passed":None,"status":"observed",
            "caller_account":"ops","helper_sha256":hashlib.sha256(bundle.build()).hexdigest(),
            "exit_code":0,"data":{**CONSTRAINTS,"target_policy_sha256":DIGEST,
            "target_policy_current":True,"fixture_files_match":True,
            "manager_configuration_verified":False,"all_holders_verified":False,
            "observation":REPORT,"holder_observation":REFERENCES.copy()}}


class HelperTests(unittest.TestCase):
    def test_exact_target_policy(self):
        self.assertEqual(helper.parse_policy(raw(),NOW),GRANT)
        for changes in ({"account":"root"},{"account":"sasd-log-lab"},{"uid":True},
                        {"unit":"ssh.service"},{"action":"restart"},{"minimum_allocated_bytes":0},
                        {"expires_at_utc":"2026-12-10T11:00:00Z"},{"approval_ref":"bad ref"},
                        {"path":"/var/log/auth.log"}):
            with self.subTest(changes=changes),self.assertRaises(trust.Blocked):
                helper.parse_policy(raw({**GRANT,**changes}),NOW)
        with self.assertRaises(trust.Blocked):
            helper.parse_policy(raw(None),NOW)

    def test_caller_and_local_account(self):
        accounts=b"ops:x:1001:1001::/home/ops:/bin/sh\nsasd-log-lab:x:1002:1002::/nonexistent:/usr/sbin/nologin\n"
        with patch.object(trust,"read_trusted",side_effect=[raw(),accounts]):
            self.assertEqual(helper.load_policy(CALLER,NOW)[0],GRANT)
        with patch.object(trust,"read_trusted",side_effect=[raw(),accounts]):
            with self.assertRaises(trust.Blocked):
                helper.load_policy(("other",1001),NOW)

    def test_revalidate_policy_and_fixture_around_observation(self):
        snapshot=(GRANT,DIGEST)
        with patch.object(helper,"load_policy",return_value=snapshot) as policy, \
             patch.object(helper,"fixture_matches") as fixture, \
             patch.object(holders,"observe",return_value=(REPORT,REFERENCES)) as observe:
            result=helper.check(CALLER,now=lambda:NOW)
        self.assertEqual(policy.call_count,2)
        self.assertEqual(fixture.call_count,2)
        observe.assert_called_once()
        self.assertFalse(result["all_holders_verified"])
        with patch.object(helper,"load_policy",side_effect=[snapshot,(GRANT,"b"*64)]), \
             patch.object(helper,"fixture_matches"),patch.object(holders,"observe",return_value=(REPORT,REFERENCES)):
            with self.assertRaises(trust.Blocked):
                helper.check(CALLER,now=lambda:NOW)

    def test_fixture_exact_bytes(self):
        lab=ROOT/"lab"/"h15"
        self.assertEqual((lab/"sasd-log-reopen-lab.service").read_bytes(),helper.UNIT_BYTES)
        self.assertEqual((lab/"log-reopen-lab.py").read_bytes(),helper.PROGRAM_BYTES)
        compile(helper.PROGRAM_BYTES,helper.PROGRAM_PATH,"exec")
        with patch.object(trust,"read_trusted",side_effect=[helper.UNIT_BYTES,helper.PROGRAM_BYTES]):
            helper.fixture_matches()
        with patch.object(trust,"read_trusted",side_effect=[helper.UNIT_BYTES+b"#changed",helper.PROGRAM_BYTES]):
            with self.assertRaises(trust.Blocked):
                helper.fixture_matches()

    def test_reproducible_bundle_and_reject_apply(self):
        data=bundle.build()
        self.assertEqual(data,bundle.build())
        self.assertTrue(data.startswith(b"#!/usr/bin/python3 -IS\n"))
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertEqual(set(archive.namelist()),{"__main__.py",*("sasd_admin/"+m for m in bundle.MODULES)})
        with tempfile.TemporaryDirectory() as work:
            app=Path(work)/"helper"
            app.write_bytes(data)
            for args in (["--apply"],["--check-delegated","--apply"],[]):
                result=subprocess.run([sys.executable,"-IS",str(app),*args],capture_output=True,timeout=10)
                self.assertEqual(result.returncode,3)
                self.assertFalse(json.loads(result.stdout)["apply_enabled"])

    def test_strict_delegated_report(self):
        result=privileged.interpret(json.dumps(report()),TARGET,CONSTRAINTS)
        self.assertEqual(result["data"]["decision"],"candidate_only")
        self.assertTrue(result["data"]["helper_digest_matched"])
        self.assertFalse(result["data"]["approval_granted"])
        for changes in ({"caller_account":"other"},{"helper_sha256":"0"*64},{"apply_enabled":True},
                        {"exit_code":False},{"verification_passed":True}):
            with self.assertRaises(remote.RemoteError):
                privileged.interpret(json.dumps({**report(),**changes}),TARGET,CONSTRAINTS)
        for changes in ({"minimum_allocated_bytes":8192},{"all_holders_verified":True},
                        {"fixture_files_match":False},{"target_policy_current":False},
                        {"manager_configuration_verified":True},{"observation":{"observation_complete":False}}):
            r=report()
            r["data"].update(changes)
            with self.assertRaises(remote.RemoteError):
                privileged.interpret(json.dumps(r),TARGET,CONSTRAINTS)

    def test_additional_references_block_candidate(self):
        for changed in ({"holder_process_count":2,"other_fd_count":1},
                        {"holder_process_count":2,"other_mapping_count":1},
                        {"main_mapping_count":1}):
            r=report()
            r["data"]["holder_observation"].update(changed)
            value=privileged.interpret(json.dumps(r),TARGET,CONSTRAINTS)
            self.assertEqual(value["exit_code"],7)
            self.assertEqual(value["data"]["decision"],"additional_references_observed")
            self.assertFalse(value["data"]["apply_enabled"])

    def test_holder_report_cross_validation(self):
        for changed in ({"main_fd_count":1},{"holder_process_count":2},
                        {"observed_process_count":257},{"other_fd_count":True},
                        {"main_mapping_count":-1},{"snapshot_unchanged":False},
                        {"scope":"all_kernel_references"},{"extra":"private"}):
            r=report()
            r["data"]["holder_observation"].update(changed)
            with self.assertRaises(remote.RemoteError):
                privileged.interpret(json.dumps(r),TARGET,CONSTRAINTS)
        r=report()
        r["data"]["observation"]={**REPORT,"matching_descriptors":0,
            "unique_unlinked_files":0,"logical_bytes":0,"allocated_bytes":0}
        r["data"]["holder_observation"]={"scope":holders.SCOPE,"scan_status":"not_needed_no_matching_inode"}
        self.assertEqual(privileged.interpret(json.dumps(r),TARGET,CONSTRAINTS)["status"],"not_needed")

    def test_fixed_privileged_route_requires_pin(self):
        module,args=remote.operation_spec(helper.OPERATION)
        self.assertEqual(module,"ansible.builtin.command")
        self.assertEqual(args["argv"][-5:],["/usr/bin/sudo","-n","--",helper.INSTALLED,"--check-delegated"])
        with self.assertRaises(inventory.InventoryError):
            remote.operation_spec(helper.OPERATION,unit="ssh.service")
        with patch.object(remote,"executable",side_effect=AssertionError("not dispatched")):
            with self.assertRaises(inventory.InventoryError):
                remote.ansible_probe(TARGET,helper.OPERATION,30)
        with patch.object(remote,"ansible_probe",return_value={"exit_code":0,
                "data":{"rc":0,"stderr":"","stdout":json.dumps(report())}}) as call:
            self.assertTrue(privileged.run(TARGET,CONSTRAINTS,30,host_key=KEY)["data"]["privileged_check_completed"])
            call.assert_called_once_with(TARGET,helper.OPERATION,30,host_key=KEY)

    def test_manager_parser_rejects_warning_and_duplicate(self):
        values=dict(Id=probe.UNIT,LoadState="loaded",ActiveState="active",SubState="running",
                    MainPID="42",InvocationID="a"*32,NeedDaemonReload="no")
        data="\n".join(k+"="+v for k,v in values.items()).encode()
        with patch.object(probe,"manager_output",return_value=data):
            self.assertEqual(probe.manager(),(42,"a"*32))
        for bad in (data+b"\nwarning",data+b"\nMainPID=43",data.replace(b"NeedDaemonReload=no",b"NeedDaemonReload=yes")):
            with patch.object(probe,"manager_output",return_value=bad),self.assertRaises(probe.Unknown):
                probe.manager()


if __name__=="__main__":
    unittest.main()
