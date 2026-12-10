"""H06: dedicated SASD disposable workspace, not a generic /tmp cleaner.

Internal candidate only. No public privileged entry point or remote
dispatch. Reuses the reviewed APT helper's local policy/trust primitives
and the existing cleanup completion result contract. Do not execute an
untrusted checkout as root.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
import errno
import fcntl
import os
import re
import stat
import time
from . import apt_target as trust
from .apt_cleanup import available

PATH="/tmp/sasd-remediation"
POLICY="/etc/sasd-maintenance/scratch.json"
MARKER=".sasd-disposable-v1"
MARKER_BYTES=b"SASD disposable scratch v1\n"
LOCK=".sasd.lock"
MIN_AGE_NS=7*24*60*60*10**9
MAX_ENTRIES=4096
MAX_MOUNTINFO=512*1024
APPLY_ENABLED=False
NAME=re.compile(r"(work|discard)-[A-Za-z0-9][A-Za-z0-9_.-]{0,119}\.tmp\Z")


def require(ok,reason):
    trust.require(ok,reason)


def fingerprint(info):
    # Include access time: a recent reader invalidates the plan as well.
    return trust.fingerprint(info)+(info.st_atime_ns,info.st_blocks)


def safe_file(info,dev):
    return (stat.S_ISREG(info.st_mode) and info.st_nlink==1
            and trust.trusted(info,0o600) and info.st_dev==dev)


def old(info,now_ns):
    return max(info.st_atime_ns,info.st_mtime_ns,info.st_ctime_ns)<=now_ns-MIN_AGE_NS


def mount_evidence(raw):
    """Reject /tmp and workspace/subtree mounts, even same-device binds."""
    roots=[]
    for line in raw.splitlines():
        left,sep,right=line.partition(" - ")
        a,b=left.split(),right.split()
        require(bool(sep) and len(a)>=6 and len(b)>=3,"invalid_mountinfo")
        path=a[4]
        if path=="/":
            roots.append((a[0],a[2],b[0],a[5],b[2]))
        elif path=="/tmp" or path==PATH or path.startswith(PATH+"/"):
            raise trust.Blocked("scratch_separate_mount")
    require(len(roots)==1,"ambiguous_root_mount")
    mount_id,device,fs,flags,superflags=roots[0]
    require(fs in {"ext4","xfs"} and "rw" in flags.split(",")
            and "rw" in superflags.split(","),"unsupported_root_mount")
    return mount_id,device,fs


def current_mount():
    with open("/proc/self/mountinfo","rb") as stream:
        raw=stream.read(MAX_MOUNTINFO+1)
    require(len(raw)<=MAX_MOUNTINFO,"mountinfo_oversized")
    return mount_evidence(raw.decode("ascii"))


@contextmanager
def workspace():
    """Open fixed path through a root-owned sticky /tmp; no traversal."""
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
    root=os.open("/",flags)
    try:
        require(trust.trusted(os.fstat(root)),"unsafe_root")
        parent=os.open("tmp",flags,dir_fd=root)
        try:
            require(os.fstat(parent).st_uid==0
                    and stat.S_IMODE(os.fstat(parent).st_mode)==0o1777,
                    "unsafe_tmp_parent")
            directory=os.open("sasd-remediation",flags,dir_fd=parent)
            try:
                info=os.fstat(directory)
                require(trust.trusted(info,0o700) and info.st_dev==os.fstat(root).st_dev,
                        "unsafe_scratch_directory")
                yield directory,root,parent
            finally:
                os.close(directory)
        finally:
            os.close(parent)
    finally:
        os.close(root)


def verify_marker(directory,dev):
    fd=os.open(MARKER,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=directory)
    with os.fdopen(fd,"rb") as stream:
        before=os.fstat(stream.fileno())
        require(safe_file(before,dev),"unsafe_scratch_marker")
        raw=stream.read(len(MARKER_BYTES)+1)
        after=os.fstat(stream.fileno())
        # Reading the marker can update atime; use the other metadata.
        require(raw==MARKER_BYTES and trust.fingerprint(before)==trust.fingerprint(after),
                "invalid_scratch_marker")
        return trust.fingerprint(after)


@contextmanager
def workspace_lock(directory,dev):
    """Producer and cleaner must use the same persistent flock inode."""
    fd=os.open(LOCK,os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=directory)
    try:
        info=os.fstat(fd)
        require(safe_file(info,dev) and info.st_size==0,"unsafe_scratch_lock")
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno in {errno.EACCES,errno.EAGAIN}:
                raise trust.Blocked("scratch_busy") from exc
            raise
        def guard():
            current=os.stat(LOCK,dir_fd=directory,follow_symlinks=False)
            require(safe_file(current,dev) and trust.fingerprint(current)==trust.fingerprint(info),
                    "scratch_lock_changed")
        guard()
        yield guard
    finally:
        os.close(fd)


def plan(directory,dev,now_ns):
    """One bounded scan; unknown entries block even if other files qualify."""
    eligible=[]
    active=recent=0
    reserved=set()
    identifiers=set()
    with os.scandir(directory) as scan:
        for index,entry in enumerate(scan):
            require(index<MAX_ENTRIES,"scratch_entry_limit")
            info=entry.stat(follow_symlinks=False)
            require(safe_file(info,dev),"unsafe_scratch_entry")
            if entry.name in {MARKER,LOCK}:
                reserved.add(entry.name)
                continue
            match=NAME.fullmatch(entry.name)
            require(match is not None,"unexpected_scratch_entry")
            identifier=entry.name.split("-",1)[1][:-4]
            require(identifier not in identifiers,"duplicate_scratch_identifier")
            identifiers.add(identifier)
            if match[1]=="work":
                active+=1
            elif not old(info,now_ns):
                recent+=1
            else:
                eligible.append((entry.name,fingerprint(info),info.st_blocks*512))
    require(reserved=={MARKER,LOCK},"missing_scratch_metadata")
    eligible.sort(key=lambda item:(-item[2],item[0]))
    return eligible,{"active_count":active,"recent_discard_count":recent,
                     "eligible_count":len(eligible),
                     "eligible_allocated_bytes":sum(item[2] for item in eligible)}


def execute_plan(directory,dev,entries,constraints,guard,clock=time.time_ns):
    """Fixture-tested internal deletion loop; actual target path is gated."""
    low,high=constraints["trigger_max_available_bytes"],constraints["required_min_available_bytes"]
    require(trust.integer(low,0,trust.U64) and trust.integer(high,1,trust.U64) and low<high,
            "invalid_cleanup_thresholds")
    result={"attempted_count":0,"confirmed_removed_count":0,
            "confirmed_allocated_bytes_removed":0,"changed":False,
            "before_available_bytes":None,"after_available_bytes":None,
            "condition_met":None,"verification_passed":None}
    try:
        guard()
        before=available(directory)
        result["before_available_bytes"]=before
        if before>low:
            result.update(status="not_needed",after_available_bytes=before,condition_met=before>=high)
            return result
        require(bool(entries),"no_eligible_scratch")
        for name,expected,blocks in entries:
            guard()
            if available(directory)>=high:
                break
            match=NAME.fullmatch(name)
            require(match is not None and match[1]=="discard","not_disposable")
            info=os.stat(name,dir_fd=directory,follow_symlinks=False)
            require(safe_file(info,dev) and fingerprint(info)==expected and old(info,clock()),
                    "scratch_entry_changed")
            result["attempted_count"]+=1
            result["changed"]=True if result["confirmed_removed_count"] else None
            os.unlink(name,dir_fd=directory)
            result["confirmed_removed_count"]+=1
            result["confirmed_allocated_bytes_removed"]+=blocks
            result["changed"]=True
        guard()
        after=available(directory)
        result.update(after_available_bytes=after,condition_met=after>=high)
        result["status"]=("not_needed" if after>=high and not result["attempted_count"] else
                          "condition_observed" if after>=high else
                          "no_improvement" if after<=before else "insufficient_improvement")
    except (trust.Blocked,OSError,ValueError,TimeoutError):
        result["status"]="unknown" if result["attempted_count"] else "blocked"
        result["reason"]="cleanup_interrupted_or_precondition_failed"
    return result


@contextmanager
def locked_workspace():
    """Shared verified workspace and cooperative lock for producer/checker."""
    mount=current_mount()
    with workspace() as (directory,root,parent):
        dev=os.fstat(root).st_dev
        identity=lambda info:(info.st_dev,info.st_ino)
        original=identity(os.fstat(directory))
        parent_id=identity(os.fstat(parent))
        root_id=identity(os.fstat(root))
        with workspace_lock(directory,dev) as lock_guard:
            marker=verify_marker(directory,dev)
            def guard():
                require(current_mount()==mount,"scratch_mount_changed")
                require(identity(os.stat("/",follow_symlinks=False))==root_id
                        and identity(os.stat("/tmp",follow_symlinks=False))==parent_id
                        and identity(os.stat("sasd-remediation",dir_fd=parent,follow_symlinks=False))==original
                        and trust.trusted(os.fstat(root))
                        and trust.trusted(os.fstat(directory),0o700)
                        and os.fstat(parent).st_uid==0 and stat.S_IMODE(os.fstat(parent).st_mode)==0o1777,
                        "scratch_directory_changed")
                lock_guard()
                require(verify_marker(directory,dev)==marker,"scratch_marker_changed")
            guard()
            yield directory,dev,guard


def candidate(controller_constraints,caller,*,apply=False):
    """Internal root-side orchestration; not an installed or exposed command.

    The caller identity must come from a future reviewed privilege boundary.
    No runtime flag or policy can enable the mutation in this release.
    """
    require(type(apply) is bool,"invalid_apply_mode")
    if apply:
        require(APPLY_ENABLED,"apply_not_released")
    require(os.getuid()==0 and os.geteuid()==0,"root_required")
    raw=trust.read_trusted(POLICY,16384,0o600)
    grant=trust.parse_policy(raw,datetime.now(timezone.utc))
    accounts=trust.local_accounts(trust.read_trusted("/etc/passwd",256*1024))
    require(caller==(grant["account"],grant["uid"])
            and accounts.get(grant["account"])==grant["uid"],"target_account_mismatch")
    low,high=controller_constraints["trigger_max_available_bytes"],controller_constraints["required_min_available_bytes"]
    require(controller_constraints["mount"]=="/" and trust.integer(low,0,trust.U64)
            and trust.integer(high,1,trust.U64) and low<high,"invalid_cleanup_thresholds")
    effective={"mount":"/","trigger_max_available_bytes":min(low,grant["trigger_max_available_bytes"]),
               "required_min_available_bytes":max(high,grant["required_min_available_bytes"])}
    deadline=time.monotonic()+30
    with locked_workspace() as (directory,dev,workspace_guard):
        def guard():
            require(time.monotonic()<deadline,"scratch_deadline")
            workspace_guard()
            fresh=trust.read_trusted(POLICY,16384,0o600)
            require(fresh==raw,"target_policy_changed")
            trust.parse_policy(fresh,datetime.now(timezone.utc))
        guard()
        entries,summary=plan(directory,dev,time.time_ns())
        guard()
        if apply:
            return execute_plan(directory,dev,entries,effective,guard)
        free=available(directory)
        guard()
        decision=("not_needed" if free>effective["trigger_max_available_bytes"] else
                  "candidate" if summary["eligible_allocated_bytes"] else "no_eligible_scratch")
        return {"decision":decision,**summary,"root_available_bytes":free,
                "effective_constraints":effective,"changed":False,"apply_enabled":False,
                "approval_granted":False,"verification_passed":None,
                "caller_identity_verified":False}
