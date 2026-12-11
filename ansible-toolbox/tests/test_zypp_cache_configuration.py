"""Static libzypp configuration evidence, no Zypper or RPM invocation."""
from contextlib import contextmanager
import os
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import rpm_cache_target as native

DEFAULT=b"# template\n[main]\nmultiversion=provides:multiversion(kernel)\n"
SYSTEM=(DEFAULT,("system",))
VENDOR=(DEFAULT,("vendor",))


class ZyppTests(unittest.TestCase):
    def test_defaults_and_independent_cache_roles(self):
        self.assertEqual(native.zypp_selected_paths(DEFAULT),
                         dict.fromkeys(native.ZYPP_FLAGS,True))
        paths=native.zypp_selected_paths(b"[main]\ncachedir=/other\npackagesdir=/var/cache/zypp/packages\n")
        self.assertFalse(paths["cachedir_standard"])
        self.assertTrue(paths["packagesdir_standard"])
        self.assertFalse(paths["metadatadir_standard"])
        self.assertFalse(paths["solvfilesdir_standard"])
        paths=native.zypp_selected_paths(b"[main]\nconfigdir=/other\n")
        for key in ("reposdir","servicesdir","varsdir","vendordir"):
            self.assertFalse(paths[key+"_standard"])
        self.assertTrue(paths["packagesdir_standard"])

    def test_reject_ambiguous_ini_and_nonliteral_paths(self):
        for raw in (b"[repo]\n",b"[main]\n[main]\n",b"[main]\n[other]\n",
                    b"[main]\npackagesdir=/x\nPackagesDir=/y\n",
                    b"[main]\ninclude=/private\n",b"[main]\npackagesdir=$HOME/cache\n",
                    b"[main]\npackagesdir=/a/../b\n",b"[main]\npackagesdir=/a//b\n",
                    b"[main]\npackagesdir=/a/\n",b"[main]\npackagesdir=/a # comment\n",
                    b"[main]\n cachedir=/a\n",b"[main]\nfoo=bar\\\n",
                    b"[main]\nfoo=\x00\n",b"x"*(native.ZYPP_CONFIG_LIMIT+1)):
            with self.subTest(raw=raw[:60]),self.assertRaises(native.Unknown):
                native.zypp_selected_paths(raw)

    def test_client_parser_does_not_evaluate_values(self):
        self.assertEqual(native.zypp_parse(b"# no active settings\n",main_only=False),{})
        values=native.zypp_parse(b"[main]\nfoo=$(command)\n[color]\nbar=yes\n",main_only=False)
        self.assertEqual(values["main"]["foo"],"$(command)")
        self.assertEqual(values["color"]["bar"],"yes")

    def observe(self,main=(SYSTEM,None),client=(None,None),layers=(None,)*4,
                marker=None,env=None,launcher=("elf",)):
        with patch.object(native,"zypp_launcher",return_value=launcher), \
             patch.object(native,"optional_trusted",side_effect=[*main,*client]) as files, \
             patch.object(native,"dropin_snapshot",side_effect=layers), \
             patch.object(native,"zypp_retention_marker",return_value=marker), \
             patch.dict(native.os.environ,env or {},clear=True), \
             patch.object(native.subprocess,"Popen",side_effect=AssertionError("not allowed")):
            result,snapshot=native.zypp_configuration(8,10,lambda:0)
        return result,snapshot,files.call_count

    def test_single_system_or_vendor_file_only(self):
        for main,source in (((SYSTEM,None),"system"),((None,VENDOR),"vendor")):
            result,snapshot,count=self.observe(main=main)
            self.assertEqual(result["state"],"observed")
            self.assertEqual(result["main_source"],source)
            self.assertTrue(all(result[k] for k in native.ZYPP_FLAGS))
            self.assertFalse(result["native_version_verified"])
            self.assertEqual(count,4)
            self.assertIsNotNone(snapshot)
        for kwargs in ({"main":(SYSTEM,VENDOR)},{"main":(None,None)},
                       {"client":(SYSTEM,VENDOR)},
                       {"layers":(("dir",(("override.conf",("fingerprint",)),)),None,None,None)}):
            result,snapshot,_=self.observe(**kwargs)
            self.assertEqual(result,{"state":"unreviewed_layers"})
            self.assertIsNotNone(snapshot)

    def test_client_environment_and_retention_marker(self):
        result,_,_=self.observe(client=((b"[main]\nfoo=yes\n",("client",)),None),
                                 env={"ZYPP_CONF":"/secret"},marker=("marker",))
        self.assertTrue(result["client_settings_present"])
        self.assertTrue(result["environment_override_present"])
        self.assertTrue(result["retention_marker_present"])
        self.assertNotIn("/secret",str(result))
        result,_,_=self.observe(client=((b"# comment\n",("client",)),None))
        self.assertFalse(result["client_settings_present"])

    def test_launcher_and_unreadable_config_fail_closed(self):
        result,snapshot,count=self.observe(launcher=None)
        self.assertEqual(result,{"state":"unsupported_launcher"})
        self.assertIsNone(snapshot)
        self.assertEqual(count,0)
        with patch.object(native,"zypp_launcher",return_value=("elf",)), \
             patch.object(native,"optional_trusted",side_effect=PermissionError("secret")):
            self.assertEqual(native.zypp_configuration(8,10,lambda:0),
                             ({"state":"unavailable"},None))

    def test_dropin_inventory_bounded_and_no_follow(self):
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)
            (folder/"first.conf").write_bytes(b"not parsed")
            (folder/"second.conf").symlink_to("/nonexistent")
            @contextmanager
            def directory(path,device):
                fd=os.open(folder,os.O_RDONLY|os.O_DIRECTORY)
                try:
                    yield fd
                finally:
                    os.close(fd)
            with patch.object(native,"directory",side_effect=directory):
                snapshot=native.dropin_snapshot("/fixed",8,10,lambda:0)
                self.assertEqual([x[0] for x in snapshot[1]],["first.conf","second.conf"])
                with patch.object(native,"ZYPP_DROPIN_LIMIT",1),self.assertRaises(native.Unknown):
                    native.dropin_snapshot("/fixed",8,10,lambda:0)

    def test_configuration_brackets_cache_scan(self):
        # Only substituted target primitives, no machine contacted.
        config={"state":"observed"}
        private=("private",)
        info=Mock(st_dev=8)
        vfs=Mock(f_fsid=10,f_frsize=4096,f_blocks=100,f_bavail=10)
        @contextmanager
        def directory(path,device):
            yield 9
        raw=b"ID=opensuse-leap\nVERSION_ID=15.6\n"
        mounts=b"1 0 8:1 / / rw - ext4 /dev/test rw\n"
        counts={"package_count":0,"package_allocated_bytes":0,"unexpected_entries":0,
                "entries_examined":0}
        with patch.object(native,"read",side_effect=lambda path,limit:raw if path=="/etc/os-release" else mounts), \
             patch.object(native.os,"stat",return_value=info), \
             patch.object(native.os,"fstat",return_value=info), \
             patch.object(native,"fingerprint",return_value=("file",)), \
             patch.object(native,"directory",side_effect=directory), \
             patch.object(native.os,"statvfs",return_value=vfs), \
             patch.object(native.os,"fstatvfs",return_value=vfs), \
             patch.object(native,"scan",return_value=(counts,{})), \
             patch.object(native,"zypp_configuration",side_effect=[(config,private),(config,private)]) as cfg:
            result=native.observe("zypper",clock=lambda:0)
            self.assertEqual(result["zypper_configuration"],config)
            self.assertEqual(cfg.call_count,2)
            cfg.side_effect=[(config,private),(config,("changed",))]
            with self.assertRaises(native.Unknown):
                native.observe("zypper",clock=lambda:0)


if __name__=="__main__":
    unittest.main()
