"""Certificate metadata, validation and disposable loopback TLS integration."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sasd_admin import certctl, remote, tls_probe
from sasd_admin.inventory import InventoryError, serialize

CERT = ("notBefore=Jan  1 00:00:00 2020 GMT\nnotAfter=Jan  1 00:00:00 2030 GMT\n"
        "subject=CN=example.test\nissuer=CN=Lab CA\nsha256 Fingerprint=" + ":".join(["AB"]*32))


class CertificateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.path = self.directory / "hosts.yml"
        self.path.write_bytes(serialize({"hosts": {"lab01": {
            "ansible_host": "192.0.2.1", "ansible_user": "ops"}}, "children": {}},
            {"off01": {"variables": {"ansible_user": "ops"}, "groups": []}}))

    def test_file_validation(self):
        for path in ("/etc/ssl/certs/lab.pem", "/etc/pki/tls/certs/lab.crt",
                     "/etc/letsencrypt/live/lab.example/cert.pem"):
            module, args = remote.operation_spec("certificate.inspect", certificate_path=path)
            self.assertEqual(module, "ansible.builtin.command")
            self.assertEqual(args["argv"][8], path)
            self.assertIn("-noout", args["argv"])
        for path in (None, "/etc/shadow", "/etc/ssl/certs/../private/key.pem",
                     "/etc/letsencrypt/live/lab/privkey.pem", "/etc/ssl/certs/privkey.pem",
                     "file:///etc/ssl/certs/test.pem", "/etc/ssl/certs/a;id.pem"):
            with self.assertRaises(InventoryError):
                remote.operation_spec("certificate.inspect", certificate_path=path)
        with self.assertRaises(InventoryError):
            remote.operation_spec("cpu.load", certificate_path="/etc/ssl/certs/lab.pem")

    def test_metadata_and_validity(self):
        data = certctl.parse_x509(CERT)
        self.assertEqual(data["sha256"], "ab"*32)
        report = certctl.validity(data["notBefore"], data["notAfter"], now=1735689600)
        self.assertTrue(report["valid_now"])
        self.assertEqual(report["validity_state"], "currently_valid")
        self.assertEqual(certctl.validity(data["notBefore"], data["notAfter"], now=0)
                         ["validity_state"], "not_yet_valid")
        self.assertEqual(certctl.validity(data["notBefore"], data["notAfter"], now=2000000000)
                         ["validity_state"], "expired")
        for bad in ("", CERT+"\nissuer=bad", CERT.replace("notBefore=", "foo="),
                    CERT.replace("AB:", "ZZ:", 1)):
            with self.assertRaises(remote.RemoteError):
                certctl.parse_x509(bad)

    def test_expiry_assertion(self):
        with patch.object(certctl.time, "time", return_value=1735689600):
            for minimum, code in ((30, 0), (3650, 7)):
                result = {"exit_code": 0, "minimum_days": minimum, "data": {"stdout": CERT}}
                certctl.transform("verify-expiry", result)
                self.assertEqual(result["exit_code"], code)
                self.assertEqual(result["data"]["verification_passed"], code == 0)
                self.assertFalse(result["data"]["trust_verified"])

    def test_cli_orders_and_target_validation(self):
        with patch.object(certctl, "ansible_probe", side_effect=lambda *a, **k: {
                "status": "ok", "exit_code": 0, "data": {"stdout": CERT}}) as probe:
            for args in (["-i", str(self.path), "inspect", "lab01"],
                         ["inspect", "lab01", "-i", str(self.path)]):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    rc = certctl.main([*args, "--file", "/etc/ssl/certs/lab.pem", "--format", "json"])
                self.assertEqual(rc, 0, out.getvalue())
                self.assertEqual(json.loads(out.getvalue())["data"]["certificate"]["sha256"], "ab"*32)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(certctl.main(["inspect", "off01", "-i", str(self.path),
                    "--file", "/etc/ssl/certs/lab.pem"]), 3)
                self.assertEqual(certctl.main(["inspect", "lab01", "-i", str(self.path),
                    "--file", "/etc/shadow"]), 3)
            self.assertEqual(probe.call_count, 2)

    def test_tls_fixed_endpoint(self):
        fake = {"rc": 7, "duration_ms": 1, "stdout": json.dumps({
            "status": "verification_failed", "exit_code": 7,
            "data": {"trust_and_name_verified": False}})}
        with patch.object(certctl, "run_process", return_value=fake) as run:
            result = certctl.tls_check({"address": "192.0.2.1"}, 8443, "lab.example", 10)
            self.assertEqual(result["exit_code"], 7)
            self.assertEqual(run.call_args.args[0][-3:], ["192.0.2.1", "8443", "lab.example"])
            for name in ("*.example", "https://example", "-x", "a..b"):
                with self.assertRaises(InventoryError):
                    certctl.tls_check({"address": "192.0.2.1"}, 443, name, 10)
            self.assertEqual(run.call_count, 1)


    def test_expected_fingerprint_cli_and_preview(self):
        data = {"trust_verified": True, "name_verified": True, "tls_version": "TLSv1.3",
                "sha256": "ab"*32, "not_before": "Jan  1 00:00:00 2020 GMT",
                "not_after": "Jan  1 00:00:00 2030 GMT", "subject": [], "issuer": []}
        native = {"rc": 0, "duration_ms": 1, "stdout": json.dumps(
            {"status": "ok", "exit_code": 0, "data": data})}
        base = ["tls", "lab01", "-i", str(self.path), "--name", "lab.example",
                "--format", "json"]
        with patch.object(certctl.time, "time", return_value=1735689600), \
             patch.object(certctl, "run_process", return_value=native) as run:
            for value, code in (("AB"*32, 0), ("cd"*32, 7)):
                with contextlib.redirect_stdout(io.StringIO()) as stdout:
                    self.assertEqual(certctl.main(base+["--expect-sha256", value]), code)
                result = json.loads(stdout.getvalue())
                self.assertEqual(result["expected_sha256"], value.lower())
                self.assertIs(result["data"]["fingerprint_matches"], code == 0)
                self.assertIs(result["data"]["verification_passed"], code == 0)
                self.assertIs(result["data"]["trust_verified"], True)
                self.assertEqual(run.call_args.args[0][-3:], ["192.0.2.1", "443", "lab.example"])
            run.reset_mock()
            for extra, code in ((["--expect-sha256", "ab"*32, "--dry-run"], 0),
                                (["--expect-sha256", "zz"*32, "--dry-run"], 3),
                                (["--expect-sha256", "ab"], 3),
                                (["--expect-sha256", "ab"*32+"\n"], 3)):
                with contextlib.redirect_stdout(io.StringIO()) as stdout:
                    self.assertEqual(certctl.main(base+extra), code)
                if code == 0:
                    self.assertFalse(json.loads(stdout.getvalue())["probe_invoked"])
            run.assert_not_called()

    def test_fingerprint_cannot_override_trust_or_malformed_evidence(self):
        target = {"address": "192.0.2.1"}
        failed = {"status": "verification_failed", "exit_code": 7,
                  "data": {"trust_and_name_verified": False, "verify_code": 20}}
        with patch.object(certctl, "run_process", return_value={
                "rc": 7, "duration_ms": 1, "stdout": json.dumps(failed)}):
            result = certctl.tls_check(target, 443, "lab.example", 10, "ab"*32)
            certctl.transform("tls", result)
            self.assertEqual(result["exit_code"], 7)
            self.assertIsNone(result["data"]["verification_passed"])
            self.assertIsNone(result["data"]["fingerprint_matches"])
        data = {"trust_verified": True, "name_verified": True, "tls_version": "TLSv1.3",
                "sha256": "ab"*32, "not_before": "Jan  1 00:00:00 2020 GMT",
                "not_after": "Jan  1 00:00:00 2030 GMT", "subject": [], "issuer": []}
        for invalid in (dict(data, trust_verified=1), dict(data, name_verified=False),
                        dict(data, sha256="bad"), {}):
            with patch.object(certctl, "run_process", return_value={
                    "rc": 0, "duration_ms": 1, "stdout": json.dumps(
                        {"status": "ok", "exit_code": 0, "data": invalid})}):
                with self.assertRaises(remote.RemoteError):
                    certctl.tls_check(target, 443, "lab.example", 10, "ab"*32)
        raw = json.dumps({"status": "ok", "exit_code": 0, "data": data})
        raw = raw.replace('"trust_verified": true', '"trust_verified": false, "trust_verified": true')
        with patch.object(certctl, "run_process", return_value={
                "rc": 0, "duration_ms": 1, "stdout": raw}):
            with self.assertRaises(remote.RemoteError):
                certctl.tls_check(target, 443, "lab.example", 10, "ab"*32)

    @unittest.skipUnless(shutil.which("openssl"), "OpenSSL unavailable")
    def test_native_certificate_and_verified_loopback(self):
        cert, key = self.directory / "cert.pem", self.directory / "key.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                        "-days", "2", "-subj", "/CN=localhost",
                        "-addext", "subjectAltName=DNS:localhost",
                        "-keyout", str(key), "-out", str(cert)], check=True,
                       capture_output=True, timeout=15)
        module, spec = remote.certificate_operation_spec("certificate.inspect", "/etc/ssl/certs/lab.pem")
        argv = spec["argv"].copy()
        argv[8] = str(cert)
        result = remote.run_process(argv, 10)
        self.assertEqual(result["rc"], 0, result)
        meta = certctl.parse_x509(result["stdout"])
        self.assertTrue(meta["sha256"])
        self.assertNotIn("PRIVATE KEY", result["stdout"])
        server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server_context.load_cert_chain(str(cert), str(key))
        trust = ssl.create_default_context(cafile=str(cert))
        for name, succeeds in (("localhost", True), ("wrong.example", False)):
            with socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                listener.listen(1)
                listener.settimeout(5)
                port = listener.getsockname()[1]
                def serve():
                    try:
                        conn, _ = listener.accept()
                        with conn:
                            conn.settimeout(5)
                            with server_context.wrap_socket(conn, server_side=True):
                                pass
                    except OSError:
                        pass
                worker = threading.Thread(target=serve, daemon=True)
                worker.start()
                try:
                    if succeeds:
                        observed = tls_probe.verified_tls("127.0.0.1", port, name, trust)
                        self.assertTrue(observed["trust_verified"])
                        self.assertEqual(observed["sha256"], meta["sha256"])
                        for expected, rc in ((meta["sha256"], 0),
                                             ("0"*64 if meta["sha256"] != "0"*64 else "1"*64, 7)):
                            result = {"exit_code": 0, "status": "ok", "data": dict(observed),
                                      "expected_sha256": expected}
                            certctl.transform("tls", result)
                            self.assertEqual(result["exit_code"], rc)
                            self.assertIs(result["data"]["verification_passed"], rc == 0)
                    else:
                        with self.assertRaises(ssl.SSLCertVerificationError):
                            tls_probe.verified_tls("127.0.0.1", port, name, trust)
                finally:
                    worker.join(6)
                    self.assertFalse(worker.is_alive())


if __name__ == "__main__":
    unittest.main()

