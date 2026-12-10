"""Local host-pin tests. Native OpenSSH config parsing does not connect."""
import base64
import hashlib
import json
from pathlib import Path
import shlex
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import host_pin, inventory, remote

KEY=base64.b64encode(host_pin.WIRE_PREFIX+b"x"*32).decode("ascii")
TARGET={"address":"192.0.2.10","user":"ops","port":2222}

class HostPinTests(unittest.TestCase):
    def test_strict_wire_format(self):
        self.assertEqual(host_pin.decode(KEY),host_pin.WIRE_PREFIX+b"x"*32)
        for key in (None,True,"",KEY+" ",KEY+"\n","ssh-ed25519 "+KEY,
                    base64.b64encode(b"x"*51).decode("ascii"),
                    base64.b64encode(host_pin.WIRE_PREFIX+b"\0"*32).decode("ascii")):
            with self.subTest(key=key),self.assertRaises(inventory.InventoryError):
                host_pin.decode(key)
        expected="SHA256:"+base64.b64encode(hashlib.sha256(host_pin.decode(KEY)).digest()).decode().rstrip("=")
        self.assertEqual(host_pin.fingerprint(KEY),expected)

    def test_private_single_key_and_no_fallback(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as work:
            folder=Path(work)
            _,env=remote.prepare_ansible(folder,TARGET,host_key=KEY)
            path=folder/"maintenance_known_hosts"
            self.assertEqual(path.read_text(),host_pin.ALIAS+" ssh-ed25519 "+KEY+"\n")
            self.assertEqual(path.stat().st_mode&0o777,0o600)
            text=Path(env["ANSIBLE_CONFIG"]).read_text()
            for item in ("StrictHostKeyChecking=yes","ControlMaster=no","ControlPath=none",
                         "HostKeyAlias="+host_pin.ALIAS,"HostKeyAlgorithms=ssh-ed25519",
                         "UserKnownHostsFile="+str(path),"GlobalKnownHostsFile=/dev/null",
                         "VerifyHostKeyDNS=no","CheckHostIP=no","KnownHostsCommand=none",
                         "ProxyCommand=none","ProxyJump=none","UpdateHostKeys=no"):
                self.assertIn(item,text)
            with self.assertRaises(FileExistsError):
                host_pin.options(folder,KEY)
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)
            remote.prepare_ansible(folder,TARGET)
            self.assertFalse((folder/"maintenance_known_hosts").exists())

    @unittest.skipUnless(shutil.which("ssh") and shutil.which("ssh-keygen"),"OpenSSH unavailable")
    def test_native_ssh_effective_configuration_and_fingerprint(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as work:
            folder=Path(work)
            keyfile=folder/"fixture"
            result=remote.run_process([shutil.which("ssh-keygen"),"-q","-t","ed25519",
                "-N","","-f",str(keyfile)],10)
            self.assertEqual(result["rc"],0)
            key=keyfile.with_suffix(".pub").read_text().split()[1]
            result=remote.run_process([shutil.which("ssh-keygen"),"-lf",str(keyfile.with_suffix(".pub"))],10)
            self.assertEqual(result["rc"],0)
            self.assertEqual(result["stdout"].split()[1],host_pin.fingerprint(key))
            _,env=remote.prepare_ansible(folder,TARGET,host_key=key)
            config=Path(env["ANSIBLE_CONFIG"]).read_text()
            args=shlex.split(next(line.split("=",1)[1].strip() for line in config.splitlines()
                                  if line.startswith("ssh_args =")))
            result=remote.run_process([shutil.which("ssh"),"-G",*args,"-p","2222","-l","ops","192.0.2.10"],10)
            self.assertEqual(result["rc"],0,result["stderr"])
            effective=dict(line.split(" ",1) for line in result["stdout"].splitlines() if " " in line)
            self.assertEqual(effective["hostkeyalias"],host_pin.ALIAS)
            self.assertEqual(effective["hostkeyalgorithms"],"ssh-ed25519")
            self.assertEqual(effective["userknownhostsfile"],str(folder/"maintenance_known_hosts"))
            self.assertEqual(effective["globalknownhostsfile"],"/dev/null")
            self.assertIn(effective["stricthostkeychecking"],{"yes","true"})
            self.assertEqual(effective["port"],"2222")
            self.assertEqual(effective["hostname"],TARGET["address"])

    def test_no_unpinned_maintenance_dispatch(self):
        with patch.object(remote,"executable",side_effect=AssertionError("must fail before execution")):
            with self.assertRaises(inventory.InventoryError):
                remote.ansible_probe(TARGET,"maintenance.apt-preflight",30)
            with self.assertRaises(inventory.InventoryError):
                remote.ansible_probe(TARGET,"ping",30,host_key=KEY)
        def fake(argv,timeout,*,cwd,env):
            self.assertEqual((cwd/"maintenance_known_hosts").read_text(),host_pin.ALIAS+" ssh-ed25519 "+KEY+"\n")
            path=Path(env["SASD_RESULT_FILE"])
            path.write_text(json.dumps({"host":"sasd_target","status":"unreachable","data":{}}))
            return {"rc":4,"stdout":"","stderr":"","duration_ms":1}
        with patch.object(remote,"executable",return_value="/bin/false"), \
             patch.object(remote,"run_process",side_effect=fake):
            result=remote.ansible_probe(TARGET,"maintenance.apt-preflight",30,host_key=KEY)
        self.assertEqual(result["exit_code"],4)

if __name__=="__main__":
    unittest.main()
