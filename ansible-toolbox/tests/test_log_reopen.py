"""H15 fixed log observation fixtures, no real host or signal."""
import json
from pathlib import Path
import os
import stat
import tempfile
import sys
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import log_reopen as log, log_reopen_probe as probe, inventory, remote
from sasd_admin import playbook_catalog, maintenance_policy
from test_service_recovery import KEY

ROOT=Path(__file__).resolve().parents[1]
CONSTRAINTS={"unit":log.UNIT,"action":"reopen-log","minimum_allocated_bytes":4096}
TARGET={"name":"lab01","address":"192.0.2.10","user":"ops","port":22}
REPORT={"schema_version":1,"unit":log.UNIT,"observation_complete":True,
        "matching_descriptors":2,"unique_unlinked_files":1,"logical_bytes":1000000,
        "allocated_bytes":8192}


class LogTests(unittest.TestCase):
    def test_candidate_uses_allocation_not_logical_length(self):
        r=log.interpret(json.dumps(REPORT),CONSTRAINTS)
        self.assertEqual(r["data"]["decision"],"candidate_only")
        self.assertFalse(r["data"]["apply_enabled"])
        self.assertFalse(r["data"]["all_holders_verified"])
        self.assertFalse(r["data"]["reclaimable_bytes_verified"])
        r=log.interpret(json.dumps({**REPORT,"allocated_bytes":0}),CONSTRAINTS)
        self.assertEqual(r["data"]["decision"],"no_matching_allocation_observed")

    def test_unknown_not_empty(self):
        r=log.interpret(json.dumps({"schema_version":1,"unit":log.UNIT,
                                  "observation_complete":False}),CONSTRAINTS)
        self.assertEqual(r["exit_code"],7)
        self.assertEqual(r["data"]["decision"],"unknown")
        self.assertNotIn("allocated_bytes",r["data"])

    def test_invalid_evidence(self):
        for changes in ({"allocated_bytes":1},{"allocated_bytes":True},{"matching_descriptors":257},
                        {"unique_unlinked_files":3},{"logical_bytes":-1},{"unique_unlinked_files":0},
                        {"unit":"ssh.service"},{"schema_version":True},{"extra":"secret"},
                        {"observation_complete":False}):
            with self.subTest(changes=changes),self.assertRaises(remote.RemoteError):
                log.interpret(json.dumps({**REPORT,**changes}),CONSTRAINTS)
        with self.assertRaises(remote.RemoteError):
            log.interpret('{"schema_version":1,"schema_version":1}',CONSTRAINTS)

    def test_exact_constraints_and_policy(self):
        catalog,_=playbook_catalog.load(ROOT)
        row=playbook_catalog.exact(catalog,log.ID)
        grant={"host":"lab01","address":"192.0.2.10","ssh_user":"ops","ssh_port":22,
               "controller_uid":1001,"ssh_host_ed25519":KEY,"playbook_id":log.ID,
               "playbook_sha256":row["sha256"],"approval_ref":"H15-LAB",
               "not_before_utc":"2026-12-10T00:00:00Z","expires_at_utc":"2026-12-11T00:00:00Z",
               "constraints":CONSTRAINTS}
        def raw(g):
            return json.dumps({"schema_version":2,"grants":[g]}).encode()
        self.assertEqual(maintenance_policy.parse(raw(grant),catalog),[grant])
        for bad in ({"unit":"nginx.service"},{"action":"restart"},{"minimum_allocated_bytes":True},
                    {"minimum_allocated_bytes":0},{"path":"/var/log/auth.log"}):
            with self.assertRaises(inventory.InventoryError):
                maintenance_policy.parse(raw({**grant,"constraints":{**CONSTRAINTS,**bad}}),catalog)

    def test_fixed_pinned_operation(self):
        module,args=remote.operation_spec(log.OPERATION)
        self.assertEqual(module,"ansible.builtin.command")
        self.assertIn("-IS",args["argv"])
        with self.assertRaises(inventory.InventoryError):
            remote.operation_spec(log.OPERATION,unit="ssh.service")
        with patch.object(remote,"executable",side_effect=AssertionError("not dispatched")):
            with self.assertRaises(inventory.InventoryError):
                remote.ansible_probe(TARGET,log.OPERATION,30)
        with patch.object(remote,"ansible_probe",return_value={"exit_code":0,
                "data":{"rc":0,"stderr":"","stdout":json.dumps(REPORT)}}) as call:
            self.assertEqual(log.run(TARGET,CONSTRAINTS,30,host_key=KEY)["exit_code"],0)
            call.assert_called_once_with(TARGET,log.OPERATION,30,host_key=KEY)

    def test_unlinked_sparse_file_metadata(self):
        # Actual temporary file, not a system log. Never truncate a real log.
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/"fixture"
            with path.open("wb") as stream:
                stream.seek(1024*1024)
                stream.write(b"x")
                stream.flush()
                with self.assertRaises(probe.Unknown):
                    probe.file_identity(os.fstat(stream.fileno()))
                path.unlink()
                value=probe.file_identity(os.fstat(stream.fileno()))
                self.assertEqual(value[2],1024*1024+1)
                self.assertEqual(value[3],os.fstat(stream.fileno()).st_blocks*512)

    def test_deduplicate_and_ignore_unrelated_descriptor(self):
        class Entries:
            def __enter__(self):
                return iter([Mock(name="a",path="a"),Mock(name="b",path="b"),Mock(name="c",path="c")])
            def __exit__(self,*args):
                pass
        entries=[Mock(),Mock(),Mock()]
        for i,e in enumerate(entries):
            e.name=str(i)
            e.path=str(i)
        scan=Mock()
        scan.__enter__=Mock(return_value=iter(entries))
        scan.__exit__=Mock(return_value=False)
        # Mock stat only for the two exact matching deleted paths.
        info=Mock(st_mode=stat.S_IFREG|0o600,st_nlink=0,st_size=1000,st_blocks=8,st_ino=12,st_dev=8)
        with patch.object(probe.os,"scandir",return_value=scan), \
             patch.object(probe.os,"readlink",side_effect=lambda p:probe.LOG+" (deleted)" if p!="2" else "/private"), \
             patch.object(probe.os,"stat",return_value=info) as st:
            files,count=probe.scan(42,8)
        self.assertEqual(count,2)
        self.assertEqual(len(files),1)
        self.assertEqual(st.call_count,4)

    def test_changed_process_or_file_snapshot_rejected(self):
        ns=Mock(st_dev=1,st_ino=2)
        root=Mock(st_dev=8)
        with patch.object(probe,"manager",side_effect=[(42,"a"*32),(42,"b"*32)]), \
             patch.object(probe,"starttime",return_value=123), \
             patch.object(probe.os,"stat",side_effect=lambda p:root if p=="/" else ns), \
             patch.object(probe,"scan",return_value=({},0)):
            with self.assertRaises(probe.Unknown):
                probe.observe()

    def test_permission_denied_yields_unknown_report(self):
        from contextlib import redirect_stdout
        import io
        with patch.object(probe.sys,"argv",["probe"]), \
             patch.object(probe,"observe",side_effect=PermissionError("private")), \
             redirect_stdout(io.StringIO()) as output:
            self.assertEqual(probe.main(),0)
        self.assertFalse(json.loads(output.getvalue())["observation_complete"])
        self.assertNotIn("private",output.getvalue())


if __name__=="__main__":
    unittest.main()
