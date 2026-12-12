"""Web diagnostics with fixed native queries and isolated fixtures."""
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
from sasd_admin import remote, webctl, web_probes
from sasd_admin.inventory import InventoryError, serialize

def outcome(report):
    return {"status": "ok", "exit_code": 0, "data": {"stdout": json.dumps(report), "rc": 0}}

class WebTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.path = self.directory / "hosts.yml"
        self.path.write_bytes(serialize({"hosts": {"lab01": {"ansible_host": "192.0.2.1",
            "ansible_user": "ops"}}, "children": {}},
            {"off01": {"variables": {"ansible_user": "ops"}, "groups": []}}))

    def test_registry(self):
        for binary in web_probes.WEB_BINARIES:
            module, spec = remote.operation_spec("web.version", web_binary=binary)
            self.assertEqual(module, "ansible.builtin.command")
            self.assertEqual(spec["argv"][-2:], ["version", binary])
        for binary in ("sh", "/usr/bin/php", "php;id", None):
            with self.assertRaises(InventoryError):
                remote.operation_spec("web.version", web_binary=binary)
        with self.assertRaises(InventoryError):
            remote.operation_spec("web.errors", unit="*.service")
        with self.assertRaises(InventoryError):
            remote.operation_spec("cpu.load", web_binary="php")
        _, spec = remote.operation_spec("web.errors", unit="php8.2-fpm.service")
        self.assertIn("--priority=0..4", spec["argv"])

    def test_results(self):
        result = outcome({"version":"8.2.30"})
        webctl.transform("php-version", result)
        self.assertFalse(result["data"]["running_version_verified"])
        result = outcome({"unavailable":True})
        webctl.transform("version", result)
        self.assertEqual(result["exit_code"], 5)
        result = outcome({"counts":{"nginx":2}})
        webctl.transform("workers", result)
        self.assertEqual(result["data"]["visible_process_counts"]["nginx"], 2)
        for invalid in ({"version":"8.2;bad"}, {"version":"8.2","private":"x"}):
            with self.assertRaises(remote.RemoteError):
                webctl.transform("version", outcome(invalid))

    def test_cli_and_reuse(self):
        with patch.object(webctl,"ansible_probe", side_effect=lambda *a, **k: outcome({"version":"1.2.3"})) as probe:
            for args in (["-i",str(self.path),"version","lab01"],["version","lab01","-i",str(self.path)]):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    rc = webctl.main([*args,"--binary","nginx","--format","json"])
                self.assertEqual(rc,0,out.getvalue())
                self.assertEqual(json.loads(out.getvalue())["data"]["version"],"1.2.3")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(webctl.main(["version","off01","-i",str(self.path),"--binary","nginx"]),3)
            self.assertEqual(probe.call_count,2)
        with patch.object(webctl,"ansible_probe",return_value={"exit_code":0,"data":{
                "stdout":"Id=nginx.service\nLoadState=loaded\nActiveState=active\nSubState=running"}}) as probe:
            self.assertTrue(webctl.execute({},"status",30,unit="nginx.service")["data"]["active"])
            probe.assert_called_once_with({},"service.status",30,unit="nginx.service")
        with self.assertRaises(InventoryError):
            webctl.execute({},"php-status",30,unit="nginx.service")

    def test_native_helper_fake_version(self):
        executable=self.directory/"nginx"
        executable.write_text("#!"+sys.executable+"\nimport sys\nassert sys.argv[1:]==['-v']\n"
                              "print('nginx version: nginx/1.26.3',file=sys.stderr)\n"
                              "print('private raw data',file=sys.stderr)\n")
        executable.chmod(0o700)
        script=web_probes.WEB_PROBE.replace("executable = shutil.which(binary)",
                                            "executable = "+repr(str(executable)))
        run=remote.run_process([sys.executable,"-I","-c",script,"version","nginx"],5)
        self.assertEqual(run["rc"],0,run)
        self.assertEqual(json.loads(run["stdout"]),{"version":"1.26.3"})

    @unittest.skipUnless(shutil.which("ansible"),"Ansible unavailable")
    def test_native_local_provider(self):
        with tempfile.TemporaryDirectory() as work:
            directory=Path(work)
            inventory,env=remote.prepare_ansible(directory,remote.select_target(self.path,"lab01"))
            inventory.write_text(json.dumps({"all":{"hosts":{"sasd_target":{
                "ansible_connection":"local","ansible_python_interpreter":sys.executable}}}}))
            module,spec=remote.operation_spec("web.provider")
            run=remote.run_process([shutil.which("ansible"),"sasd_target","-i",str(inventory),
                "-c","local","-m",module,"-a",json.dumps(spec)],30,cwd=directory,env=env)
            data=json.loads((directory/"result.json").read_text())
            self.assertEqual(run["rc"],0,run)
            result={"exit_code":0,"data":data["data"]}
            webctl.transform("provider",result)
            self.assertFalse(result["data"]["service_verified"])

if __name__ == "__main__":
    unittest.main()
