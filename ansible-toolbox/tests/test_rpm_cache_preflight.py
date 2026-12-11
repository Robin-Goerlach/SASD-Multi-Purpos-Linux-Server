"""Fixed DNF/Zypper observation fixtures; no package-manager invocation."""
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import rpm_cache_target as native, rpm_cache_preflight as rpm
from sasd_admin import inventory, maintenance_policy, playbook_catalog, remote
from test_log_reopen import TARGET, KEY

ROOT=Path(__file__).resolve().parents[1]
CONSTRAINTS={"mount":"/","trigger_max_available_bytes":100000,
             "required_min_available_bytes":200000}
REPORT={"schema_version":1,"provider":"dnf","state":"observed",
        "root_filesystem":"xfs","root_available_bytes":50000,
        "package_count":1,"package_allocated_bytes":8192,"unexpected_entries":0,
        "entries_examined":3,"fixed_path_observed":True,
        "effective_configuration_verified":False,"native_lock_verified":False,
        "reclaimable_bytes_verified":False}
CONFIG={"state":"observed","api_version":"4.14.0",
        "main_config_standard":True,"cache_standard":True,"system_cache_standard":True,
        "installroot_standard":True,"persistdir_standard":True,"reposdir_standard":True,
        "plugins_enabled":False,"keepcache":True,"cacheonly":False}
REPORT["dnf_configuration"]=CONFIG
ZYPP_CONFIG={"state":"observed","main_source":"system",
             **dict.fromkeys(native.ZYPP_FLAGS,True),
             "client_settings_present":False,"environment_override_present":False,
             "retention_marker_present":False,"native_version_verified":False}

def report(provider):
    value={**REPORT,"provider":provider}
    if provider=="zypper":
        value.pop("dnf_configuration")
        value["zypper_configuration"]=ZYPP_CONFIG
    return value

MOUNT=b"1 0 8:1 / / rw - ext4 /dev/test rw\n"


class TargetTests(unittest.TestCase):
    def setUp(self):
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path=Path(work.name)
        self.dev=self.path.stat().st_dev
        self.uid=self.path.stat().st_uid
        # Ownership alone is substituted for non-root CI; all other
        # directory predicates are exercised on actual temporary files.
        self.trust=patch.object(native,"trusted_dir",side_effect=lambda info,device:
            stat.S_ISDIR(info.st_mode) and info.st_uid==self.uid
            and not info.st_mode&0o022 and info.st_dev==device)
        self.trust.start()
        self.addCleanup(self.trust.stop)

    def test_release_strict_and_mount_boundary(self):
        self.assertEqual(native.release(b'ID="rocky"\nVERSION_ID="9.5"\n'),("rocky","9.5"))
        for raw in (b"ID=rocky\n",b"ID=rocky\nID=rocky\nVERSION_ID=9\n",
                    b"ID=$(command)\nVERSION_ID=9\n"):
            with self.assertRaises(native.Unknown):
                native.release(raw)
        self.assertEqual(native.mount_layout(MOUNT,"/var/cache/dnf"),("ext4",True,True))
        for path in ("/var","/var/cache/dnf","/var/cache/dnf/repo/packages"):
            extra=("2 1 8:1 / "+path+" rw - ext4 /dev/test rw\n").encode()
            self.assertEqual(native.mount_layout(MOUNT+extra,"/var/cache/dnf"),("ext4",False,True))

    def test_wrong_distribution_never_scans(self):
        with patch.object(native,"read",return_value=b'ID=debian\nVERSION_ID=12\n'), \
             patch.object(native,"directory",side_effect=AssertionError("not reached")):
            self.assertEqual(native.observe("dnf")["state"],"unsupported")
            self.assertEqual(native.observe("zypper")["state"],"unsupported")

    def scan(self,provider):
        fd=os.open(self.path,os.O_RDONLY|os.O_DIRECTORY)
        try:
            return native.scan(fd,provider,self.dev,10,lambda:0)
        finally:
            os.close(fd)

    def test_dnf_scope_excludes_metadata_and_zypper_does_not_follow_links(self):
        repo=self.path/"repo"
        (repo/"packages").mkdir(parents=True)
        (repo/"repodata").mkdir()
        (repo/"repodata"/"metadata.rpm").write_bytes(b"not in package scope")
        (repo/"packages"/"bad.tmp").write_bytes(b"x")
        (repo/"packages"/"link.rpm").symlink_to(repo/"repodata"/"metadata.rpm")
        result,_=self.scan("dnf")
        self.assertEqual(result["package_count"],0)
        self.assertEqual(result["unexpected_entries"],2)
        result,_=self.scan("zypper")
        self.assertGreaterEqual(result["unexpected_entries"],2)

    def test_actual_rpm_allocation_and_hardlink_rejection(self):
        path=self.path/"repo"/"packages"
        path.mkdir(parents=True)
        package=path/"sample.rpm"
        package.write_bytes(b"x"*8192)
        result,_=self.scan("dnf")
        if self.uid==0:
            self.assertEqual(result["package_count"],1)
            self.assertEqual(result["package_allocated_bytes"],package.stat().st_blocks*512)
        else:
            self.assertEqual(result["unexpected_entries"],1)
        os.link(package,path/"duplicate.rpm")
        result,_=self.scan("dnf")
        self.assertEqual(result["package_count"],0)
        self.assertEqual(result["unexpected_entries"],2)

    def test_entry_depth_and_time_limits(self):
        (self.path/"one").mkdir()
        (self.path/"two").mkdir()
        with patch.object(native,"MAX_ENTRIES",1),self.assertRaises(native.Unknown):
            self.scan("zypper")
        with patch.object(native,"MAX_DEPTH",0),self.assertRaises(native.Unknown):
            self.scan("zypper")
        fd=os.open(self.path,os.O_RDONLY|os.O_DIRECTORY)
        try:
            with self.assertRaises(native.Unknown):
                native.scan(fd,"dnf",self.dev,0,lambda:0)
        finally:
            os.close(fd)


class ControllerTests(unittest.TestCase):
    def test_provider_specific_strict_reports(self):
        for provider in ("dnf","zypper"):
            data=rpm.decode(json.dumps(report(provider)),provider)
            value=rpm.assess(data,CONSTRAINTS)
            self.assertEqual(value["decision"],"review_candidate_only")
            self.assertFalse(value["apply_enabled"])
            self.assertFalse(value["effective_configuration_verified"])
        for bad in ({"provider":"zypper"},{"native_lock_verified":True},
                    {"package_count":True},{"package_allocated_bytes":513},
                    {"entries_examined":0},{"path":"/private"}):
            with self.assertRaises(remote.RemoteError):
                rpm.decode(json.dumps({**REPORT,**bad}),"dnf")

    def test_dnf_configuration_blocks_unreviewed_profiles(self):
        for config in ({"state":"unavailable"},{"state":"unsupported_launcher"},
                       {**CONFIG,"plugins_enabled":True},{**CONFIG,"cache_standard":False},
                       {**CONFIG,"installroot_standard":False},{**CONFIG,"system_cache_standard":False}):
            value=rpm.assess(rpm.decode(json.dumps({**REPORT,"dnf_configuration":config}),"dnf"),
                             CONSTRAINTS)
            self.assertEqual(value["decision"],"blocked")
            self.assertFalse(value["effective_configuration_verified"])
            self.assertFalse(value["dnf_cli_effective_configuration_verified"])
        for config in ({**CONFIG,"api_version":"5.2.0"},{**CONFIG,"keepcache":1},
                       {**CONFIG,"path":"/secret"},{"state":"unavailable","path":"/secret"}):
            with self.assertRaises(remote.RemoteError):
                rpm.decode(json.dumps({**REPORT,"dnf_configuration":config}),"dnf")
        old=REPORT.copy()
        del old["dnf_configuration"]
        with self.assertRaises(remote.RemoteError):
            rpm.decode(json.dumps(old),"dnf")

    def test_zypp_layers_and_retention_block_review(self):
        for config in ({"state":"unavailable"},{"state":"unsupported_launcher"},
                       {"state":"unreviewed_layers"},
                       {**ZYPP_CONFIG,"packagesdir_standard":False},
                       {**ZYPP_CONFIG,"metadatadir_standard":False},
                       {**ZYPP_CONFIG,"client_settings_present":True},
                       {**ZYPP_CONFIG,"environment_override_present":True},
                       {**ZYPP_CONFIG,"retention_marker_present":True}):
            value=rpm.assess(rpm.decode(json.dumps({**report("zypper"),
                        "zypper_configuration":config}),"zypper"),CONSTRAINTS)
            self.assertEqual(value["decision"],"blocked")
            self.assertFalse(value["effective_configuration_verified"])
            self.assertFalse(value["zypper_native_version_verified"])
        for config in ({**ZYPP_CONFIG,"main_source":"/private"},
                       {**ZYPP_CONFIG,"native_version_verified":True},
                       {**ZYPP_CONFIG,"cachedir_standard":1},
                       {**ZYPP_CONFIG,"path":"/private"},
                       {"state":"unreviewed_layers","names":["private"]}):
            with self.assertRaises(remote.RemoteError):
                rpm.decode(json.dumps({**report("zypper"),"zypper_configuration":config}),"zypper")
        old=report("zypper")
        del old["zypper_configuration"]
        with self.assertRaises(remote.RemoteError):
            rpm.decode(json.dumps(old),"zypper")

    def test_conservative_classification(self):
        for change,decision in (({"root_filesystem":"btrfs"},"blocked"),
                ({"unexpected_entries":1},"blocked"),
                ({"root_available_bytes":100001},"not_needed"),
                ({"package_count":0,"package_allocated_bytes":0},"no_visible_allocated_packages")):
            data=rpm.decode(json.dumps({**REPORT,**change}),"dnf")
            self.assertEqual(rpm.assess(data,CONSTRAINTS)["decision"],decision)
        for state in ("unsupported","unavailable","layout_blocked"):
            data=rpm.decode(json.dumps({"schema_version":1,"provider":"dnf","state":state}),"dnf")
            self.assertEqual(rpm.assess(data,CONSTRAINTS)["decision"],"unknown")

    def test_fixed_pin_and_routes(self):
        for identity,provider in rpm.IDS.items():
            op="maintenance."+provider+"-cache-observe"
            module,args=remote.operation_spec(op)
            self.assertEqual(module,"ansible.builtin.command")
            self.assertEqual(args["argv"][-1],provider)
            self.assertIn("-IS",args["argv"])
            with self.assertRaises(inventory.InventoryError):
                remote.operation_spec(op,unit="ssh.service")
            with patch.object(remote,"executable",side_effect=AssertionError("not dispatched")):
                with self.assertRaises(inventory.InventoryError):
                    remote.ansible_probe(TARGET,op,30)
            result={"exit_code":0,"data":{"rc":0,"stderr":"",
                "stdout":json.dumps(report(provider))}}
            with patch.object(remote,"ansible_probe",return_value=result) as call:
                value=rpm.run(TARGET,identity,CONSTRAINTS,30,host_key=KEY)
                self.assertEqual(value["status"],"planned")
                call.assert_called_once_with(TARGET,op,30,host_key=KEY)

    def test_shared_policy_grants_exact_registered_provider(self):
        catalog,_=playbook_catalog.load(ROOT)
        for identity in rpm.IDS:
            row=playbook_catalog.exact(catalog,identity)
            grant={"host":"lab01","address":"192.0.2.10","ssh_user":"ops","ssh_port":22,
                   "controller_uid":1001,"ssh_host_ed25519":KEY,"playbook_id":identity,
                   "playbook_sha256":row["sha256"],"approval_ref":"RPM-LAB",
                   "not_before_utc":"2026-12-10T00:00:00Z","expires_at_utc":"2026-12-11T00:00:00Z",
                   "constraints":CONSTRAINTS}
            raw=lambda g:json.dumps({"schema_version":2,"grants":[g]}).encode()
            self.assertEqual(maintenance_policy.parse(raw(grant),catalog),[grant])
            with self.assertRaises(inventory.InventoryError):
                maintenance_policy.parse(raw({**grant,"constraints":{**CONSTRAINTS,"path":"/tmp"}}),catalog)


if __name__=="__main__":
    unittest.main()
