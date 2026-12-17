"""Local catalog/target validation and isolated native syntax fixtures."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import inventory, playbook_catalog, playbookctl, playbook_runner, remote

ROOT = Path(__file__).resolve().parents[1]
ID = "diagnose/filesystem/disk-usage"
MAINTAIN = "maintain/filesystem/apt-cache-cleanup"

class PlaybookTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory=Path(self.temp.name)
        self.path=self.directory/"hosts.yml"
        self.path.write_bytes(inventory.serialize({"hosts":{
            "lab01":{"ansible_host":"192.0.2.1","ansible_user":"ops"},
            "outside":{"ansible_user":"ops"},
            "root01":{"ansible_user":"root"}},
            "children":{"sasd_targets":{"hosts":{"lab01":None,"root01":None}}}},
            {"off01":{"variables":{"ansible_user":"ops"},"groups":["sasd_targets"]}}))

    def call(self,*args,root=ROOT):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code=playbookctl.main(["--source-root",str(root),*args,"--format","json"])
        result=json.loads(out.getvalue())
        self.assertEqual(code,result["exit_code"])
        self.assertFalse(result["target_contacted"])
        self.assertFalse(result["execution_enabled"])
        self.assertFalse(result["changed"])
        return result

    def test_existing_catalog(self):
        catalog,blobs=playbook_catalog.load(ROOT)
        self.assertEqual(len(blobs),43)
        rows=catalog["playbooks"]
        self.assertEqual(sum(row["kind"]=="diagnose" for row in rows),36)
        self.assertEqual(sum(row["kind"]=="maintain" for row in rows),7)
        for row in rows:
            self.assertEqual(row["sha256"],playbook_catalog.digest(blobs[row["id"]]))
            self.assertEqual(row["status"],"implemented-unverified" if row["kind"]=="diagnose" or row["id"] in {MAINTAIN, "maintain/filesystem/dnf-cache-cleanup", "maintain/filesystem/zypper-cache-cleanup", "maintain/filesystem/tmp-scratch-cleanup", "maintain/services/failed-service-recovery", "maintain/services/inactive-service-activation", "maintain/logging/deleted-open-log"} else "planned")
            self.assertEqual(row["execution_enabled"],row["kind"]=="diagnose")
        self.assertEqual(self.call("capabilities")["data"]["registered"],43)
        self.assertEqual(self.call("capabilities")["data"]["diagnostic_runnable"],36)
        self.assertEqual(self.call("capabilities")["data"]["maintenance_runnable"],0)
        self.assertEqual(len(self.call("list","--kind","maintain")["data"]["playbooks"]),7)
        self.assertEqual(self.call("show",MAINTAIN)["data"]["opt_in"],"sasd_allow_apt_cache_cleanup")
        self.assertGreater(len(self.call("search","filesystem")["data"]["playbooks"]),0)
        self.assertEqual(self.call("show","../etc/passwd")["exit_code"],3)
        self.assertEqual(self.call("show","diagnose/*")["exit_code"],3)
        self.assertEqual(self.call("search","")["exit_code"],3)

    def test_planned_maintenance_has_no_execution_tasks(self):
        catalog,blobs=playbook_catalog.load(ROOT)
        for row in catalog["playbooks"]:
            if row["kind"] != "maintain" or row["status"] != "planned":
                continue
            play=inventory.load_yaml(blobs[row["id"]])[0]
            self.assertEqual(set(play),{"name","hosts","gather_facts","any_errors_fatal","tasks"})
            self.assertIs(play["gather_facts"],False)
            self.assertEqual(len(play["tasks"]),3)
            for task,module in zip(play["tasks"],("ansible.builtin.assert","ansible.builtin.assert","ansible.builtin.debug")):
                self.assertEqual(set(task),{"name",module})
            self.assertEqual(play["tasks"][1]["ansible.builtin.assert"]["that"],["ansible_check_mode"])

    def test_all_seven_maintenance_candidates_denied_before_dispatch(self):
        catalog, blobs = playbook_catalog.load(ROOT)
        expected = {
            "maintain/filesystem/apt-cache-cleanup",
            "maintain/filesystem/dnf-cache-cleanup",
            "maintain/filesystem/zypper-cache-cleanup",
            "maintain/filesystem/tmp-scratch-cleanup",
            "maintain/services/failed-service-recovery",
            "maintain/services/inactive-service-activation",
            "maintain/logging/deleted-open-log",
        }
        self.assertEqual({row["id"] for row in catalog["playbooks"]
                          if row["kind"] == "maintain"}, expected)
        with patch.object(playbook_runner, "run",
                          side_effect=AssertionError("maintenance dispatch forbidden")), \
             patch.object(remote, "run_process",
                          side_effect=AssertionError("process forbidden")), \
             patch.object(remote, "executable",
                          side_effect=AssertionError("executable lookup forbidden")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("network forbidden")):
            for identity in sorted(expected):
                with self.subTest(identity=identity):
                    result = self.call("run", identity, "lab01", "-i", str(self.path),
                                       "--confirm-diagnostic")
                    self.assertEqual(result["exit_code"], 3)
                    self.assertFalse(result["dispatch_attempted"])
                    self.assertIn("maintenance is disabled", result["error"])
                    with self.assertRaises(inventory.InventoryError):
                        playbook_runner.approved(identity, blobs[identity])

    def test_preview_group_and_no_execution(self):
        with patch.object(remote,"run_process",side_effect=AssertionError("execution forbidden")), \
             patch("shutil.which",side_effect=AssertionError("executable lookup forbidden")), \
             patch("socket.getaddrinfo",side_effect=AssertionError("network forbidden")):
            for identity in (ID,MAINTAIN):
                result=self.call("validate",identity,"lab01","-i",str(self.path))
                self.assertEqual(result["status"],"planned")
                self.assertTrue(result["data"]["local_validation_passed"])
                self.assertFalse(result["data"]["approval_granted"])
                self.assertIsNone(result["data"]["verification_passed"])
            for name in ("outside","root01","off01","sasd_targets","unknown","*"):
                self.assertEqual(self.call("validate",ID,name,"-i",str(self.path))["exit_code"],3)
            self.assertEqual(self.call("list","-i",str(self.path))["exit_code"],3)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            playbookctl.main(["run",MAINTAIN,"lab01"])
        self.assertEqual(caught.exception.code,2)

    def fixture(self):
        source=self.directory/"checkout"
        source.mkdir()
        (source/"catalog.json").write_text(json.dumps({"schema_version":1,"playbooks":[{
            "id":ID,"path":"playbooks/"+ID+".yml","kind":"diagnose",
            "description":"fixture","status":"implemented-unverified"}]}))
        file=source/("playbooks/"+ID+".yml")
        file.parent.mkdir(parents=True)
        file.write_bytes((ROOT/("playbooks/"+ID+".yml")).read_bytes())
        return source,file

    def test_source_rejections(self):
        source,file=self.fixture()
        self.assertEqual(self.call("show",ID,root=source)["exit_code"],0)
        raw=file.read_bytes()
        file.chmod(0o666)
        self.assertEqual(self.call("show",ID,root=source)["exit_code"],3)
        file.chmod(0o600)
        file.unlink()
        file.symlink_to(ROOT/("playbooks/"+ID+".yml"))
        self.assertNotEqual(self.call("show",ID,root=source)["exit_code"],0)
        file.unlink()
        file.write_bytes(raw.replace(b"hosts: sasd_targets",b"hosts: all"))
        self.assertEqual(self.call("show",ID,root=source)["exit_code"],3)
        file.write_bytes(raw)
        catalog=source/"catalog.json"
        doc=json.loads(catalog.read_text())
        doc["playbooks"][0]["path"]="../../etc/passwd"
        catalog.write_text(json.dumps(doc))
        self.assertEqual(self.call("show",ID,root=source)["exit_code"],3)

    def test_syntax_isolated_snapshot(self):
        source,file=self.fixture()
        def fake(argv,timeout,*,cwd,env):
            self.assertEqual(argv[0],"/bin/false")
            self.assertIn("--syntax-check",argv)
            self.assertEqual(argv[argv.index("--limit")+1],"sasd_target")
            self.assertEqual(Path(argv[-1]).parent,cwd)
            self.assertEqual(Path(argv[-1]).read_bytes(),file.read_bytes())
            self.assertIn("syntax-only.invalid",Path(argv[argv.index("-i")+1]).read_text())
            self.assertNotIn(str(self.path),argv)
            self.assertEqual(env["ANSIBLE_CONFIG"],str(cwd/"ansible.cfg"))
            return {"rc":0,"stdout":"PRIVATE","stderr":"","duration_ms":1}
        with patch.object(remote,"executable",return_value="/bin/false"), \
             patch.object(remote,"run_process",side_effect=fake):
            result=self.call("syntax",ID,root=source)
            self.assertTrue(result["data"]["syntax_passed"])
            self.assertNotIn("PRIVATE",json.dumps(result))
        with patch.object(remote,"executable",return_value="/bin/false"), \
             patch.object(remote,"run_process",return_value={"rc":1,"stdout":"PRIVATE","stderr":""}):
            result=self.call("syntax",ID,root=source)
            self.assertEqual(result["exit_code"],7)
            self.assertNotIn("PRIVATE",json.dumps(result))

    @unittest.skipUnless(shutil.which("ansible-playbook"),"Ansible unavailable")
    def test_native_syntax(self):
        result=self.call("syntax",ID)
        self.assertEqual(result["exit_code"],0,result)
        self.assertTrue(result["data"]["syntax_passed"])

if __name__=="__main__":
    unittest.main()
