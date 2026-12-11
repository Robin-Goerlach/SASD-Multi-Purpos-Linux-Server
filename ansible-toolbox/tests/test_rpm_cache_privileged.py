"""Selected native lock hints and fixed check-only boundary; no host changes."""
from contextlib import contextmanager
from datetime import datetime,timezone
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import apt_target as trust, rpm_lock_evidence as locks
from sasd_admin import rpm_cache_helper as helper, rpm_cache_bundle as bundle
from sasd_admin import rpm_cache_privileged as privileged, remote,inventory
from test_rpm_cache_preflight import CONSTRAINTS
from test_log_reopen import TARGET,KEY

NOW=datetime(2026,12,11,12,tzinfo=timezone.utc)
GRANT={**CONSTRAINTS,"provider":"dnf","account":"ops","uid":1001,
       "not_before_utc":"2026-12-11T00:00:00Z","expires_at_utc":"2026-12-12T00:00:00Z"}
CALLER=("ops",1001)
DIGEST="a"*64
DEVICE=os.makedev(8,1)
ROW=(DEVICE,12,0,stat.S_IFREG|0o644,1,5,0,0)
KERNEL=b"1: FLOCK ADVISORY WRITE 42 08:01:12 0 EOF\n1: -> FLOCK ADVISORY WRITE 43 08:01:12 0 EOF\n2: POSIX ADVISORY READ 44 08:01:99 0 EOF\n"


def policy(grant=GRANT):
    return json.dumps({"schema_version":1,"grant":grant}).encode()


def hints(provider="dnf",present=0):
    return {"scope":"selected_native_markers_and_kernel_locks",
            "marker_count":len(locks.PATHS[provider]),"present_markers":present,
            "nonempty_markers":present,"matching_kernel_locks":0,"matching_kernel_waiters":0,
            "snapshot_unchanged":True,"decision":"review_required" if present else "no_selected_hint_observed",
            "native_lock_verified":False,"exclusive_access_verified":False}


def report(provider="dnf",present=0):
    return {"schema_version":1,"helper_version":helper.VERSION,"operation":"rpm-cache-lock-check",
            "changed":False,"apply_enabled":False,"approval_granted":False,"verification_passed":None,
            "caller_identity_verified":True,"caller_account":"ops","exit_code":0,
            "helper_sha256":hashlib.sha256(bundle.build()).hexdigest(),"status":"observed",
            "data":{"provider":provider,"constraints":CONSTRAINTS,"target_policy_sha256":DIGEST,
                    "target_policy_current":True,"lock_observation":hints(provider,present),
                    "effective_configuration_verified":False,"native_provider_version_verified":False,
                    "native_lock_verified":False}}


class LockTests(unittest.TestCase):
    def test_kernel_matching_and_waiters(self):
        rows=locks.proc_rows(KERNEL,{(8,1,12)})
        self.assertEqual(len(rows),2)
        self.assertEqual(sum(row[0] for row in rows),1)
        self.assertEqual(locks.proc_rows(b"",set()),())
        self.assertEqual(locks.proc_rows(KERNEL,{(8,2,12)}),())
        for raw in (b"bad\n",b"1: FLOCK ADVISORY WRITE 42 bad 0 EOF\n",
                    b"x"*(locks.MAX_PROC_BYTES+1)):
            with self.assertRaises(trust.Blocked):
                locks.proc_rows(raw,set())

    def test_double_snapshot_no_clearance(self):
        for provider in locks.PATHS:
            with patch.object(locks,"marker",return_value=None), \
                 patch.object(locks,"read_kernel",return_value=b""):
                self.assertEqual(locks.observe(provider,clock=lambda:0),hints(provider))
        with patch.object(locks,"marker",return_value=ROW), \
             patch.object(locks,"read_kernel",return_value=KERNEL):
            result=locks.observe("zypper",clock=lambda:0)
        self.assertEqual(result["matching_kernel_locks"],1)
        self.assertEqual(result["matching_kernel_waiters"],1)
        self.assertEqual(result["nonempty_markers"],1)
        self.assertEqual(result["decision"],"review_required")
        self.assertFalse(result["exclusive_access_verified"])

    def test_changed_evidence_permission_and_deadline(self):
        with patch.object(locks,"marker",side_effect=[ROW,None]), \
             patch.object(locks,"read_kernel",return_value=b""):
            with self.assertRaises(trust.Blocked):
                locks.observe("zypper",clock=lambda:0)
        with patch.object(locks,"marker",side_effect=PermissionError("private")):
            with self.assertRaises(PermissionError):
                locks.observe("zypper",clock=lambda:0)
        times=iter([0,9])
        with self.assertRaises(trust.Blocked):
            locks.observe("zypper",clock=lambda:next(times))

    def test_real_temp_marker_metadata_no_creation_or_follow(self):
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)
            @contextmanager
            def directory(path):
                fd=os.open(folder,os.O_RDONLY|os.O_DIRECTORY)
                try:
                    yield fd
                finally:
                    os.close(fd)
            with patch.object(trust,"directory_fd",side_effect=directory), \
                 patch.object(trust,"trusted",return_value=True):
                self.assertIsNone(locks.marker("/fixed","marker"))
                self.assertFalse((folder/"marker").exists())
                path=folder/"marker"
                path.write_bytes(b"synthetic")
                before=path.read_bytes()
                self.assertEqual(locks.marker("/fixed","marker")[5],len(before))
                self.assertEqual(path.read_bytes(),before)
                path.unlink()
                path.symlink_to("/nonexistent")
                with self.assertRaises(trust.Blocked):
                    locks.marker("/fixed","marker")

class HelperTests(unittest.TestCase):
    def test_policy_exact_provider_account_thresholds_and_time(self):
        self.assertEqual(helper.parse_policy(policy(),"dnf",NOW),GRANT)
        for changes in ({"provider":"zypper"},{"account":"root"},{"uid":True},{"mount":"/var"},
                        {"required_min_available_bytes":1},{"expires_at_utc":"2026-12-11T01:00:00Z"},
                        {"path":"/private"}):
            with self.assertRaises(trust.Blocked):
                helper.parse_policy(policy({**GRANT,**changes}),"dnf",NOW)
        with self.assertRaises(trust.Blocked):
            helper.parse_policy(policy(None),"dnf",NOW)

    def test_os_and_policy_bracket(self):
        with patch.object(helper,"load_policy",return_value=(GRANT,DIGEST)) as pol, \
             patch.object(helper,"release",return_value=b"release") as rel, \
             patch.object(locks,"observe",return_value=hints()):
            result=helper.check("dnf",CALLER,now=lambda:NOW)
        self.assertEqual(pol.call_count,2)
        self.assertEqual(rel.call_count,2)
        self.assertFalse(result["native_lock_verified"])
        with patch.object(helper,"load_policy",side_effect=[(GRANT,DIGEST),(GRANT,"b"*64)]), \
             patch.object(helper,"release",return_value=b"release"), \
             patch.object(locks,"observe",return_value=hints()):
            with self.assertRaises(trust.Blocked):
                helper.check("dnf",CALLER,now=lambda:NOW)

    def test_bundle_reproducible_and_apply_rejected(self):
        raw=bundle.build()
        self.assertEqual(raw,bundle.build())
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            self.assertEqual(set(archive.namelist()),{"__main__.py",*("sasd_admin/"+m for m in bundle.MODULES)})
        with tempfile.TemporaryDirectory() as work:
            app=Path(work)/"helper"
            app.write_bytes(raw)
            for args in (["--apply"],["--check-dnf","--apply"],["--check"],[]):
                result=subprocess.run([sys.executable,"-IS",str(app),*args],
                                      capture_output=True,timeout=10)
                self.assertEqual(result.returncode,3)
                self.assertFalse(json.loads(result.stdout)["apply_enabled"])

    def test_strict_controller_no_positive_lock_authorization(self):
        for provider in locks.PATHS:
            for present in (0,1):
                value=privileged.interpret(json.dumps(report(provider,present)),TARGET,provider,CONSTRAINTS)
                self.assertEqual(value["status"],"blocked")
                self.assertTrue(value["data"]["privileged_check_completed"])
                self.assertFalse(value["data"]["native_lock_verified"])
                self.assertFalse(value["data"]["approval_granted"])
        for changes in ({"native_lock_verified":True},{"exclusive_access_verified":True},
                        {"present_markers":True},{"marker_count":0},
                        {"matching_kernel_locks":1},{"decision":"free"},{"extra":"private"}):
            row=report()
            row["data"]["lock_observation"].update(changes)
            with self.assertRaises(remote.RemoteError):
                privileged.interpret(json.dumps(row),TARGET,"dnf",CONSTRAINTS)
        for changes in ({"helper_sha256":"0"*64},{"caller_account":"other"},{"apply_enabled":True}):
            with self.assertRaises(remote.RemoteError):
                privileged.interpret(json.dumps({**report(),**changes}),TARGET,"dnf",CONSTRAINTS)

    def test_fixed_routes_pin_and_no_fallback(self):
        for operation,provider in privileged.OPERATIONS.items():
            module,args=remote.operation_spec(operation)
            self.assertEqual(module,"ansible.builtin.command")
            self.assertEqual(args["argv"][-5:],["/usr/bin/sudo","-n","--",helper.INSTALLED,
                                              "--check-"+provider])
            with self.assertRaises(inventory.InventoryError):
                remote.operation_spec(operation,unit="ssh.service")
            with patch.object(remote,"executable",side_effect=AssertionError("not dispatched")):
                with self.assertRaises(inventory.InventoryError):
                    remote.ansible_probe(TARGET,operation,30)
            result={"exit_code":0,"data":{"rc":0,"stderr":"","stdout":json.dumps(report(provider))}}
            with patch.object(remote,"ansible_probe",return_value=result) as call:
                value=privileged.run(TARGET,"maintain/filesystem/"+provider+"-cache-cleanup",
                                     CONSTRAINTS,30,host_key=KEY)
                self.assertEqual(value["exit_code"],7)
                call.assert_called_once_with(TARGET,operation,30,host_key=KEY)


if __name__=="__main__":
    unittest.main()
