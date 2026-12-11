"""DNF4 configuration review contracts; no native DNF installation required."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import rpm_cache_target as native
from test_rpm_cache_preflight import CONFIG

RAW=b"[main]\nkeepcache=True\ncachedir=/var/cache/dnf\nplugins=0\n"
LIBRARY={k:v for k,v in CONFIG.items() if k!="state"}
LAUNCHER=("/usr/bin/python3",("launcher","script","interpreter"))


class DnfConfigurationTests(unittest.TestCase):
    def test_restrictive_main_file_gate(self):
        self.assertTrue(native.dnf_main_profile(RAW))
        self.assertTrue(native.dnf_main_profile(b"# comment\n[main]\ngpgcheck=1\n"))
        for raw in (b"[repo]\n",b"[main]\n[repo]\n",b"[main]\n[main]\n",
                    b"[main]\ninclude=https://example.invalid/config\n",
                    b"[main]\ncachedir=/var/cache/$releasever\n",
                    b"[main]\ncachedir=/one\ncachedir=/two\n",
                    b"[main]\n cachedir=/one\n",
                    b"[main]\nkeepcache=1\\\n",
                    b"[main]\ninstallroot=/root;comment\n",
                    b"[main]\nfoo=\x00\n",b"x"*16385):
            with self.subTest(raw=raw[:60]),self.assertRaises(native.Unknown):
                native.dnf_main_profile(raw)

    def test_native_contract_and_no_cli_or_plugin_init(self):
        compile(native.DNF_CHILD,"<native-dnf-config>","exec")
        self.assertNotIn("dnf.Base(",native.DNF_CHILD)
        self.assertNotIn("init_plugins(",native.DNF_CHILD)
        self.assertNotIn("fill_sack(",native.DNF_CHILD)
        self.assertEqual(native.decode_dnf_native(json.dumps(LIBRARY).encode()),LIBRARY)
        for changes in ({"api_version":"5.2.0"},{"plugins_enabled":0},
                        {"cache_standard":"/private"},{"extra":"private"}):
            with self.assertRaises(native.Unknown):
                native.decode_dnf_native(json.dumps({**LIBRARY,**changes}).encode())
        for raw in (b"",b"x"*4097,b'{"api_version":"4.1.0","api_version":"4.1.0"}'):
            with self.assertRaises(native.Unknown):
                native.decode_dnf_native(raw)

    def test_unsupported_launcher_no_native_dispatch(self):
        with patch.object(native,"dnf_launcher",return_value=None), \
             patch.object(native,"dnf_native",side_effect=AssertionError("not reached")):
            self.assertEqual(native.dnf_configuration(8,10,lambda:0),
                             ({"state":"unsupported_launcher"},None))

    def test_native_read_bracketed_by_exact_inputs(self):
        with patch.object(native,"dnf_launcher",return_value=LAUNCHER) as launcher, \
             patch.object(native,"trusted_read",return_value=(RAW,("identity",))) as config, \
             patch.object(native,"dnf_native",return_value=LIBRARY) as read:
            observed,private=native.dnf_configuration(8,10,lambda:0)
        self.assertEqual(observed,CONFIG)
        self.assertEqual(launcher.call_count,2)
        self.assertEqual(config.call_count,2)
        self.assertEqual(private,(LAUNCHER,("identity",),RAW))
        read.assert_called_once()
        self.assertNotIn("raw",observed)

    def test_changed_main_config_or_launcher_is_unknown(self):
        for altered in ((RAW+b"# change\n",("identity",)),(RAW,("new",))):
            with patch.object(native,"dnf_launcher",return_value=LAUNCHER), \
                 patch.object(native,"trusted_read",side_effect=[(RAW,("identity",)),altered]), \
                 patch.object(native,"dnf_native",return_value=LIBRARY):
                self.assertEqual(native.dnf_configuration(8,10,lambda:0),({"state":"unavailable"},None))
        with patch.object(native,"dnf_launcher",side_effect=[LAUNCHER,None]), \
             patch.object(native,"trusted_read",return_value=(RAW,("identity",))), \
             patch.object(native,"dnf_native",return_value=LIBRARY):
            self.assertEqual(native.dnf_configuration(8,10,lambda:0),({"state":"unavailable"},None))

    def test_invalid_static_file_never_invokes_library(self):
        with patch.object(native,"dnf_launcher",return_value=LAUNCHER), \
             patch.object(native,"trusted_read",return_value=(b"[repo]\n",("identity",))), \
             patch.object(native,"dnf_native",side_effect=AssertionError("not reached")):
            self.assertEqual(native.dnf_configuration(8,10,lambda:0),({"state":"unavailable"},None))

    def test_no_root_library_execution_or_unapproved_interpreter(self):
        with patch.object(native.os,"getuid",return_value=0), \
             patch.object(native.subprocess,"Popen",side_effect=AssertionError("not reached")):
            with self.assertRaises(native.Unknown):
                native.dnf_native("/usr/bin/python3",10,lambda:0)
        with patch.object(native.subprocess,"Popen",side_effect=AssertionError("not reached")):
            with self.assertRaises(native.Unknown):
                native.dnf_native("/tmp/python",10,lambda:0)


if __name__=="__main__":
    unittest.main()
