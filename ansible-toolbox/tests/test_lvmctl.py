"""LVM report fixtures; no real volume creation, activation or scans."""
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
from sasd_admin import lvmctl,remote
from sasd_admin.inventory import InventoryError,serialize

VG = {"vg_name":"lab","vg_size":"104857600","vg_free":"26214400","pv_count":"2",
      "lv_count":"3","vg_attr":"wz--n-"}
LV = {"vg_name":"lab","lv_name":"pool","lv_size":"52428800","lv_attr":"twi-a-tz--",
      "origin":"","pool_lv":""}
PV = {"pv_name":"/dev/md0","vg_name":"lab","pv_size":"104857600",
      "pv_free":"26214400","pv_attr":"a--"}

def report(kind,rows):
    return json.dumps({"report":[{kind:rows}]})

def outcome(raw,stderr=""):
    return {"status":"ok","exit_code":0,"data":{"stdout":raw,"stderr":stderr,"rc":0}}

class LVMTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory=Path(self.temp.name)
        self.path=self.directory/"hosts.yml"
        self.path.write_bytes(serialize({"hosts":{"lab01":{"ansible_host":"192.0.2.1",
            "ansible_user":"ops"}},"children":{}},
            {"off01":{"variables":{"ansible_user":"ops"},"groups":[]}}))

    def test_fixed_registry(self):
        for kind,binary in (("pv","pvs"),("vg","vgs"),("lv","lvs"),("usage","lvs")):
            module,spec=remote.operation_spec("lvm."+kind)
            self.assertEqual(module,"ansible.builtin.command")
            self.assertEqual(spec["argv"][5],binary)
            self.assertEqual("--readonly" in spec["argv"],kind!="usage")
            self.assertIn(",".join(remote.LVM_FIELDS[kind]),spec["argv"])
        with self.assertRaises(InventoryError):
            remote.operation_spec("lvm.pv",device="/dev/sda")

    def test_capacity_and_missing(self):
        rows=lvmctl.parse(report("vg",[VG]),"vg")
        item=lvmctl.view("capacity",rows)[0]
        self.assertEqual(item["allocated_percent"],75)
        self.assertEqual(item["allocated_bytes"],78643200)
        self.assertIsNone(lvmctl.view("free",lvmctl.parse(report("vg",[
            dict(VG,vg_free="")]),"vg"))[0]["allocated_bytes"])
        self.assertEqual(lvmctl.parse(report("pv",[PV]),"pv")[0]["pv_name"],"/dev/md0")
        self.assertEqual(lvmctl.parse(report("lv",[]),"lv"),[])

    def test_snapshots_and_thin(self):
        snapshot=dict(LV,lv_name="snap",lv_attr="Vwi-a-tz--",origin="source",pool_lv="pool")
        rows=lvmctl.parse(report("lv",[LV,snapshot]),"lv")
        self.assertEqual(lvmctl.view("thin-pools",rows)[0]["lv_name"],"pool")
        self.assertEqual(lvmctl.view("snapshots",rows)[0]["lv_name"],"snap")
        live=dict(LV,data_percent="87.25",metadata_percent="0.00")
        rows=lvmctl.parse(report("lv",[live]),"usage")
        self.assertEqual(rows[0]["data_percent"],87.25)
        self.assertEqual(rows[0]["metadata_percent"],0)

    def test_invalid_and_partial(self):
        for row in (dict(VG,vg_free="999999999"),dict(VG,vg_size="<100"),
                    dict(VG,vg_free=True),dict(VG,unknown="PRIVATE")):
            with self.assertRaises(remote.RemoteError):
                lvmctl.parse(report("vg",[row]),"vg")
        with self.assertRaises(remote.RemoteError):
            lvmctl.parse(report("vg",[VG,VG]),"vg")
        with patch.object(lvmctl,"ansible_probe",return_value=outcome(report("vg",[VG]),"PRIVATE WARNING")):
            result=lvmctl.execute({},"vg",30)
            self.assertEqual(result["exit_code"],7)
            self.assertNotIn("PRIVATE",json.dumps(result))
        with patch.object(lvmctl,"ansible_probe",return_value=outcome(report("lv",[
            dict(LV,data_percent="",metadata_percent="")]))):
            self.assertEqual(lvmctl.execute({},"usage",30)["exit_code"],5)

    def test_cli_and_disabled(self):
        with patch.object(lvmctl,"ansible_probe",side_effect=lambda *a:outcome(report("vg",[VG]))) as probe:
            for args in (["-i",str(self.path),"capacity","lab01"],["capacity","lab01","-i",str(self.path)]):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    rc=lvmctl.main([*args,"--format","json"])
                self.assertEqual(rc,0,out.getvalue())
                self.assertEqual(json.loads(out.getvalue())["data"]["records"][0]["allocated_percent"],75)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(lvmctl.main(["vg","off01","-i",str(self.path)]),3)
            self.assertEqual(probe.call_count,2)

    @unittest.skipUnless(shutil.which("ansible"),"Ansible unavailable")
    def test_native_callback_with_fake_lvm(self):
        # Substitute a disposable executable, never scan CI runner disks.
        executable=self.directory/"fake-vgs"
        executable.write_text("#!"+sys.executable+"\nimport sys\nassert '--readonly' in sys.argv\n"
                              "print("+repr(report("vg",[VG]))+")\n")
        executable.chmod(0o700)
        with tempfile.TemporaryDirectory() as work:
            directory=Path(work)
            inventory,env=remote.prepare_ansible(directory,remote.select_target(self.path,"lab01"))
            inventory.write_text(json.dumps({"all":{"hosts":{"sasd_target":{
                "ansible_connection":"local","ansible_python_interpreter":sys.executable}}}}))
            module,spec=remote.operation_spec("lvm.vg")
            spec={"argv":spec["argv"].copy()}
            spec["argv"][5]=str(executable)
            run=remote.run_process([shutil.which("ansible"),"sasd_target","-i",str(inventory),
                "-c","local","-m",module,"-a",json.dumps(spec)],30,cwd=directory,env=env)
            data=json.loads((directory/"result.json").read_text())
            self.assertEqual(run["rc"],0,run)
            self.assertEqual(lvmctl.parse(data["data"]["stdout"],"vg")[0]["vg_name"],"lab")

if __name__ == "__main__":
    unittest.main()
