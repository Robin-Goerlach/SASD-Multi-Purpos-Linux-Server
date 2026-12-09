"""Catalog matches declared interfaces without executing any operation."""
import contextlib
import io
import json
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import sasdctl, tool_catalog, remote, inventory, cli_common

class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.catalog=tool_catalog.build_catalog(sasdctl.command_parser())
        self.rows={row["id"]:row for row in self.catalog["operations"]}

    def call(self,*args):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code=sasdctl.main(list(args))
        result=json.loads(out.getvalue())
        self.assertEqual(code,result["exit_code"])
        return result

    def test_exact_coverage(self):
        diagnostic=[row for row in self.rows.values() if row["kind"] in {"diagnostic","verification"}]
        self.assertEqual(len(diagnostic),201)
        self.assertEqual(len({row["tool"] for row in diagnostic}),23)
        self.assertEqual(len(self.rows),len(self.catalog["operations"]))
        self.assertTrue(all(row["host_required"] and not row["may_change_managed_state"]
                            for row in diagnostic))
        self.assertTrue(all(row["target_readiness"]=="not_checked" for row in self.rows.values()))
        project=(Path(__file__).resolve().parents[1]/"pyproject.toml").read_text()
        scripts=project.split("[project.scripts]\n")[1].split("\n[")[0]
        declared=set(re.findall(r"^([a-z0-9-]+)\s*=",scripts,re.M))
        discovered={name for tool in self.catalog["tools"] for name in [tool["name"],*tool["aliases"]]}
        self.assertEqual(declared,discovered)

    def test_declared_parameters(self):
        row=self.rows["verify.https"]
        parameters={parameter["name"]:parameter for parameter in row["parameters"]}
        self.assertTrue(parameters["port"]["required_by_parser"])
        self.assertEqual(parameters["port"]["type"],"integer")
        self.assertEqual(parameters["timeout"]["default"],30)
        self.assertEqual(row["backend"],"controller")
        self.assertEqual(self.rows["verify.dns"]["backend"],"ansible-ad-hoc")
        dns={p["name"]:p for p in self.rows["verify.dns"]["parameters"]}
        self.assertEqual(dns["expect_address"]["mode"],"append")
        self.assertEqual(dns["kind"]["choices"],["A","AAAA"])
        self.assertTrue(self.rows["inventory.group.assign"]["may_change_managed_state"])
        self.assertTrue(self.rows["inventory.restore"]["may_change_managed_state"])
        self.assertFalse(self.rows["inventory.profile.show"]["uses_inventory_options"])
        self.assertFalse(self.rows["inventory.list"]["host_required"])
        self.assertIn("backup-evidence.from-restic",self.rows)

    def test_no_execution_or_inventory_reads(self):
        with patch.object(remote,"run_process",side_effect=AssertionError("execution forbidden")), \
             patch.object(cli_common,"select_target",side_effect=AssertionError("target forbidden")), \
             patch.object(inventory,"resolve_path",side_effect=AssertionError("inventory forbidden")), \
             patch("shutil.which",side_effect=AssertionError("lookup forbidden")):
            result=self.call("catalog","--format","json")
        self.assertEqual(result["exit_code"],0)
        self.assertEqual(result["data"],self.catalog)

    def test_query_and_doctor(self):
        self.assertEqual(self.call("show","verify.https")["data"]["id"],"verify.https")
        self.assertEqual(self.call("show","verify.*")["exit_code"],3)
        self.assertEqual(self.call("--format","json","list","--tool","sasd-verifyctl")["data"]["count"],8)
        self.assertEqual(self.call("list","--tool","unknown")["exit_code"],3)
        self.assertGreater(self.call("search","thin pool")["data"]["count"],0)
        self.assertEqual(self.call("search","")["exit_code"],3)
        self.assertEqual(self.call("capabilities")["data"]["diagnostic_and_verification_count"],201)
        self.assertFalse(self.call("capabilities")["data"]["operation_dispatch"])
        with patch("shutil.which",return_value=None):
            result=self.call("doctor")
        self.assertEqual(result["exit_code"],5)
        self.assertEqual(result["data"]["target_readiness"],"not_checked")
        self.assertEqual(self.call("version")["data"]["toolbox_version"],self.catalog["toolbox_version"])

if __name__=="__main__":
    unittest.main()
