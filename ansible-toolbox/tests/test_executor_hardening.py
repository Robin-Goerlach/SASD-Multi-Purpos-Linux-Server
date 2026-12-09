"""Controller-only adverse conditions; never contact real hosts."""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import cli_common, remote
from sasd_admin.inventory import serialize

class ExecutorTests(unittest.TestCase):
    def test_exact_capture_limit_and_both_streams(self):
        with patch.object(remote,"MAX_RESULT",4096):
            result=remote.run_process([sys.executable,"-c",
                "import os; os.write(1,b'x'*4096); os.write(2,b'y'*4096)"],5)
            self.assertEqual(len(result["stdout"]),4096)
            self.assertEqual(len(result["stderr"]),4096)
            for fd in (1,2):
                start=time.monotonic()
                with self.assertRaises(remote.RemoteError) as caught:
                    remote.run_process([sys.executable,"-c",
                        "import os,time; os.write("+str(fd)+",b'x'*4097); time.sleep(20)"],5)
                self.assertEqual(caught.exception.code,7)
                self.assertLess(time.monotonic()-start,5)

    def test_descendant_holding_pipe_cannot_extend_deadline(self):
        start=time.monotonic()
        with self.assertRaises(remote.RemoteError) as caught:
            remote.run_process([sys.executable,"-c",
                "import subprocess,sys; subprocess.Popen([sys.executable,'-c','import time; time.sleep(20)'])"],0.4)
        self.assertEqual(caught.exception.code,6)
        self.assertLess(time.monotonic()-start,3)

    def test_closed_pipes_do_not_bypass_deadline(self):
        with self.assertRaises(remote.RemoteError) as caught:
            remote.run_process([sys.executable,"-c",
                "import os,time; os.close(1); os.close(2); time.sleep(20)"],0.3)
        self.assertEqual(caught.exception.code,6)

    def test_private_configuration_and_inconsistent_success(self):
        target={"address":"192.0.2.1","user":"ops","port":22}
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)
            inv,env=remote.prepare_ansible(folder,target)
            self.assertEqual(stat.S_IMODE(inv.stat().st_mode),0o600)
            self.assertEqual(stat.S_IMODE((folder/"ansible.cfg").stat().st_mode),0o600)
            self.assertEqual(env["ANSIBLE_LOCAL_TEMP"],str(folder/"ansible-local"))
        for operation,data in (("kernel",{"rc":1}),("ping",{"ping":"bad"}),
                               ("facts",{}),("kernel",{"rc":0,"failed":True})):
            def fake(*args,**kwargs):
                Path(kwargs["env"]["SASD_RESULT_FILE"]).write_text(json.dumps(
                    {"host":"sasd_target","status":"ok","data":data}))
                return {"rc":0,"stdout":"","stderr":"","duration_ms":1}
            with patch.object(remote,"run_process",side_effect=fake), \
                 patch.object(remote,"executable",return_value="/bin/false"):
                with self.assertRaises(remote.RemoteError):
                    remote.ansible_probe(target,operation,5)

    def test_cli_parser_failure_withholds_partial_data(self):
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/"hosts.yml"
            path.write_bytes(serialize({"hosts":{"lab01":{"ansible_user":"ops"}},"children":{}},{}))
            def probe(*args):
                return {"status":"ok","exit_code":0,"data":{"stdout":"PRIVATE"}}
            def bad(*args):
                raise remote.RemoteError("Invalid native report.")
            for transform in (bad,lambda cmd,res:res["data"].update(value=float("nan"))):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    code=cli_common.run_cli("fixture","fixture",{"probe":"test"},probe,
                        ["-i",str(path),"probe","lab01","--format","json"],transform)
                result=json.loads(out.getvalue())
                self.assertEqual(code,7)
                self.assertEqual(result["data"],{})
                self.assertNotIn("PRIVATE",out.getvalue())
                self.assertIn("request_id",result)
                self.assertIn("started_at_utc",result)
                self.assertIn("finished_at_utc",result)
                self.assertGreaterEqual(result["elapsed_ms"],0)

    @unittest.skipUnless(shutil.which("ansible"),"Ansible unavailable")
    def test_callback_censors_and_uses_private_file(self):
        from sasd_admin.callbacks.sasd_result import CallbackModule
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/"result.json"
            host=SimpleNamespace(get_name=lambda:"sasd_target")
            with patch.dict(os.environ,{"SASD_RESULT_FILE":str(path)}):
                callback=CallbackModule()
                for flag in ({"_ansible_no_log":True},{"censored":"PRIVATE"}):
                    raw={"stdout":"PRIVATE","stderr":"PRIVATE","rc":0,**flag}
                    callback._emit(SimpleNamespace(_result=raw,_host=host),"ok")
                    content=path.read_text()
                    self.assertNotIn("PRIVATE",content)
                    self.assertEqual(json.loads(content)["status"],"failed")
                    self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o600)
                    path.unlink()
                callback._emit(SimpleNamespace(_result={"rc":1,"msg":"PRIVATE"},_host=host),"failed")
                self.assertNotIn("PRIVATE",path.read_text())
                path.unlink()
                with self.assertRaises(ValueError):
                    callback._emit(SimpleNamespace(_result={"stdout":"x"*(1024*1024+1)},_host=host),"ok")
                self.assertFalse(path.exists())

if __name__=="__main__":
    unittest.main()
