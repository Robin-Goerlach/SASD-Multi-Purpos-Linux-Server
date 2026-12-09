"""All diagnostic CLIs must support a local-only, non-verifying preview."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import tool_catalog, remote, inventory

# One syntactically valid fixture for every declared mandatory parameter.
# The same flag may have different meanings in different families.
VALUES = {
    "device": "/dev/nvme0", "unit": "lab.service", "name": "lab.example",
    "boot_index": "0", "package": "example", "file": "/etc/ssl/certs/test.pem",
    "minimum_days": "30", "max_hours": "24", "vm": "guest01",
    "engine": "docker", "container": "a"*64, "server": "192.0.2.53",
    "kind": "A", "port": "443", "expect_status": "200",
    "path": "/health", "expect_address": "192.0.2.1",
    "mount": "/", "min_available_bytes": "100", "binary": "nginx",
}
class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/"hosts.yml"
        self.path.write_bytes(inventory.serialize({"hosts":{"lab01":{"ansible_host":"192.0.2.1",
            "ansible_user":"ops"}},"children":{}},
            {"off01":{"variables":{"ansible_user":"ops"},"groups":[]}}))

    def call(self,builder,*args):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            rc=builder(["-i",str(self.path),*args,"--dry-run","--format","json"])
        result=json.loads(out.getvalue())
        self.assertEqual(rc,result["exit_code"])
        self.assertEqual(result["execution_mode"],"preview")
        self.assertFalse(result["probe_invoked"])
        self.assertFalse(result["changed"])
        return result

    def test_all_declared_operations(self):
        count=0
        with patch.object(remote,"run_process",side_effect=AssertionError("execution forbidden")), \
             patch("subprocess.Popen",side_effect=AssertionError("execution forbidden")), \
             patch("socket.getaddrinfo",side_effect=AssertionError("network forbidden")), \
             patch("socket.create_connection",side_effect=AssertionError("network forbidden")), \
             patch("shutil.which",side_effect=AssertionError("lookup forbidden")):
            for builder,_ in tool_catalog.BUILDERS:
                namespace,parser=builder(describe=True)
                for path,leaf in tool_catalog.leaves(parser):
                    with self.subTest(namespace=namespace,command=path):
                        args=[*path,"lab01"]
                        for parameter in tool_catalog.parameters(leaf):
                            key=parameter["name"]
                            if not parameter["required_by_parser"] or not parameter["flags"]:
                                continue
                            value=VALUES.get(key)
                            if parameter["choices"]:
                                value=parameter["choices"][0]
                            if key=="unit" and namespace=="web":
                                value="php8.2-fpm.service" if path[0]=="php-status" else "nginx.service"
                            if key=="unit" and namespace=="db":
                                value="mariadb.service"
                            if namespace=="dns" and path[0]=="reverse" and key=="name":
                                value="192.0.2.10"
                            self.assertIsNotNone(value,key)
                            args.extend([parameter["flags"][0],str(value)])
                        result=self.call(builder,*args)
                        self.assertEqual(result["exit_code"],0,result)
                        self.assertEqual(result["status"],"planned")
                        self.assertTrue(result["data"]["local_validation_passed"])
                        self.assertIsNone(result["data"]["verification_passed"])
                        count+=1
        self.assertEqual(count,201)

    def test_invalid_parameters_and_disabled_host(self):
        from sasd_admin import verifyctl, diskctl, cgroupctl, dbctl, hostctl, containerctl
        for builder,args in (
            (verifyctl.main,["https","lab01","--port","0","--path","/","--expect-status","200"]),
            (verifyctl.main,["http","lab01","--port","80","--path","/../x","--expect-status","200"]),
            (diskctl.main,["health","lab01","--device","/etc/passwd"]),
            (cgroupctl.main,["memory","lab01","--group","/../etc"]),
            (dbctl.main,["ping","lab01","--engine","mariadb","--port","65536"]),
            (containerctl.main,["status","lab01","--engine","docker","--container","short"]),
            (hostctl.main,["ping","off01"])):
            result=self.call(builder,*args)
            self.assertEqual(result["exit_code"],3,result)
            self.assertEqual(result["status"],"error")
            self.assertEqual(result["data"],{})

if __name__=="__main__":
    unittest.main()
