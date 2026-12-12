"""Postcondition tests; loopback servers only, no production connectivity."""
import contextlib
import http.server
import io
import json
from pathlib import Path
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import verifyctl as ctl,http_probe,remote
from sasd_admin.inventory import InventoryError,serialize

DF="Filesystem 1-blocks Used Available Capacity Mounted on\n/dev/md0 1000 300 700 30% /\n"

def outcome(data,code=0):
    return {"status":"ok" if code==0 else "failed","exit_code":code,"data":data}

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(302 if self.path=="/redirect" else 200)
        if self.path=="/redirect":
            self.send_header("Location","http://127.0.0.1:1/not-followed")
        self.send_header("Set-Cookie","private-cookie")
        self.end_headers()
    def log_message(self,*args):
        pass

class VerifyTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory=Path(self.temp.name)
        self.path=self.directory/"hosts.yml"
        self.path.write_bytes(serialize({"hosts":{"lab01":{"ansible_host":"127.0.0.1",
            "ansible_user":"ops"}},"children":{}},
            {"off01":{"variables":{"ansible_user":"ops"},"groups":[]}}))

    def server(self,context=None):
        server=http.server.HTTPServer(("127.0.0.1",0),Handler)
        if context:
            server.socket=context.wrap_socket(server.socket,server_side=True)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join,5)
        self.addCleanup(server.shutdown)
        return server.server_port

    def test_native_http_and_tcp(self):
        port=self.server()
        target={"address":"127.0.0.1","port":22}
        result=ctl.http_check(target,"http",port,None,"/health",200,10)
        self.assertTrue(result["data"]["verification_passed"])
        self.assertNotIn("private-cookie",json.dumps(result))
        result=ctl.http_check(target,"http",port,None,"/redirect",200,10)
        self.assertEqual(result["exit_code"],7)
        self.assertEqual(result["data"]["http_status"],302)
        self.assertFalse(result["data"]["verification_passed"])
        result=ctl.execute(target,"tcp",10,SimpleNamespace(port=port))
        self.assertTrue(result["data"]["verification_passed"])
        for path in ("//other","/x?token=secret","/../x","/x\r\nHeader: injected","http://other/"):
            with self.assertRaises(InventoryError):
                ctl.http_check(target,"http",port,None,path,200,10)

    @unittest.skipUnless(shutil.which("openssl"),"OpenSSL unavailable")
    def test_native_https_identity(self):
        key=self.directory/"key.pem"
        cert=self.directory/"cert.pem"
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","2",
            "-subj","/CN=localhost","-addext","subjectAltName=DNS:localhost",
            "-keyout",str(key),"-out",str(cert)],check=True,
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
        server=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server.load_cert_chain(cert,key)
        port=self.server(server)
        context=ssl.create_default_context(cafile=str(cert))
        data=http_probe.observe("127.0.0.1",port,"localhost","/",True,context)
        self.assertEqual(data,{"http_status":200,"tls_verified":True})
        with self.assertRaises(ssl.SSLCertVerificationError):
            http_probe.observe("127.0.0.1",port,"wrong.example","/",True,context)
        result=ctl.http_check({"address":"127.0.0.1"},"https",port,"localhost","/",200,10)
        self.assertEqual(result["exit_code"],7)
        self.assertFalse(result["data"]["verification_passed"])
        insecure=ssl._create_unverified_context()
        with self.assertRaises(ValueError):
            http_probe.observe("127.0.0.1",port,"localhost","/",True,insecure)

    def test_dns_exact_set(self):
        expected=ctl.dns_expectation("A",["192.0.2.10"])
        data={"rcode":"NOERROR","truncated":False,"answers":[
            {"name":"lab.example.","type":"A","rdata":"192.0.2.10"}]}
        self.assertTrue(ctl.dns_matches(data,"LAB.example","A",expected))
        self.assertFalse(ctl.dns_matches(data,"other.example","A",expected))
        data["answers"].append({"name":"lab.example.","type":"A","rdata":"192.0.2.11"})
        self.assertFalse(ctl.dns_matches(data,"lab.example","A",expected))
        data["rcode"]="NXDOMAIN"
        self.assertFalse(ctl.dns_matches(data,"lab.example","A",expected))
        data["truncated"]=True
        self.assertIsNone(ctl.dns_matches(data,"lab.example","A",expected))
        with self.assertRaises(InventoryError):
            ctl.dns_expectation("AAAA",["192.0.2.1"])

    def test_filesystem_and_service(self):
        self.assertEqual(ctl.filesystem_bytes(DF,"/"),700)
        for raw,mount in ((DF,"/other"),(DF+DF.splitlines()[1]+"\n","/"),("bad","/")):
            with self.assertRaises(remote.RemoteError):
                ctl.filesystem_bytes(raw,mount)
        with patch.object(ctl,"ansible_probe",side_effect=lambda *a,**k:outcome({"stdout":DF})):
            result=ctl.execute({},"filesystem",30,SimpleNamespace(mount="/",min_available_bytes=701))
            self.assertEqual(result["exit_code"],7)
            self.assertFalse(result["data"]["verification_passed"])
        with patch.object(ctl,"ansible_probe",return_value=outcome({"stdout":
                "Id=lab.service\nLoadState=loaded\nActiveState=active\nSubState=running"})) as probe:
            result=ctl.execute({},"service",30,SimpleNamespace(unit="lab.service"))
            self.assertTrue(result["data"]["verification_passed"])
            probe.assert_called_once_with({},"service.verify",30,unit="lab.service")

    def test_active_service_does_not_imply_protocol_success(self):
        port = self.server()
        target = {"address": "127.0.0.1", "port": 22}
        with patch.object(ctl, "ansible_probe", return_value=outcome({"stdout":
                "Id=lab.service\nLoadState=loaded\nActiveState=active\nSubState=running"})):
            service = ctl.execute(target, "service", 30, SimpleNamespace(unit="lab.service"))
        http = ctl.http_check(target, "http", port, None, "/redirect", 200, 10)
        self.assertEqual(service["exit_code"], 0)
        self.assertIs(service["data"]["verification_passed"], True)
        self.assertEqual(http["exit_code"], 7)
        self.assertIs(http["data"]["verification_passed"], False)
        self.assertEqual(http["data"]["http_status"], 302)

    def test_service_verification_mismatch_and_unavailable(self):
        for active in ("inactive", "failed"):
            with patch.object(ctl, "ansible_probe", return_value=outcome({"stdout":
                    f"Id=lab.service\nLoadState=loaded\nActiveState={active}\nSubState=dead"})):
                result = ctl.execute({}, "service", 30, SimpleNamespace(unit="lab.service"))
            self.assertEqual(result["exit_code"], 7)
            self.assertIs(result["data"]["verification_passed"], False)
        with patch.object(ctl, "ansible_probe", return_value=outcome({"rc": 124}, 7)):
            result = ctl.execute({}, "service", 30, SimpleNamespace(unit="lab.service"))
        self.assertEqual(result["exit_code"], 6)
        self.assertIsNone(result["data"]["verification_passed"])

    def test_database_and_certificate_reuse(self):
        with patch.object(ctl.dbctl,"execute",return_value=outcome({"observation":"server_alive"})):
            result=ctl.execute({},"database",30,SimpleNamespace(engine="mariadb",port=3306))
            self.assertTrue(result["data"]["verification_passed"])
            self.assertFalse(result["condition"]["authenticated_sql"])
        with patch.object(ctl,"ansible_probe",return_value=outcome({"stdout":
            "notBefore=Jan  1 00:00:00 2000 GMT\nnotAfter=Jan  1 00:00:00 2001 GMT\n"
            "subject=CN=test\nissuer=CN=test\nsha256 Fingerprint="+":".join(["AA"]*32)})):
            result=ctl.execute({},"certificate",30,SimpleNamespace(file="/etc/ssl/certs/test.pem",minimum_days=0))
            self.assertEqual(result["exit_code"],7)
            self.assertFalse(result["data"]["verification_passed"])
        self.assertIsNone(ctl.finish(outcome({},4),True,"target",{})["data"]["verification_passed"])

    def test_cli_orders(self):
        with patch.object(ctl,"ansible_probe",side_effect=lambda *a,**k:outcome({"stdout":DF})) as probe:
            for args in (["-i",str(self.path),"filesystem","lab01"],["filesystem","lab01","-i",str(self.path)]):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    rc=ctl.main([*args,"--mount","/","--min-available-bytes","700","--format","json"])
                self.assertEqual(rc,0,out.getvalue())
                self.assertTrue(json.loads(out.getvalue())["data"]["verification_passed"])
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(ctl.main(["filesystem","off01","-i",str(self.path),
                    "--mount","/","--min-available-bytes","700"]),3)
            self.assertEqual(probe.call_count,2)

if __name__=="__main__":
    unittest.main()
