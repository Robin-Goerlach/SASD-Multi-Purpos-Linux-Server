"""H15 bounded inode reference evidence; only synthetic and own-temp fixtures."""
import mmap
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import log_reopen_holders as holders, log_reopen_probe as probe
from test_log_reopen import REPORT

DEV=os.makedev(8,1)
KEY=(DEV,12)
FILES={KEY:(DEV,12,1000000,8192)}
KEYS={(8,1,12)}
MAIN=42
IDENT=((MAIN,"a"*32),123,DEV,(1,2))
MAIN_REF=((3,KEY),(4,KEY))
MAP=(4096,8192,b"r--p",b"00000000",8,1,12)


def line(address=b"1000-2000",device=b"08:01",inode=b"12",path=b"/private (deleted)"):
    return address+b" r--p 00000000 "+device+b" "+inode+b" "+path+b"\n"


def evidence(extra=None):
    rows={MAIN:(MAIN_REF,())}
    if extra:
        rows.update(extra)
    return ({MAIN:123,43:456,44:789},rows)


def context(entries):
    manager=Mock()
    manager.__enter__=Mock(return_value=iter(entries))
    manager.__exit__=Mock(return_value=False)
    return manager


class HolderTests(unittest.TestCase):
    def test_map_identity_ignores_path_and_nonmatching_device(self):
        raw=line(path=b"/unrelated name \xff")+line(b"2000-3000",b"08:02")+line(
            b"3000-4000",inode=b"99")+line(b"4000-5000",path=b"/different")
        matches,rows=holders.parse_maps(raw,KEYS)
        self.assertEqual(rows,4)
        self.assertEqual(len(matches),2)
        self.assertEqual(matches[0],MAP)
        self.assertEqual(holders.parse_maps(b"",KEYS),((),0))

    def test_map_malformed_or_oversized_denied(self):
        for raw in (b"bad\n",line(b"2000-1000"),line(device=b"xx:01"),
                    line(inode=b"-1"),line()+line(),line().replace(b"r--p",b"r--z"),
                    b"x"*(holders.MAX_MAP_BYTES+1)):
            with self.subTest(raw=raw[:60]),self.assertRaises(probe.Unknown):
                holders.parse_maps(raw,KEYS)
        with patch.object(holders,"MAX_TOTAL_MAP_ROWS",1),self.assertRaises(probe.Unknown):
            holders.parse_maps(line()+line(b"2000-3000"),KEYS)

    def test_actual_own_mapping_after_unlink(self):
        # A tiny temporary file, unrelated to any system or service log.
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/"mapped"
            path.write_bytes(b"x"*4096)
            info=path.stat()
            keys={(os.major(info.st_dev),os.minor(info.st_dev),info.st_ino)}
            with path.open("rb") as stream:
                with mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ):
                    path.unlink()
                    raw=Path("/proc/self/maps").read_bytes()
                    matches,_=holders.parse_maps(raw,keys)
                    self.assertGreaterEqual(len(matches),1)

    def test_aggregate_extra_fds_and_mappings_without_inode_output(self):
        before=evidence({43:(((5,KEY),),(MAP,)),44:((),(MAP,))})
        before[1][MAIN]=(MAIN_REF,(MAP,))
        result=holders.summarize(before,before,MAIN,2)
        self.assertEqual(result["holder_process_count"],3)
        self.assertEqual(result["main_fd_count"],2)
        self.assertEqual(result["other_fd_count"],1)
        self.assertEqual(result["main_mapping_count"],1)
        self.assertEqual(result["other_mapping_count"],2)
        self.assertEqual(result["scope"],holders.SCOPE)
        self.assertNotIn("pid",result)
        self.assertNotIn("inode",result)

    def test_changed_snapshots_or_main_count_denied(self):
        before=evidence()
        for after in (evidence({43:(((5,KEY),),())}),({MAIN:124,43:456,44:789},before[1])):
            with self.assertRaises(probe.Unknown):
                holders.summarize(before,after,MAIN,2)
        with self.assertRaises(probe.Unknown):
            holders.summarize(before,before,MAIN,1)

    def test_process_limit(self):
        entries=[Mock(),Mock(),Mock()]
        for i,e in enumerate(entries):
            e.name=str(i+1)
        with patch.object(holders.os,"scandir",return_value=context(entries)), \
             patch.object(holders,"MAX_PROCESSES",2):
            with self.assertRaises(probe.Unknown):
                holders.process_ids()

    def test_snapshot_matches_fd_inode_without_readlink(self):
        entry=Mock()
        entry.name="3"
        entry.path="/proc/42/fd/3"
        info=Mock(st_dev=DEV,st_ino=12,st_size=1000000,st_blocks=16,
                  st_nlink=0,st_mode=stat.S_IFREG|0o600)
        from unittest.mock import mock_open
        with patch.object(holders,"process_ids",return_value=(MAIN,)), \
             patch.object(holders,"identity",return_value=123), \
             patch.object(holders.os,"scandir",return_value=context([entry])), \
             patch.object(holders.os,"stat",return_value=info), \
             patch("builtins.open",mock_open(read_data=line())), \
             patch.object(holders.os,"readlink",side_effect=AssertionError("not needed")):
            ids,rows=holders.snapshot(FILES,10,lambda:0)
        self.assertEqual(ids,{MAIN:123})
        self.assertEqual(rows,{MAIN:(((3,KEY),),(MAP,))})

    def test_snapshot_permissions_and_pid_change_fail_closed(self):
        with patch.object(holders,"process_ids",return_value=(MAIN,)), \
             patch.object(holders,"identity",return_value=123), \
             patch.object(holders.os,"scandir",side_effect=PermissionError("private")):
            with self.assertRaises(PermissionError):
                holders.snapshot(FILES,10,lambda:0)
        from unittest.mock import mock_open
        with patch.object(holders,"process_ids",return_value=(MAIN,)), \
             patch.object(holders,"identity",side_effect=[123,124]), \
             patch.object(holders.os,"scandir",return_value=context([])), \
             patch("builtins.open",mock_open(read_data=b"")):
            with self.assertRaises(probe.Unknown):
                holders.snapshot(FILES,10,lambda:0)

    def test_bracketed_holder_observation_and_no_inode_skip(self):
        detail=(REPORT,IDENT,FILES)
        with patch.object(probe,"observe_details",return_value=detail) as first, \
             patch.object(holders,"snapshot",return_value=evidence()) as scan:
            report,summary=holders.observe(clock=lambda:0)
        self.assertEqual(report,REPORT)
        self.assertEqual(first.call_count,2)
        self.assertEqual(scan.call_count,2)
        self.assertEqual(summary["scan_status"],"observed")
        nofiles={**REPORT,"matching_descriptors":0,"unique_unlinked_files":0,
                 "logical_bytes":0,"allocated_bytes":0}
        with patch.object(probe,"observe_details",return_value=(nofiles,IDENT,{})), \
             patch.object(holders,"snapshot",side_effect=AssertionError("skip")):
            self.assertEqual(holders.observe(clock=lambda:0)[1],
                {"scope":holders.SCOPE,"scan_status":"not_needed_no_matching_inode"})

    def test_changed_inode_or_identity_and_deadline(self):
        detail=(REPORT,IDENT,FILES)
        for final in ((REPORT,IDENT,{}),(REPORT,((MAIN,"b"*32),123,DEV,(1,2)),FILES)):
            with patch.object(probe,"observe_details",side_effect=[detail,final]), \
                 patch.object(holders,"snapshot",return_value=evidence()):
                with self.assertRaises(probe.Unknown):
                    holders.observe(clock=lambda:0)
        times=iter([0,13])
        with patch.object(probe,"observe_details",return_value=detail), \
             patch.object(holders,"snapshot",side_effect=AssertionError("expired")):
            with self.assertRaises(probe.Unknown):
                holders.observe(clock=lambda:next(times))


if __name__=="__main__":
    unittest.main()
