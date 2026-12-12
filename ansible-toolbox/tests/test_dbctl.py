"""Database diagnostics: fake clients, local loopback and Ansible fixtures."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sasd_admin import remote, dbctl, db_probes
from sasd_admin.inventory import InventoryError, serialize

def outcome(report):
    return {"status": "ok", "exit_code": 0, "data": {"stdout": json.dumps(report), "rc": 0}}

class DBTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.path = self.directory / "hosts.yml"
        self.path.write_bytes(serialize({"hosts": {"lab01": {"ansible_host": "192.0.2.1",
            "ansible_user": "ops"}}, "children": {}},
            {"off01": {"variables": {"ansible_user": "ops"}, "groups": []}}))

    def test_registry(self):
        module, spec = remote.operation_spec("db.ping", db_engine="postgresql", db_port=5432)
        self.assertEqual(module, "ansible.builtin.command")
        self.assertEqual(spec["argv"][-3:], ["ping", "postgresql", "5432"])
        for engine, port in (("mysql",3306), ("postgresql",0), ("mariadb",True),
                             ("mariadb",65536), ("mariadb","3306")):
            with self.assertRaises(InventoryError):
                remote.operation_spec("db.ping", db_engine=engine, db_port=port)
        with self.assertRaises(InventoryError):
            remote.operation_spec("db.errors", unit="*.service")
        with self.assertRaises(InventoryError):
            remote.operation_spec("cpu.load", db_engine="mariadb")
        self.assertIn("--unit=postgresql@15-main.service",remote.operation_spec(
            "db.errors",unit="postgresql@15-main.service")[1]["argv"])

    def test_results(self):
        for rc, observation in enumerate(("accepting_connections","rejecting_connections","no_response","no_attempt")):
            result=outcome({"state":"observed","native_rc":rc})
            dbctl.transform("ping",result,"postgresql")
            self.assertEqual(result["data"]["observation"],observation)
            self.assertEqual(result["exit_code"],0 if rc==0 else 7)
            self.assertFalse(result["data"]["authentication_verified"])
        result=outcome({"state":"observed","native_rc":0})
        dbctl.transform("ping",result,"mariadb")
        self.assertEqual(result["data"]["observation"],"server_alive")
        for state,code in (("connected",0),("not_connected",7),("timeout",6)):
            result=outcome({"state":state})
            dbctl.transform("tcp",result,"mariadb")
            self.assertEqual(result["exit_code"],code)
        for report in ({"state":"observed","native_rc":True},{"state":"observed","native_rc":0,"secret":"x"}):
            with self.assertRaises(remote.RemoteError):
                dbctl.transform("ping",outcome(report),"mariadb")

    def test_cli_and_reuse(self):
        with patch.object(dbctl,"ansible_probe",side_effect=lambda *a, **k: outcome(
                {"state":"observed","native_rc":0})) as probe:
            for args in (["-i",str(self.path),"ping","lab01"],["ping","lab01","-i",str(self.path)]):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    rc=dbctl.main([*args,"--engine","postgresql","--port","5432","--format","json"])
                self.assertEqual(rc,0,out.getvalue())
                self.assertEqual(json.loads(out.getvalue())["endpoint"]["address"],"127.0.0.1")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(dbctl.main(["ping","off01","-i",str(self.path),
                    "--engine","postgresql","--port","5432"]),3)
            self.assertEqual(probe.call_count,2)
        with patch.object(dbctl,"ansible_probe",return_value={"exit_code":0,"data":{
                "stdout":"Id=mariadb.service\nLoadState=loaded\nActiveState=active\nSubState=running"}}) as probe:
            self.assertTrue(dbctl.execute({},"status",30,unit="mariadb.service")["data"]["active"])
            probe.assert_called_once_with({},"service.status",30,unit="mariadb.service")

    def test_fake_native_clients(self):
        executable=self.directory/"client"
        executable.write_text("#!"+sys.executable+"\nimport sys,os\n"
            "assert 'PGPASSWORD' not in os.environ and 'MYSQL_PWD' not in os.environ\n"
            "assert os.environ['PGPASSFILE']=='/dev/null'\n"
            "assert sys.argv[1]=='-q' or sys.argv[1]=='--no-defaults'\n"
            "assert not os.path.exists(os.path.join(os.environ['HOME'],'.my.cnf'))\n"
            "print('private raw data',file=sys.stderr)\n"
            "sys.exit(1 if sys.argv[1]=='-q' else 0)\n")
        executable.chmod(0o700)
        script=db_probes.DB_PROBE.replace("executable = shutil.which(binary)","executable = "+repr(str(executable)))
        for engine,port,rc in (("postgresql",5432,1),("mariadb",3306,0)):
            run=remote.run_process([sys.executable,"-I","-c",script,"ping",engine,str(port)],10)
            self.assertEqual(run["rc"],0,run)
            self.assertEqual(json.loads(run["stdout"]),{"state":"observed","native_rc":rc})
            self.assertNotIn("private",run["stderr"])

    def test_local_tcp(self):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1",0))
            listener.listen(1)
            run=remote.run_process([sys.executable,"-I","-c",db_probes.DB_PROBE,"tcp",
                                    "mariadb",str(listener.getsockname()[1])],5)
            self.assertEqual(json.loads(run["stdout"]),{"state":"connected"})

    @unittest.skipUnless(shutil.which("ansible"),"Ansible unavailable")
    def test_native_local_provider(self):
        with tempfile.TemporaryDirectory() as work:
            directory=Path(work)
            inventory,env=remote.prepare_ansible(directory,remote.select_target(self.path,"lab01"))
            inventory.write_text(json.dumps({"all":{"hosts":{"sasd_target":{
                "ansible_connection":"local","ansible_python_interpreter":sys.executable}}}}))
            module,spec=remote.operation_spec("db.provider")
            run=remote.run_process([shutil.which("ansible"),"sasd_target","-i",str(inventory),
                "-c","local","-m",module,"-a",json.dumps(spec)],30,cwd=directory,env=env)
            data=json.loads((directory/"result.json").read_text())
            self.assertEqual(run["rc"],0,run)
            result={"exit_code":0,"data":data["data"]}
            dbctl.transform("provider",result)
            self.assertFalse(result["data"]["service_verified"])

if __name__ == "__main__":
    unittest.main()
