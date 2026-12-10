"""H14 fixed listener parser and identity checks, no live target or start."""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import apt_target as trust, service_endpoint as endpoint
from sasd_admin import service_native_review as native, service_postcheck as post
from sasd_admin import service_lab_gate as gate, service_apply as apply
from test_service_postcheck import healthy, http, Clock

PID=42
HEADER=b"  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt uid timeout inode\n"
PORT=f"{endpoint.PORT:04X}"
LISTENER=("ipv4","0100007F",12345)
IDENTITY=(PID,123,(1,2),12345)


def row(address="0100007F",port=PORT,status="0A",inode="12345",ipv6=False):
    return (f"  0: {address}:{port} {'0'*(32 if ipv6 else 8)}:0000 {status} "
            f"00000000:00000000 00:00000000 00000000 1001 0 {inode} 1 0000000000000000\n").encode("ascii")


def stat_line(pid=PID,start=123,comm="name ) with spaces",state="S"):
    # Fields 3 through 22: state, eighteen other values, then starttime.
    return (f"{pid} ({comm}) {state} "+"0 "*18+str(start)+" 0\n").encode("ascii")


class EndpointTests(unittest.TestCase):
    def test_listener_selection_ipv4_ipv6_and_state(self):
        self.assertEqual(endpoint.listeners(HEADER+row()),(LISTENER,))
        self.assertEqual(endpoint.listeners(HEADER+row(status="01")+row(port="0016")),())
        self.assertEqual(endpoint.listeners(HEADER+row(address="00000000")),
                         (("ipv4","00000000",12345),))
        self.assertEqual(endpoint.listeners(HEADER+row(address="0"*32,ipv6=True),True),
                         (("ipv6","0"*32,12345),))
        self.assertEqual(len(endpoint.listeners(HEADER+row()+row(inode="12346"))),2)

    def test_malformed_or_oversized_table(self):
        for raw in (b"",b"bad header\n",HEADER+b"short row",HEADER+row(inode="0"),
                    HEADER+row(inode="bad"),HEADER+row(address="BAD"),
                    HEADER+row(status="ZZ"),HEADER+row(port="FFFFF"),
                    b"x"*(endpoint.MAX_TABLE+1)):
            with self.subTest(raw=raw[:80]),self.assertRaises(trust.Blocked):
                endpoint.listeners(raw)
        with patch.object(endpoint,"MAX_ROWS",1),self.assertRaises(trust.Blocked):
            endpoint.listeners(HEADER+row()+row())

    def test_process_start_with_parentheses_and_pid_reuse(self):
        self.assertEqual(endpoint.process_start(stat_line(),PID),123)
        for raw in (stat_line(pid=43),stat_line(start=0),stat_line(state="Z"),b"42 (x) S"):
            with self.assertRaises(trust.Blocked):
                endpoint.process_start(raw,PID)
        # Actual local proc stat parser smoke, no privileged access.
        self.assertGreater(endpoint.process_start(Path("/proc/self/stat").read_bytes(),os.getpid()),0)

    def test_snapshot_matches_process_and_namespace(self):
        with patch.object(endpoint,"namespace",return_value=(1,2)), \
             patch.object(endpoint,"bounded_file",return_value=stat_line()), \
             patch.object(endpoint,"table",return_value=(LISTENER,)), \
             patch.object(endpoint,"socket_fds",return_value={12345}):
            self.assertEqual(endpoint.snapshot(PID),IDENTITY)

    def test_snapshot_denies_ambiguity_wrong_owner_or_reused_pid(self):
        cases=[((LISTENER,LISTENER),{12345},[(1,2)]*3,[stat_line()]*2),
               ((("ipv4","00000000",12345),),{12345},[(1,2)]*3,[stat_line()]*2),
               ((LISTENER,),{12346},[(1,2)]*3,[stat_line()]*2),
               ((LISTENER,),{12345},[(1,2),(1,3),(1,2)],[stat_line()]*2),
               ((LISTENER,),{12345},[(1,2)]*3,[stat_line(),stat_line(start=124)])]
        for table,fds,ns,stats in cases:
            with patch.object(endpoint,"namespace",side_effect=ns), \
                 patch.object(endpoint,"bounded_file",side_effect=stats), \
                 patch.object(endpoint,"table",return_value=table), \
                 patch.object(endpoint,"socket_fds",return_value=fds):
                with self.assertRaises(trust.Blocked):
                    endpoint.snapshot(PID)

    def test_preflight_listener_absence_not_authority(self):
        with patch.object(endpoint,"require_root"),patch.object(endpoint,"table",return_value=()):
            self.assertFalse(endpoint.preflight()["approval_granted"])
        with patch.object(endpoint,"require_root"),patch.object(endpoint,"table",return_value=(LISTENER,)):
            with self.assertRaises(trust.Blocked):
                endpoint.preflight()

    def exercise(self, responses, snapshots):
        with patch.object(endpoint,"require_root"), \
             patch.object(native,"post_read",side_effect=responses) as read, \
             patch.object(endpoint,"snapshot",side_effect=snapshots) as sample:
            value=endpoint.owned_http(30,clock=Clock())
        return value,read,sample

    def test_http_bracket_and_same_socket(self):
        result,read,sample=self.exercise([healthy(),http(),healthy()],[IDENTITY,IDENTITY])
        self.assertEqual(result,http())
        self.assertEqual([x.args[0] for x in read.call_args_list],
                         [post.STATE_OPERATION,post.FUNCTION_OPERATION,post.STATE_OPERATION])
        self.assertEqual([x.args[0] for x in sample.call_args_list],[PID,PID])

    def test_http_wrong_instance_socket_or_malformed_report(self):
        for replies,snapshots in (([healthy(),http(),healthy(InvocationID="b"*32)],[IDENTITY]),
                ([healthy(),http(),healthy()],[IDENTITY,(PID,123,(1,2),12346)]),
                ([healthy(),"{}",healthy()],[IDENTITY,IDENTITY])):
            with self.assertRaises((trust.Blocked,post.remote.RemoteError)):
                self.exercise(replies,snapshots)

    def test_deadline_and_fixed_operation(self):
        with patch.object(endpoint,"require_root"), \
             patch.object(native,"post_read",side_effect=AssertionError("no query")):
            times=iter([100,131])
            with self.assertRaises(trust.Blocked):
                endpoint.owned_http(30,clock=lambda:next(times))
            with self.assertRaises(trust.Blocked):
                endpoint.post_read("maintenance.apply",30)
        with patch.object(endpoint.os,"getuid",return_value=1001), \
             patch.object(endpoint,"table",side_effect=AssertionError("no table")):
            with self.assertRaises(trust.Blocked):
                endpoint.preflight()

    def test_no_native_apply_even_if_single_gate_toggled(self):
        self.assertFalse(gate.status()["lab_accepted"])
        self.assertGreater(len(gate.status()["remaining_gates"]),0)
        with patch.object(apply,"APPLY_ENABLED",True), \
             patch.object(gate,"APPLY_RELEASED",True), \
             patch.object(apply.subprocess,"run",side_effect=AssertionError("no native start")):
            with self.assertRaisesRegex(trust.Blocked,"lab_acceptance_not_established"):
                apply.native_start(post.LAB_UNIT)


if __name__=="__main__":
    unittest.main()
