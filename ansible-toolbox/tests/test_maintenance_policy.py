"""Pure policy and local CLI tests; no target or privileged file writes."""
import base64
import contextlib
import copy
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import maintenance_policy as policy, inventory, playbook_catalog, playbookctl, remote

from sasd_admin import host_pin
KEY=base64.b64encode(host_pin.WIRE_PREFIX+b"x"*32).decode("ascii")

ROOT=Path(__file__).resolve().parents[1]
ID="maintain/filesystem/apt-cache-cleanup"
NOW=datetime(2026,12,10,12,tzinfo=timezone.utc)

class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.catalog,_=playbook_catalog.load(ROOT)
        self.row=playbook_catalog.exact(self.catalog,ID)
        self.grant={"host":"lab01","address":"192.0.2.10","ssh_user":"ops","ssh_port":22,
                    "controller_uid":1001,"ssh_host_ed25519":KEY,"playbook_id":ID,"playbook_sha256":self.row["sha256"],
                    "approval_ref":"LAB-001","not_before_utc":"2026-12-10T00:00:00Z",
                    "expires_at_utc":"2026-12-11T00:00:00Z","constraints":{
                        "mount":"/","trigger_max_available_bytes":100000000,
                        "required_min_available_bytes":200000000}}
        self.target={"name":"lab01","address":"192.0.2.10","user":"ops","port":22}
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/"hosts.yml"
        self.path.write_bytes(inventory.serialize({"hosts":{"lab01":{"ansible_host":"192.0.2.10",
            "ansible_user":"ops"},"outside":{"ansible_user":"ops"}},
            "children":{"sasd_targets":{"hosts":{"lab01":None}}}},{}))

    def raw(self, grants):
        return json.dumps({"schema_version":2,"grants":grants}).encode()

    def evaluate(self, grants=None, target=None, uid=1001, now=NOW, row=None):
        grants=policy.parse(self.raw([self.grant] if grants is None else grants),self.catalog)
        result=policy.evaluate(grants,"a"*64,self.target if target is None else target,
                               self.row if row is None else row,uid,now)
        for key in ("approval_granted","execution_enabled","privileges_verified","preconditions_verified"):
            self.assertIs(result[key],False)
        self.assertIsNone(result["verification_passed"])
        return result

    def test_exact_and_default_deny(self):
        self.assertTrue(self.evaluate()["policy_matched"])
        self.assertEqual(self.evaluate()["host_key_fingerprint"],host_pin.fingerprint(KEY))
        self.assertFalse(self.evaluate()["host_key_verified"])
        with self.assertRaises(inventory.InventoryError):
            policy.parse(b'{"schema_version":1,"grants":[]}',self.catalog)
        self.assertFalse(self.evaluate(grants=[])["policy_matched"])
        for key,value in (("name","other"),("address","192.0.2.11"),("user","other"),("port",2222)):
            self.assertFalse(self.evaluate(target={**self.target,key:value})["policy_matched"])
        for uid in (0,1002):
            self.assertFalse(self.evaluate(uid=uid)["policy_matched"])
        self.assertFalse(self.evaluate(now=policy.timestamp(self.grant["expires_at_utc"]))["policy_matched"])
        self.assertTrue(self.evaluate(now=policy.timestamp(self.grant["not_before_utc"]))["policy_matched"])
        self.assertFalse(self.evaluate(now=datetime(2026,12,9,tzinfo=timezone.utc))["policy_matched"])
        self.assertFalse(self.evaluate(row=playbook_catalog.exact(self.catalog,"diagnose/system/uptime"))["policy_matched"])
        self.assertEqual(self.evaluate()["constraints"],self.grant["constraints"])

    def test_invalid_grants(self):
        for key,value in (("address","lab.example"),("address","127.0.0.1"),("address","::"),
                          ("address","224.0.0.1"),("address","fe80::1%eth0"),
                          ("ssh_user","root"),("controller_uid",True),("controller_uid",0),
                          ("ssh_host_ed25519","invalid"),("ssh_port",65536),("host","*"),("playbook_sha256","0"*64),
                          ("playbook_id","maintain/unknown/unknown"),("approval_ref","ticket with spaces"),
                          ("expires_at_utc","2027-03-01T00:00:00Z"),
                          ("expires_at_utc","2026-12-09T00:00:00Z"),
                          ("not_before_utc","2026-12-10T00:00:00+00:00"),
                          ("not_before_utc","2026-02-30T00:00:00Z")):
            with self.subTest(key=key,value=value),self.assertRaises(inventory.InventoryError):
                policy.parse(self.raw([{**self.grant,key:value}]),self.catalog)
        for constraints in ({"mount":"/tmp","trigger_max_available_bytes":1,"required_min_available_bytes":2},
                            {"mount":"/","trigger_max_available_bytes":2,"required_min_available_bytes":2},
                            {"mount":"/","trigger_max_available_bytes":True,"required_min_available_bytes":2},
                            {"mount":"/","trigger_max_available_bytes":0,"required_min_available_bytes":2**64}):
            with self.assertRaises(inventory.InventoryError):
                policy.parse(self.raw([{**self.grant,"constraints":constraints}]),self.catalog)
        with self.assertRaises(inventory.InventoryError):
            policy.parse(self.raw([self.grant,{**self.grant,"approval_ref":"LAB-002"}]),self.catalog)
        with self.assertRaises(inventory.InventoryError):
            policy.parse(b'{"schema_version":2,"grants":[],"grants":[]}',self.catalog)
        with self.assertRaises(inventory.InventoryError):
            policy.parse(self.raw([self.grant]*257),self.catalog)
        with self.assertRaises(inventory.InventoryError):
            policy.parse(self.raw([{**self.grant,"apply":True}]),self.catalog)
        self.assertEqual(policy.parse((ROOT/"examples/maintenance-policy.example.json").read_bytes(),self.catalog),[])

    def test_trust_modes(self):
        def info(mode,uid=0,nlink=1):
            return SimpleNamespace(st_mode=mode,st_uid=uid,st_nlink=nlink)
        self.assertTrue(policy.trusted_directory(info(stat.S_IFDIR|0o755)))
        self.assertFalse(policy.trusted_directory(info(stat.S_IFDIR|0o775)))
        self.assertFalse(policy.trusted_directory(info(stat.S_IFDIR|0o755,1001)))
        self.assertFalse(policy.trusted_directory(info(stat.S_IFLNK|0o777)))
        for mode in (0o600,0o640,0o644):
            self.assertTrue(policy.trusted_file(info(stat.S_IFREG|mode)))
        for mode in (0o666,0o664,0o400,0o4755):
            self.assertFalse(policy.trusted_file(info(stat.S_IFREG|mode)))
        self.assertFalse(policy.trusted_file(info(stat.S_IFREG|0o644,1001)))
        self.assertFalse(policy.trusted_file(info(stat.S_IFREG|0o644,nlink=2)))
        self.assertFalse(policy.trusted_file(info(stat.S_IFIFO|0o600)))

    def test_fixed_path_reader(self):
        # Use real openat/fstat in a temporary tree; only the trusted-root
        # directory/mode predicates are substituted for the fixture.
        path=Path(self.temp.name)/"policy.json"
        path.write_bytes(self.raw([]))
        with patch.object(policy,"POLICY_PATH",str(path)), \
             patch.object(policy,"trusted_directory",return_value=True), \
             patch.object(policy,"trusted_file",return_value=True):
            self.assertEqual(policy.read_policy(),self.raw([]))
            path.unlink()
            path.symlink_to(self.path)
            with self.assertRaises(OSError):
                policy.read_policy()
            path.unlink()
            path.write_bytes(b"x"*(policy.MAX_BYTES+1))
            with self.assertRaises(inventory.InventoryError):
                policy.read_policy()
        self.assertEqual(policy.POLICY_PATH,"/etc/sasd-ansible/maintenance-policy.json")

    def call(self,*args):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code=playbookctl.main(["--source-root",str(ROOT),*args,"--format","json"])
        result=json.loads(out.getvalue())
        self.assertEqual(result["exit_code"],code)
        self.assertFalse(result["dispatch_attempted"])
        self.assertFalse(result["target_contacted"])
        self.assertFalse(result["changed"])
        self.assertFalse(result["execution_enabled"])
        return result

    def test_local_cli_never_dispatches(self):
        original_evaluate=policy.evaluate
        with patch.object(policy,"read_policy",return_value=self.raw([self.grant])), \
             patch.object(policy,"evaluate",side_effect=lambda grants,digest,target,row,uid,now:
                 original_evaluate(grants,digest,target,row,1001,NOW)), \
             patch.object(remote,"run_process",side_effect=AssertionError("execution forbidden")), \
             patch("socket.getaddrinfo",side_effect=AssertionError("network forbidden")):
            result=self.call("policy-validate")
            self.assertEqual(result["data"]["grant_count"],1)
            result=self.call("policy-check",ID,"lab01","-i",str(self.path))
            self.assertEqual(result["status"],"planned")
            self.assertTrue(result["data"]["policy_matched"])
            self.assertFalse(result["data"]["approval_granted"])
            self.assertNotIn("_host_key",result["data"])
            self.assertNotIn(KEY,json.dumps(result))
            result=self.call("policy-check",ID,"outside","-i",str(self.path))
            self.assertEqual(result["exit_code"],3)
            result=self.call("run",ID,"lab01","-i",str(self.path),"--confirm-diagnostic")
            self.assertEqual(result["exit_code"],3)
        with patch.object(policy,"read_policy",side_effect=FileNotFoundError()):
            self.assertEqual(self.call("policy-check",ID,"lab01","-i",str(self.path))["exit_code"],5)
        with patch.object(policy,"read_policy",return_value=self.raw([])):
            result=self.call("policy-check",ID,"lab01","-i",str(self.path))
            self.assertEqual(result["status"],"denied")
            self.assertEqual(result["exit_code"],3)
        with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
            playbookctl.main(["policy-validate","--source-root",str(ROOT),"--policy","/tmp/evil.json"])

if __name__=="__main__":
    unittest.main()
