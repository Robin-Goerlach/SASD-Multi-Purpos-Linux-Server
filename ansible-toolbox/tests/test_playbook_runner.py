"""Fail-closed native diagnostic runner; all live tests use local fixtures."""
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import inventory, playbook_catalog, playbook_runner as runner, playbookctl, remote
from sasd_admin.playbook_review import REVIEWED,TASKS

ROOT=Path(__file__).resolve().parents[1]
ID="diagnose/system/uptime"
MAINTAIN="maintain/filesystem/apt-cache-cleanup"

def evidence(expected):
    return {"plays":1,"valid":True,"hosts":["sasd_target"],
            "events":[{"task":task,"state":"ok" if index!=3 or any(required for _,required in expected)
                       else "skipped"} for index,task in enumerate(TASKS)],
            "probes":[{"label":label,"required":required,"rc":0,"stdout":"example",
                       "stderr_present":False} for label,required in expected],
            "recap":{"ok":4 if any(required for _,required in expected) else 3,
                     "changed":0,"unreachable":0,"failures":0,
                     "skipped":0 if any(required for _,required in expected) else 1,
                     "rescued":0,"ignored":0}}

class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory=Path(self.temp.name)
        self.path=self.directory/"hosts.yml"
        self.path.write_bytes(inventory.serialize({"hosts":{"lab01":{"ansible_host":"192.0.2.1",
            "ansible_user":"ops"},"outside":{"ansible_user":"ops"}},
            "children":{"sasd_targets":{"hosts":{"lab01":None}}}},
            {"off01":{"variables":{"ansible_user":"ops"},"groups":["sasd_targets"]}}))
        self.catalog,self.blobs=playbook_catalog.load(ROOT)
        self.expected=runner.approved(ID,self.blobs[ID])

    def call(self,identity,host="lab01",root=ROOT,*extra):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code=playbookctl.main(["--source-root",str(root),"run",identity,host,
                "-i",str(self.path),"--confirm-diagnostic","--format","json",*extra])
        result=json.loads(out.getvalue())
        self.assertEqual(code,result["exit_code"])
        return result

    def test_exact_reviewed_bytes(self):
        self.assertEqual(len(REVIEWED),28)
        self.assertEqual(set(REVIEWED),{row["id"] for row in self.catalog["playbooks"]
                                      if row["execution_enabled"]})
        for identity in REVIEWED:
            self.assertTrue(runner.approved(identity,self.blobs[identity]))
            with self.assertRaises(inventory.InventoryError):
                runner.approved(identity,self.blobs[identity]+b"\n")
        with self.assertRaises(inventory.InventoryError):
            runner.approved(MAINTAIN,self.blobs[MAINTAIN])

    def test_recap_and_partial(self):
        expected=self.expected
        base=evidence(expected)
        self.assertTrue(runner.interpret(base,expected,0)["data"]["diagnosis_complete"])
        report=copy.deepcopy(base)
        report["probes"][-1].update(rc=127,stdout=None)
        result=runner.interpret(report,expected,0)
        self.assertEqual(result["status"],"partial")
        self.assertEqual(result["exit_code"],7)
        self.assertFalse(result["data"]["diagnosis_complete"])
        report["probes"][-1]["rc"]=124
        self.assertEqual(runner.interpret(report,expected,0)["exit_code"],6)
        report=copy.deepcopy(base)
        report["probes"][0]["stderr_present"]=True
        self.assertEqual(runner.interpret(report,expected,0)["status"],"partial")
        for field,value in (("plays",0),("valid",False),("hosts",[]),("hosts",["other"]),
                            ("events",[]),("probes",[]),("recap",{})):
            report=copy.deepcopy(base)
            report[field]=value
            with self.assertRaises(remote.RemoteError):
                runner.interpret(report,expected,0)
        for key in ("changed","rescued","ignored","failures","skipped"):
            report=copy.deepcopy(base)
            report["recap"][key]=1
            with self.assertRaises(remote.RemoteError):
                runner.interpret(report,expected,0)
        for mutation in ({"label":"other"},{"required":False},{"rc":True},
                         {"rc":1,"stdout":None},{"stdout":"x"*65537}):
            report=copy.deepcopy(base)
            report["probes"][0].update(mutation)
            with self.assertRaises(remote.RemoteError):
                runner.interpret(report,expected,0)
        with self.assertRaises(remote.RemoteError):
            runner.interpret(base,expected,2)
        optional=[("optional",False)]
        self.assertEqual(runner.interpret(evidence(optional),optional,0)["exit_code"],0)

    def test_phase_a_optional_evidence_is_not_health_clearance(self):
        for identity in ("diagnose/packages/reboot-hints", "diagnose/hardware/raid-status"):
            with self.subTest(identity=identity):
                expected = runner.approved(identity, self.blobs[identity])
                self.assertFalse(expected[-1][1])
                report = evidence(expected)
                report["probes"][-1].update(rc=127, stdout=None)
                result = runner.interpret(report, expected, 0)
                self.assertEqual(result["status"], "partial")
                self.assertFalse(result["data"]["diagnosis_complete"])
                self.assertEqual(result["exit_code"], 7)
                report["probes"][-1]["rc"] = 124
                self.assertEqual(runner.interpret(report, expected, 0)["exit_code"], 6)

    def test_phase_a_rotation_and_capacity_evidence(self):
        for identity in ("diagnose/logging/rotation-status",
                         "diagnose/system/process-limits",
                         "diagnose/filesystem/tmp-usage"):
            with self.subTest(identity=identity):
                expected = runner.approved(identity, self.blobs[identity])
                report = evidence(expected)
                self.assertTrue(runner.interpret(report, expected, 0)["data"]["diagnosis_complete"])
                report["probes"][0]["stderr_present"] = True
                self.assertEqual(runner.interpret(report, expected, 0)["status"], "partial")
                report = evidence(expected)
                report["probes"][0].update(rc=127, stdout=None)
                if expected[0][1]:
                    # A required probe failure may never masquerade as a
                    # zero-exit, all-success Ansible recap.
                    with self.assertRaises(remote.RemoteError):
                        runner.interpret(report, expected, 0)
                    report["events"][-1]["state"] = "failed"
                    report["recap"].update(ok=3, failures=1)
                    self.assertEqual(runner.interpret(report, expected, 2)["exit_code"], 7)
                else:
                    self.assertEqual(runner.interpret(report, expected, 0)["exit_code"], 7)

    def test_unreachable_and_failed(self):
        report=evidence(self.expected)
        report["events"]=report["events"][:2]
        report["events"][1]["state"]="unreachable"
        report["probes"]=[]
        report["recap"].update(ok=1,unreachable=1)
        self.assertEqual(runner.interpret(report,self.expected,4)["exit_code"],4)
        report["events"][1]["state"]="failed"
        report["recap"].update(unreachable=0,failures=1)
        self.assertEqual(runner.interpret(report,self.expected,2)["exit_code"],7)
        with self.assertRaises(remote.RemoteError):
            runner.interpret(report,self.expected,0)

    def test_dispatch_isolated_and_denied(self):
        def fake(argv,timeout,*,cwd,env):
            self.assertEqual(argv[argv.index("-c")+1],"ssh")
            self.assertEqual(argv[argv.index("--limit")+1],"sasd_target")
            self.assertNotIn("--extra-vars",argv)
            self.assertNotIn("--become",argv)
            self.assertEqual(Path(argv[-1]).read_bytes(),self.blobs[ID])
            host=json.loads(Path(argv[argv.index("-i")+1]).read_text())[
                "all"]["children"]["sasd_targets"]["hosts"]
            self.assertEqual(set(host),{"sasd_target"})
            self.assertIs(host["sasd_target"]["ansible_become"],False)
            self.assertEqual(env["ANSIBLE_STDOUT_CALLBACK"],"sasd_playbook")
            path=Path(env["SASD_RESULT_FILE"])
            path.write_text(json.dumps(evidence(self.expected)))
            path.chmod(0o600)
            return {"rc":0,"stdout":"PRIVATE CONTROLLER","stderr":"","duration_ms":1}
        with patch.object(remote,"executable",return_value="/bin/false"), \
             patch.object(remote,"run_process",side_effect=fake) as run:
            result=self.call(ID)
            self.assertEqual(result["exit_code"],0,result)
            self.assertTrue(result["dispatch_attempted"])
            self.assertTrue(result["data"]["diagnosis_complete"])
            self.assertEqual(result["playbook_sha256"],REVIEWED[ID])
            self.assertNotIn("PRIVATE CONTROLLER",json.dumps(result))
            for identity,host in ((MAINTAIN,"lab01"),(ID,"off01"),(ID,"outside"),(ID,"*")):
                result=self.call(identity,host)
                self.assertEqual(result["exit_code"],3,result)
                self.assertFalse(result["dispatch_attempted"])
            self.assertEqual(run.call_count,1)
        with patch.object(remote,"executable",return_value="/bin/false"), \
             patch.object(remote,"run_process",return_value={"rc":0,"stdout":"PRIVATE","stderr":"","duration_ms":1}):
            result=self.call(ID)
            self.assertEqual(result["exit_code"],7)
            self.assertTrue(result["dispatch_attempted"])
            self.assertIsNone(result["changed"])
            self.assertNotIn("PRIVATE",json.dumps(result))

    @unittest.skipUnless(shutil.which("ansible-playbook"),"Ansible unavailable")
    def test_native_local_diagnostic(self):
        # The public runner never offers a local connection override.
        # Test-only substitution exercises the actual Ansible callback
        # and reviewed uptime YAML on the disposable CI runner.
        original_prepare=runner.prepare
        original_run=remote.run_process
        def local_prepare(directory,target,blob):
            source,inv,env=original_prepare(directory,target,blob)
            inv.write_text(json.dumps({"all":{"children":{"sasd_targets":{"hosts":{"sasd_target":{
                "ansible_connection":"local","ansible_python_interpreter":sys.executable,
                "ansible_become":False}}}}}}))
            return source,inv,env
        def local_run(argv,timeout,**kwargs):
            argv=list(argv)
            argv[argv.index("-c")+1]="local"
            return original_run(argv,timeout,**kwargs)
        with patch.object(runner,"prepare",side_effect=local_prepare), \
             patch.object(remote,"run_process",side_effect=local_run):
            result=self.call(ID)
        self.assertEqual(result["exit_code"],0,result)
        self.assertTrue(result["data"]["diagnosis_complete"])
        self.assertEqual(len(result["data"]["probes"]),len(self.expected))
        self.assertTrue(result["data"]["probes"][0]["stdout"])

    @unittest.skipUnless(shutil.which("ansible-playbook"),"Ansible unavailable")
    def test_callback_censors_and_rejects_wrong_host(self):
        from sasd_admin.callbacks.sasd_playbook import CallbackModule
        stats=SimpleNamespace(processed={"sasd_target":1},
                              summarize=lambda name:evidence(self.expected)["recap"])
        for host,raw in (("other",{}),("sasd_target",{"_ansible_no_log":True,"stdout":"PRIVATE"}),
                         ("sasd_target",{"censored":"PRIVATE"})):
            path=self.directory/"result.json"
            callback=CallbackModule()
            callback.v2_playbook_on_play_start(None)
            callback.v2_runner_on_ok(SimpleNamespace(_result=raw,
                _host=SimpleNamespace(get_name=lambda:host),
                _task=SimpleNamespace(get_name=lambda:TASKS[0])))
            with patch.dict(os.environ,{"SASD_RESULT_FILE":str(path)}):
                callback.v2_playbook_on_stats(stats)
            self.assertFalse(json.loads(path.read_text())["valid"])
            self.assertNotIn("PRIVATE",path.read_text())
            self.assertEqual(path.stat().st_mode & 0o777,0o600)
            path.unlink()

if __name__=="__main__":
    unittest.main()
