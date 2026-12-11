"""Internal H15 baseline and independent observation, not an apply route.

Identity keys stay in memory on the target. No public import/export of a
baseline, privileged entry point, signal, ledger update or authorization.
Only the reviewed synthetic fixture's replacement payload may be read.
"""
from contextlib import contextmanager
from dataclasses import dataclass
import os
import re
import stat
import subprocess
import time
from . import apt_target as trust, log_reopen_probe as probe
from . import log_reopen_holders as holders, log_reopen_helper as helper

SIZE=64*1024
RECORD=b"SASD disposable synthetic reopened log record\n"
PAYLOAD=(RECORD*((SIZE+len(RECORD)-1)//len(RECORD)))[:SIZE]
DIRECTORY="/var/log/sasd-reopen-lab"
NAME="test.log"
BASELINE_SECONDS=30
MAX_BASELINE_AGE=120
WINDOW_SECONDS=60
INTERVAL=2
ROUNDS=2
need=probe.need


@dataclass(frozen=True)
class Baseline:
    """Trusted in-process snapshot only; not a caller-supplied receipt."""
    boot: str
    identity: tuple
    directory: tuple
    uid: int
    old: tuple
    filesystem: tuple
    available: int
    captured_at: float


def bounded(path,limit):
    with open(path,"rb") as stream:
        raw=stream.read(limit+1)
    need(0<len(raw)<=limit)
    return raw


def boot_id():
    raw=bounded("/proc/sys/kernel/random/boot_id",64)
    need(re.fullmatch(rb"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\n",raw))
    return raw[:-1].decode("ascii")


def service_uid():
    accounts=trust.local_accounts(trust.read_trusted("/etc/passwd",256*1024))
    uid=accounts.get("sasd-log-lab")
    need(type(uid) is int and 0<uid<2**32-1)
    return uid


def process_uid(pid,uid):
    raw=bounded("/proc/"+str(pid)+"/status",16384)
    rows=[line.split() for line in raw.splitlines() if line.startswith(b"Uid:")]
    need(len(rows)==1 and rows[0]==[b"Uid:"]+[str(uid).encode("ascii")]*4)


@contextmanager
def directory(uid,device):
    """Fixed trusted parent; private directory owned by the lab account."""
    with trust.directory_fd("/var/log") as parent:
        fd=os.open("sasd-reopen-lab",os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=parent)
        try:
            info=os.fstat(fd)
            need(stat.S_ISDIR(info.st_mode) and info.st_uid==uid
                 and stat.S_IMODE(info.st_mode)==0o700 and info.st_dev==device)
            yield fd,(info.st_dev,info.st_ino)
            current=os.stat("sasd-reopen-lab",dir_fd=parent,follow_symlinks=False)
            need((current.st_dev,current.st_ino)==(info.st_dev,info.st_ino)
                 and current.st_uid==uid and stat.S_IMODE(current.st_mode)==0o700
                 and stat.S_ISDIR(current.st_mode))
        finally:
            os.close(fd)


def filesystem(fd,device):
    """Measure root available blocks and verify matching filesystem geometry."""
    need(os.stat("/").st_dev==device and os.fstat(fd).st_dev==device)
    root=os.statvfs("/")
    local=os.fstatvfs(fd)
    shape=lambda v:(v.f_fsid,v.f_frsize,v.f_blocks)
    need(shape(root)==shape(local) and root.f_frsize>0 and root.f_blocks>0
         and 0<=root.f_bavail<=root.f_blocks)
    available=root.f_bavail*root.f_frsize
    need(0<=available<=probe.MAX_BYTES)
    return shape(root),available


def absent(fd):
    try:
        os.stat(NAME,dir_fd=fd,follow_symlinks=False)
    except FileNotFoundError:
        return
    raise probe.Unknown("replacement_path_already_exists")


def linked_identity(info,uid,device):
    need(stat.S_ISREG(info.st_mode) and info.st_uid==uid
         and stat.S_IMODE(info.st_mode)==0o600 and info.st_nlink==1
         and info.st_dev==device and info.st_ino>0 and info.st_size==SIZE
         and 0<=info.st_blocks<=probe.MAX_BYTES//512)
    return (info.st_dev,info.st_ino,info.st_size,info.st_blocks*512)


def fdinfo(raw):
    """Exact access mode and write position; ignore unrelated kernel fields."""
    need(isinstance(raw,bytes) and 0<len(raw)<=4096)
    values={}
    for line in raw.splitlines():
        key,sep,value=line.partition(b":")
        if key in {b"pos",b"flags"}:
            need(sep and key not in values)
            values[key]=value.strip()
    need(set(values)=={b"pos",b"flags"}
         and re.fullmatch(rb"[0-9]{1,20}",values[b"pos"])
         and re.fullmatch(rb"[0-7]{1,16}",values[b"flags"]))
    flags=int(values[b"flags"],8)
    return int(values[b"pos"]),flags&os.O_ACCMODE


def new_descriptors(pid,key,uid):
    """Exactly two writable, positioned descriptors for the new inode."""
    matches=[]
    with os.scandir("/proc/"+str(pid)+"/fd") as entries:
        for index,entry in enumerate(entries):
            need(index<probe.MAX_FDS and entry.name.isascii() and entry.name.isdecimal())
            info=os.stat(entry.path)
            if (info.st_dev,info.st_ino)!=key[:2]:
                continue
            need(linked_identity(info,uid,key[0])==key)
            position,mode=fdinfo(bounded("/proc/"+str(pid)+"/fdinfo/"+entry.name,4096))
            need(position==SIZE and mode==os.O_WRONLY
                 and linked_identity(os.stat(entry.path),uid,key[0])==key)
            matches.append(int(entry.name))
    need(len(matches)==2 and len(set(matches))==2)
    return tuple(sorted(matches))


def replacement(fd,pid,uid,device,old):
    """Read only the exact, bounded synthetic replacement, never the old log."""
    key=linked_identity(os.stat(NAME,dir_fd=fd,follow_symlinks=False),uid,device)
    need(key[:2]!=old[:2])
    first=new_descriptors(pid,key,uid)
    with os.fdopen(os.open(NAME,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd),"rb") as stream:
        need(linked_identity(os.fstat(stream.fileno()),uid,device)==key)
        need(stream.read(SIZE+1)==PAYLOAD)
        need(linked_identity(os.fstat(stream.fileno()),uid,device)==key)
    need(linked_identity(os.stat(NAME,dir_fd=fd,follow_symlinks=False),uid,device)==key
         and new_descriptors(pid,key,uid)==first)
    return key


def guard(deadline,clock):
    need(clock()<deadline)


def capture(*,clock=time.monotonic):
    """Root-console internal baseline; no persistent state or external token."""
    trust.require(os.getuid()==0 and os.geteuid()==0,"root_required")
    deadline=clock()+BASELINE_SECONDS
    helper.fixture_matches()
    boot=boot_id()
    uid=service_uid()
    detail=probe.observe_details()
    report,ident,files=detail
    need(report["unique_unlinked_files"]==1 and report["matching_descriptors"]==2
         and len(files)==1)
    old=next(iter(files.values()))
    need(old[2]==SIZE and old[3]>0)
    pid=ident[0][0]
    process_uid(pid,uid)
    with directory(uid,ident[2]) as (fd,key):
        absent(fd)
        one=holders.snapshot(files,deadline,clock)
        two=holders.snapshot(files,deadline,clock)
        summary=holders.summarize(one,two,pid,2)
        need(one[0].get(pid)==ident[1] and summary["holder_process_count"]==1
             and summary["other_fd_count"]==summary["main_mapping_count"]==
             summary["other_mapping_count"]==0)
        need(probe.observe_details()==detail)
        shape,available=filesystem(fd,ident[2])
        absent(fd)
    process_uid(pid,uid)
    helper.fixture_matches()
    need(boot_id()==boot and service_uid()==uid)
    guard(deadline,clock)
    return Baseline(boot,ident,key,uid,old,shape,available,clock())


def sample(baseline,deadline,clock):
    """Check selected conditions against the old inode even if no path remains."""
    helper.fixture_matches()
    need(boot_id()==baseline.boot and service_uid()==baseline.uid)
    detail=probe.observe_details()
    report,ident,files=detail
    need(ident==baseline.identity and not files and report["matching_descriptors"]==0)
    pid=ident[0][0]
    process_uid(pid,baseline.uid)
    with directory(baseline.uid,ident[2]) as (fd,key):
        need(key==baseline.directory)
        new=replacement(fd,pid,baseline.uid,ident[2],baseline.old)
        old={baseline.old[:2]:baseline.old}
        first=holders.snapshot(old,deadline,clock)
        second=holders.snapshot(old,deadline,clock)
        need(first==second and first[0].get(pid)==ident[1] and not first[1])
        need(probe.observe_details()==detail
             and replacement(fd,pid,baseline.uid,ident[2],baseline.old)==new)
        shape,available=filesystem(fd,ident[2])
        need(shape==baseline.filesystem)
    process_uid(pid,baseline.uid)
    helper.fixture_matches()
    need(boot_id()==baseline.boot)
    guard(deadline,clock)
    return new,available


def verify(baseline,*,clock=time.monotonic,sleep=time.sleep):
    """Independent two-round evidence, not proof of causal repair or release."""
    trust.require(os.getuid()==0 and os.geteuid()==0,"root_required")
    trust.require(isinstance(baseline,Baseline),"internal_baseline_required")
    deadline=clock()+WINDOW_SECONDS
    result={"decision":"unknown","selected_conditions_observed":False,
            "verification_passed":None,"samples_completed":0,
            "all_holders_verified":False,"reclaimable_bytes_verified":False,
            "repair_attributed":False,"approval_granted":False,"apply_enabled":False}
    try:
        need(0<=clock()-baseline.captured_at<=MAX_BASELINE_AGE)
        first=None
        completed=None
        for index in range(ROUNDS):
            if index:
                need(deadline-clock()>INTERVAL)
                sleep(INTERVAL)
                need(clock()>=completed+INTERVAL)
            guard(deadline,clock)
            new,available=sample(baseline,deadline,clock)
            guard(deadline,clock)
            need(first is None or new==first)
            first=new
            completed=clock()
            result["samples_completed"]+=1
        delta=available-baseline.available
        result.update(decision="selected_conditions_observed",selected_conditions_observed=True,
                      same_service_instance_observed=True,new_linked_inode_observed=True,
                      synthetic_payload_matches=True,writable_descriptors_observed=True,
                      old_selected_references_absent=True,
                      old_allocated_bytes=baseline.old[3],new_allocated_bytes=new[3],
                      available_before_bytes=baseline.available,available_after_bytes=available,
                      available_delta_bytes=delta,space_increased=delta>0)
    except (trust.Blocked,OSError,ValueError,TypeError,OverflowError,subprocess.TimeoutExpired):
        pass
    return result
