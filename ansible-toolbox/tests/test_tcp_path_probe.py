"""Independent bound TCP checks: local loopback and synthetic failures only."""
import contextlib
import io
import json
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sasd_admin import tcp_path_probe as probe, verifyctl as ctl, inventory, remote


class PathTests(unittest.TestCase):
    def test_pure_parameters_and_preview(self):
        target = {"address": "192.0.2.10"}
        self.assertIsNone(ctl.tcp_path_parameters(target, None, None))
        self.assertEqual(ctl.tcp_path_parameters(target, "192.0.2.20", "eth0"),
                         ("192.0.2.10", "192.0.2.20", "eth0"))
        self.assertEqual(probe.parameters("2001:db8::10", "2001:0db8::20", "eth0"),
                         ("2001:db8::10", "2001:db8::20", "eth0"))
        for dest, source, interface in (
            ("lab.example", "192.0.2.20", "eth0"),
            ("192.0.2.10", "lab.example", "eth0"),
            ("192.0.2.10", None, "eth0"),
            ("192.0.2.10", "192.0.2.20", None),
            ("192.0.2.10", "2001:db8::20", "eth0"),
            ("192.0.2.10", "0.0.0.0", "eth0"),
            ("224.0.0.1", "192.0.2.20", "eth0"),
            ("255.255.255.255", "192.0.2.20", "eth0"),
            ("fe80::1", "fe80::2%eth0", "eth0"),
            ("::ffff:192.0.2.10", "::ffff:192.0.2.20", "eth0"),
            ("192.0.2.10", "192.0.2.20", "../eth0"),
            ("192.0.2.10", "192.0.2.20", "a" * 16),
            ("192.0.2.10", "192.0.2.20", "eth0\n"),
        ):
            with self.subTest(dest=dest, source=source, interface=interface):
                with self.assertRaises(inventory.InventoryError):
                    ctl.tcp_path_parameters({"address": dest}, source, interface)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "hosts.yml"
            path.write_bytes(inventory.serialize({"hosts": {"lab01": {
                "ansible_host": "192.0.2.10", "ansible_user": "ops"}}, "children": {}}, {}))
            base = ["tcp", "lab01", "-i", str(path), "--port", "443",
                    "--dry-run", "--format", "json"]
            with patch.object(ctl, "run_process", side_effect=AssertionError("process forbidden")), \
                 patch.object(socket, "socket", side_effect=AssertionError("socket forbidden")):
                for extra, expected in (([], 0),
                        (["--source-address", "192.0.2.20", "--interface", "eth0"], 0),
                        (["--source-address", "192.0.2.20"], 3),
                        (["--interface", "eth0"], 3)):
                    with contextlib.redirect_stdout(io.StringIO()) as stdout:
                        self.assertEqual(ctl.main(base + extra), expected)
                    result = json.loads(stdout.getvalue())
                    self.assertFalse(result["probe_invoked"])
                    if expected == 0:
                        self.assertIsNone(result["data"]["verification_passed"])

    def test_exact_dispatch_and_failure_evidence(self):
        path = ("192.0.2.10", "192.0.2.20", "eth0")
        expected = {"source_address": path[1], "peer": path[0], "port": 443,
                    "interface": path[2], "device_bound": True}
        args = SimpleNamespace(port=443, source_address=path[1], interface=path[2])
        with patch.object(ctl, "local_probe", side_effect=AssertionError("fallback forbidden")), \
             patch.object(ctl, "run_process") as runner:
            runner.return_value = {"rc": 0, "stdout": json.dumps(expected), "stderr": "",
                                   "duration_ms": 5}
            result = ctl.execute({"address": path[0]}, "tcp", 9, args)
            self.assertIs(result["data"]["verification_passed"], True)
            self.assertEqual(result["condition"], {"tcp_connected": True,
                             "source_address": path[1], "interface": path[2], "device_bound": True})
            runner.assert_called_once_with([sys.executable, "-I", str(Path(probe.__file__)),
                                            *path, "443"], 9)
            for rc in (4, 5, 6, 7):
                runner.return_value = {"rc": rc, "stdout": "", "stderr": "", "duration_ms": 5}
                result = ctl.execute({"address": path[0]}, "tcp", 9, args)
                self.assertEqual(result["exit_code"], rc)
                self.assertIsNone(result["data"]["verification_passed"])
            for raw in (json.dumps(dict(expected, device_bound=1)),
                        json.dumps(dict(expected, interface="eth1")),
                        json.dumps(dict(expected, source_address="192.0.2.30")),
                        json.dumps(dict(expected, peer="192.0.2.11")),
                        json.dumps(dict(expected, port=443.0)),
                        json.dumps(dict(expected, extra=True)),
                        json.dumps(expected).replace('"device_bound": true',
                            '"device_bound": false, "device_bound": true'), "{}"):
                runner.return_value = {"rc": 0, "stdout": raw, "stderr": "", "duration_ms": 5}
                with self.assertRaises(remote.RemoteError):
                    ctl.execute({"address": path[0]}, "tcp", 9, args)

    @unittest.skipUnless(sys.platform.startswith("linux") and hasattr(socket, "SO_BINDTODEVICE"),
                         "Linux device binding unavailable")
    def test_native_bound_loopback_and_missing_device(self):
        # Capability check independently of our implementation. Never grant rights.
        with socket.socket() as capability:
            try:
                capability.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, b"lo\x00")
            except OSError as exc:
                self.skipTest("Existing device binding permission unavailable: " + type(exc).__name__)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(2)
            listener.settimeout(1)
            port = listener.getsockname()[1]
            args = SimpleNamespace(port=port, source_address="127.0.0.1", interface="lo")
            result = ctl.execute({"address": "127.0.0.1"}, "tcp", 10, args)
            self.assertEqual(result["exit_code"], 0, result)
            self.assertIs(result["data"]["verification_passed"], True)
            accepted, peer = listener.accept()
            accepted.close()
            self.assertEqual(peer[0], "127.0.0.1")
            args.interface = "zzsasdmissing0"
            result = ctl.execute({"address": "127.0.0.1"}, "tcp", 10, args)
            self.assertEqual(result["exit_code"], 5, result)
            self.assertIsNone(result["data"]["verification_passed"])
            with self.assertRaises(socket.timeout):
                listener.accept()

    @unittest.skipUnless(sys.platform.startswith("linux") and hasattr(socket, "SO_BINDTODEVICE"),
                         "Linux device binding unavailable")
    def test_native_bound_ipv4_reserved_non_listening_port(self):
        with socket.socket() as reserved:
            reserved.bind(("127.0.0.1", 0))
            try:
                reserved.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, b"lo\x00")
            except OSError as exc:
                self.skipTest("Existing device binding permission unavailable: " + type(exc).__name__)
            # Hold the bound port without listen(), so another ordinary
            # listener cannot take it between selection and the probe.
            args = SimpleNamespace(port=reserved.getsockname()[1],
                                   source_address="127.0.0.1", interface="lo")
            result = ctl.execute({"address": "127.0.0.1"}, "tcp", 10, args)
            self.assertEqual(result["exit_code"], 4, result)
            self.assertIsNone(result["data"]["verification_passed"])

    @unittest.skipUnless(sys.platform.startswith("linux") and hasattr(socket, "SO_BINDTODEVICE")
                         and socket.has_ipv6, "Linux IPv6 device binding unavailable")
    def test_native_bound_ipv6_success_and_refusal(self):
        # Skip only if the independent setup lacks IPv6 loopback or binding
        # permission. Fail on any unexpected result from the actual probe.
        try:
            listener = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
        except OSError as exc:
            self.skipTest("IPv6 socket unavailable: " + type(exc).__name__)
        with listener:
            try:
                listener.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, b"lo\x00")
                listener.bind(("::1", 0))
            except OSError as exc:
                self.skipTest("Existing IPv6 loopback/binding unavailable: " + type(exc).__name__)
            listener.settimeout(1)
            args = SimpleNamespace(port=listener.getsockname()[1],
                                   source_address="::1", interface="lo")
            # Test the reserved port before starting the listener.
            result = ctl.execute({"address": "::1"}, "tcp", 10, args)
            self.assertEqual(result["exit_code"], 4, result)
            self.assertIsNone(result["data"]["verification_passed"])
            listener.listen(1)
            result = ctl.execute({"address": "::1"}, "tcp", 10, args)
            self.assertEqual(result["exit_code"], 0, result)
            self.assertIs(result["data"]["verification_passed"], True)
            self.assertEqual(result["data"]["source_address"], "::1")
            self.assertEqual(result["data"]["peer"], "::1")
            self.assertEqual(result["data"]["interface"], "lo")
            self.assertIs(result["data"]["device_bound"], True)
            accepted, peer = listener.accept()
            accepted.close()
            self.assertEqual(peer[0], "::1")

    @unittest.skipUnless(hasattr(socket, "SO_BINDTODEVICE"), "Device binding constant unavailable")
    def test_denied_or_unconfirmed_binding_never_connects(self):
        with patch.object(probe.socket, "socket") as factory:
            connection = factory.return_value
            connection.__enter__.return_value = connection
            for failure in ("denied", "unconfirmed", "source"):
                with self.subTest(failure=failure):
                    connection.reset_mock(side_effect=True, return_value=True)
                    connection.getsockopt.return_value = b"eth0\x00"
                    if failure == "denied":
                        connection.setsockopt.side_effect = PermissionError()
                    elif failure == "unconfirmed":
                        connection.getsockopt.return_value = b""
                    else:
                        connection.bind.side_effect = OSError()
                    with self.assertRaises(probe.ProbeError) as raised:
                        probe.observe("192.0.2.10", "192.0.2.20", "eth0", 443)
                    self.assertEqual(raised.exception.code, 5)
                    connection.connect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
