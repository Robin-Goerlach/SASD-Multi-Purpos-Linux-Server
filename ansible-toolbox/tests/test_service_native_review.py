"""H14 exact selected systemd review; synthetic native output, no live systemd."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import apt_target as trust, service_native_review as review, service_postcheck as post
from sasd_admin import remote

EXEC="{ path=/usr/bin/python3 ; argv[]=/usr/bin/python3 -IS /usr/local/libexec/sasd/recovery-lab.py ; ignore_errors=no ; start_time=[Thu 2026-12-10 10:00:00 UTC] ; stop_time=[Thu 2026-12-10 10:00:01 UTC] ; pid=42 ; code=exited ; status=1 }"


def report(**changes):
    values={**review.SCALARS,**dict.fromkeys(review.EMPTY,""),
            "Requires":"sysinit.target system.slice","Wants":"",
            "After":"sysinit.target basic.target network.target system.slice systemd-journald.socket",
            "Before":"shutdown.target multi-user.target","Conflicts":"shutdown.target",
            "WantedBy":"multi-user.target","ExecStart":EXEC,"User":"sasd-recovery-lab",
            "Group":"","RestrictAddressFamilies":"AF_UNIX AF_INET","RequiresMountsFor":"/tmp /var/tmp"}
    values.update(changes)
    return "\n".join(k+"="+v for k,v in values.items())


def dep(unit,state=None):
    return "Id="+unit+"\nLoadState=loaded\nActiveState="+(
        state or ("inactive" if unit==review.CONFLICT else "active"))


def responses(first=None,second=None):
    return ["",first or report(),dep(review.CONFLICT),dep("sysinit.target"),
            dep("system.slice"),second or report(),""]


class ReviewTests(unittest.TestCase):
    def test_exact_profile_and_dependency_types(self):
        self.assertEqual(review.assess(report()),{"sysinit.target","system.slice"})
        self.assertEqual(review.assess(report(Wants="tmp.mount")),
                         {"sysinit.target","system.slice","tmp.mount"})

    def test_block_changed_effective_settings_and_hooks(self):
        for changes in ({"DropInPaths":"/etc/systemd/system/extra.conf"},
                        {"FragmentPath":"/run/systemd/system/other.service"},
                        {"NeedDaemonReload":"yes"},{"ExecStartPre":EXEC},
                        {"ExecStart":EXEC.replace("-IS","-I")},{"ExecStart":EXEC+" "+EXEC},
                        {"Environment":"TOKEN=secret"},{"DynamicUser":"no"},
                        {"ProtectSystem":"no"},{"User":"root"},
                        {"RestrictAddressFamilies":"AF_INET AF_INET6 AF_UNIX"},
                        {"SourcePath":"/tmp/source"},{"RootDirectory":"/tmp"},
                        {"OnFailure":"rescue.service"},{"OnSuccess":"other.service"}):
            with self.subTest(changes=changes),self.assertRaises(trust.Blocked):
                review.assess(report(**changes))

    def test_block_unexpected_dependency_edges(self):
        for changes in ({"Requires":"sysinit.target ssh.service"},
                        {"Wants":"mariadb.service"},{"After":"sysinit.target basic.target network.target ssh.service"},
                        {"Conflicts":"shutdown.target ssh.service"},{"Conflicts":""},
                        {"BindsTo":"other.service"},{"PartOf":"other.service"},
                        {"Upholds":"other.service"},{"UpheldBy":"other.service"},
                        {"Triggers":"other.service"},{"TriggeredBy":"other.socket"},
                        {"WantedBy":"multi-user.target other.target"},
                        {"RequiresMountsFor":"/etc"},{"Requires":"sysinit.target sysinit.target"}):
            with self.subTest(changes=changes),self.assertRaises(trust.Blocked):
                review.assess(report(**changes))

    def test_parser_missing_duplicate_oversized_and_unknown_properties(self):
        for raw in (report()+"\nId="+review.UNIT,report()+"\nNewProperty=yes",
                    report().replace("DropInPaths=\n",""),"x"*17000,report()+"\nnon-ascii=ä"):
            with self.subTest(raw=raw[-60:]),self.assertRaises(trust.Blocked):
                review.assess(raw)

    def test_conflict_and_job_queue(self):
        review.check_jobs("")
        review.check_jobs("No jobs running.\n")
        for raw in ("1 ssh.service start running","unexpected warning"):
            with self.assertRaises(trust.Blocked):
                review.check_jobs(raw)
        for unit,state in (("sysinit.target","inactive"),(review.CONFLICT,"active"),
                           ("system.slice","activating")):
            with self.assertRaises(trust.Blocked):
                review.check_dependency(dep(unit,state),unit)
        with self.assertRaises(trust.Blocked):
            review.check_dependency(dep("system.slice"),"sysinit.target")

    def exercise(self,raw,clock=lambda:100):
        with patch.object(review.os,"getuid",return_value=0), \
             patch.object(review.os,"geteuid",return_value=0), \
             patch.object(review,"check_disk",return_value={"fixture":True}) as disk, \
             patch.object(review,"read",side_effect=raw) as read:
            result=review.review(clock=clock)
        return result,disk,read

    def test_review_twice_and_no_approval(self):
        result,disk,read=self.exercise(responses())
        self.assertEqual(disk.call_count,2)
        self.assertEqual(read.call_count,7)
        self.assertEqual(result["direct_prerequisite_count"],2)
        self.assertTrue(result["selected_manager_checks_passed"])
        for key in ("apply_enabled","approval_granted","dependencies_verified",
                    "transitive_dependencies_verified","incident_reviewed","endpoint_ownership_verified"):
            self.assertIs(result[key],False)

    def test_changed_configuration_or_pending_job_aborts(self):
        for raw in (responses(second=report(Wants="tmp.mount")),
                    ["1 other.service start running"],responses()[:-1]+["job pending"],
                    ["",report(),dep(review.CONFLICT,"active")]):
            with self.subTest(raw=raw[-1][:60]),self.assertRaises(trust.Blocked):
                self.exercise(raw)

    def test_disk_mode_and_native_adapter_boundaries(self):
        with patch.object(review.disk,"check_files",return_value={}), \
             patch.object(trust,"read_trusted",return_value=b"exit\n"):
            with self.assertRaises(trust.Blocked):
                review.check_disk()
        with patch.object(review.disk,"check_files",return_value={"fixture":True}), \
             patch.object(trust,"read_trusted",return_value=b"ok\n"):
            self.assertEqual(review.check_disk(),{"fixture":True})
        with patch.object(review,"read",return_value="fixture") as native:
            self.assertEqual(review.post_read(post.STATE_OPERATION,20),"fixture")
            self.assertEqual(native.call_args.args[0][-2:],["--",review.UNIT])
            self.assertEqual(native.call_args.args[1],8)
            self.assertEqual(review.post_read(post.FUNCTION_OPERATION,5),"fixture")
            self.assertEqual(native.call_args.args[0][-5:],["127.0.0.1","18080","127.0.0.1","/healthz","http"])
            with self.assertRaises(trust.Blocked):
                review.post_read("maintenance.apply",10)
            self.assertEqual(native.call_count,2)
        with self.assertRaises(trust.Blocked):
            review.show_argv("ssh.service",("Id","LoadState","ActiveState"))

    def test_read_native_errors_and_deadline(self):
        for response in ({"rc":1,"stderr":"","stdout":""},{"rc":0,"stderr":"warning","stdout":""},
                         {"rc":False,"stderr":"","stdout":""},
                         {"rc":0,"stderr":"","stdout":"x"*17000}):
            with patch.object(remote,"run_process",return_value=response),self.assertRaises(trust.Blocked):
                review.read(review.jobs_argv(),5)
        with patch.object(review.os,"getuid",return_value=1001), \
             patch.object(review,"read",side_effect=AssertionError("no query")):
            with self.assertRaises(trust.Blocked):
                review.review()
        values=iter([100,146])
        with self.assertRaises(trust.Blocked):
            self.exercise(responses(),clock=lambda:next(values))


if __name__=="__main__":
    unittest.main()
