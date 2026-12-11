"""Internal independent RPM package/cache preservation observation.

No CLI, delegated bundle entry, native command, state mutation or imported
baseline. Protected evidence is metadata only, not content or transaction
integrity proof. Fixed scopes deliberately reject unreviewed layouts.
"""
from dataclasses import dataclass
import os
import re
import stat
import time
from . import apt_target as trust, rpm_cache_target as native, rpm_cache_helper as helper
from . import apt_preflight

MAX_ENTRIES=8192
MAX_DEPTH=8
SAMPLE_SECONDS=25
WINDOW_SECONDS=60
MAX_BASELINE_AGE=120
INTERVAL=2
ROUNDS=2
PROTECTED={
    "dnf":("/var/cache/dnf","/etc/dnf","/etc/yum.repos.d"),
    "zypper":("/var/cache/zypp","/etc/zypp"),
}
RPM_DATABASES=("/var/lib/rpm","/usr/lib/sysimage/rpm")
need=native.need


@dataclass(frozen=True)
class Snapshot:
    provider: str
    identity: tuple
    packages: tuple
    protected: tuple
    available: int
    captured_at: float


def boot_id():
    raw=native.read("/proc/sys/kernel/random/boot_id",64)
    need(re.fullmatch(rb"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\n",raw))
    return raw


def protected_tree(fd,device,deadline,clock,skip,budget):
    """Metadata only; skip exact package directories, never follow links.

    Directory identity/mode/owner is retained, not its cross-attempt
    mtime (a package subtree may be removed). Each individual scan still
    requires unchanged full directory metadata. Unknown layouts deny.
    """
    records={}
    seen=set()

    def visit(folder,parts):
        need(clock()<deadline and len(parts)<=MAX_DEPTH)
        before=os.fstat(folder)
        need(native.trusted_dir(before,device))
        key=(before.st_dev,before.st_ino)
        need(key not in seen)
        seen.add(key)
        records[parts]=("directory",before.st_dev,before.st_ino,before.st_mode,
                        before.st_uid,before.st_gid)
        with os.scandir(folder) as entries:
            for entry in entries:
                budget[0]+=1
                need(budget[0]<=MAX_ENTRIES and clock()<deadline)
                info=entry.stat(follow_symlinks=False)
                rel=parts+(entry.name,)
                if skip(rel):
                    need(native.trusted_dir(info,device))
                    continue
                if stat.S_ISDIR(info.st_mode):
                    need(len(rel)<=MAX_DEPTH and native.trusted_dir(info,device))
                    child=os.open(entry.name,native.DIR_FLAGS,dir_fd=folder)
                    try:
                        need(native.fingerprint(os.fstat(child))==native.fingerprint(info))
                        visit(child,rel)
                    finally:
                        os.close(child)
                else:
                    need(stat.S_ISREG(info.st_mode) and info.st_uid==0
                         and not info.st_mode&0o022 and info.st_nlink==1 and info.st_dev==device)
                    records[rel]=("file",native.fingerprint(info),info.st_gid)
                after=os.stat(entry.name,dir_fd=folder,follow_symlinks=False)
                need(native.fingerprint(after)==native.fingerprint(info) and after.st_gid==info.st_gid)
        need(native.fingerprint(os.fstat(folder))==native.fingerprint(before))
    visit(fd,())
    return tuple(sorted(records.items()))


def skip_packages(provider,root,parts):
    return ((provider=="dnf" and root=="/var/cache/dnf" and len(parts)==2 and parts[1]=="packages")
            or (provider=="zypper" and root=="/var/cache/zypp" and parts==("packages",)))


def database_path(device):
    """Only exactly one direct trusted RPM DB directory is accepted.

    A legacy symlink to the modern location is deliberately unknown until
    distro-specific alias review; do not resolve arbitrary links.
    """
    found=[]
    for path in RPM_DATABASES:
        try:
            with native.directory(path,device):
                found.append(path)
        except FileNotFoundError:
            continue
    need(len(found)==1)
    return found[0]


def filesystem(path,device,mounts):
    fs,same,writable=native.mount_layout(mounts,path)
    need(fs in {"ext4","xfs"} and same and writable)
    root=os.statvfs("/")
    with native.directory(path,device) as fd:
        local=os.fstatvfs(fd)
        geometry=lambda v:(v.f_fsid,v.f_frsize,v.f_blocks)
        need(geometry(root)==geometry(local) and root.f_frsize>0
             and 0<=root.f_bavail<=root.f_blocks)
        info=os.fstat(fd)
        identity=(info.st_dev,info.st_ino,info.st_mode,info.st_uid,info.st_gid)
    available=root.f_bavail*root.f_frsize
    need(0<=available<=native.MAX_BYTES)
    return (fs,geometry(root),identity),available


def once(provider,deadline,clock):
    need(provider in PROTECTED and clock()<deadline)
    release=helper.release(provider)
    boot=boot_id()
    mounts=native.read("/proc/self/mountinfo",512*1024)
    device=os.stat("/").st_dev
    path=native.PROFILES[provider][2]
    identity,available=filesystem(path,device,mounts)
    with native.directory(path,device) as fd:
        first=os.fstat(fd)
        need((first.st_dev,first.st_ino,first.st_mode,first.st_uid,first.st_gid)==identity[2])
        counts,files=native.scan(fd,provider,device,deadline,clock)
        need(counts["unexpected_entries"]==0)
    # A missing entire protected root is unknown; never infer empty.
    database=database_path(device)
    protected=[]
    budget=[0]
    for root in (*PROTECTED[provider],database):
        fs,same,writable=native.mount_layout(mounts,root)
        need(fs==identity[0] and same and writable)
        with native.directory(root,device) as fd:
            record=protected_tree(fd,device,deadline,clock,
                     lambda parts:skip_packages(provider,root,parts),budget)
        with native.directory(root,device) as fd:
            current=os.fstat(fd)
            need(record[0][0]==() and record[0][1]==("directory",current.st_dev,current.st_ino,
                    current.st_mode,current.st_uid,current.st_gid))
        protected.append((root,record))
    last,available=filesystem(path,device,mounts)
    need(last==identity and clock()<deadline and os.stat("/").st_dev==device
         and boot_id()==boot and helper.release(provider)==release
         and native.read("/proc/self/mountinfo",512*1024)==mounts)
    return Snapshot(provider,(boot,release,mounts,device,identity,database),
                    tuple(sorted(files.items())),tuple(protected),available,clock())


def equivalent(first,second):
    return (first.provider,first.identity,first.packages,first.protected)==(
            second.provider,second.identity,second.packages,second.protected)


def capture(provider,*,clock=time.monotonic,deadline=None):
    """Two consistent fixed-scope snapshots, only in a trusted root context."""
    trust.require(os.getuid()==0 and os.geteuid()==0,"root_required")
    need(provider in PROTECTED)
    end=clock()+SAMPLE_SECONDS
    if deadline is not None:
        end=min(end,deadline)
    first=once(provider,end,clock)
    second=once(provider,end,clock)
    need(equivalent(first,second) and clock()<end)
    return second


def allocated(snapshot):
    total=sum(row[6]*512 for _,row in snapshot.packages)
    need(0<=total<=native.MAX_BYTES)
    return total


def classify(before,after,minimum):
    """Independent conditions, never causal attribution or verified repair."""
    need(isinstance(before,Snapshot) and isinstance(after,Snapshot))
    result={"decision":"unknown","selected_conditions_observed":False,
            "verification_passed":None,"repair_attributed":False,
            "all_protected_state_verified":False,"reclaimable_bytes_verified":False,
            "native_lock_verified":False,"approval_granted":False,"apply_enabled":False}
    if before.provider!=after.provider or before.identity!=after.identity:
        return {**result,"decision":"identity_changed"}
    if before.protected!=after.protected:
        return {**result,"decision":"protected_metadata_changed"}
    prior,current=dict(before.packages),dict(after.packages)
    if any(key not in prior or prior[key]!=row for key,row in current.items()):
        return {**result,"decision":"package_scope_changed"}
    old,new=allocated(before),allocated(after)
    # Reuse APT's pure space classification, NOT its native lock/dispatch.
    space=apt_preflight.postcondition(before.available,after.available,minimum,True)
    removed=len(prior)-len(current)
    decision=("selected_conditions_observed" if removed>0 and old>new and space["condition_met"]
              else "no_package_progress" if not removed or old<=new
              else "space_condition_not_met")
    return {**result,"decision":decision,
            "selected_conditions_observed":decision=="selected_conditions_observed",
            "selected_protected_metadata_unchanged":True,
            "observed_package_count_before":len(prior),"observed_package_count_after":len(current),
            "observed_package_count_reduction":removed,"allocated_before_bytes":old,
            "allocated_after_bytes":new,"available_before_bytes":before.available,
            "available_after_bytes":after.available,"available_delta_bytes":space["observed_delta_bytes"],
            "space_condition_met":space["condition_met"],"space_observation":space["result"]}


def verify(baseline,minimum,*,clock=time.monotonic,sleep=time.sleep):
    trust.require(os.getuid()==0 and os.geteuid()==0,"root_required")
    trust.require(isinstance(baseline,Snapshot),"internal_baseline_required")
    need(type(minimum) is int and 0<minimum<=native.MAX_BYTES)
    result={"decision":"unknown","samples_completed":0,"selected_conditions_observed":False,
            "verification_passed":None,"repair_attributed":False,
            "all_protected_state_verified":False,"reclaimable_bytes_verified":False,
            "native_lock_verified":False,"approval_granted":False,"apply_enabled":False}
    deadline=clock()+WINDOW_SECONDS
    try:
        need(0<=clock()-baseline.captured_at<=MAX_BASELINE_AGE and allocated(baseline)>0)
        first=None
        completed=None
        for index in range(ROUNDS):
            if index:
                need(deadline-clock()>INTERVAL)
                sleep(INTERVAL)
                need(clock()>=completed+INTERVAL)
            snapshot=capture(baseline.provider,clock=clock,deadline=deadline)
            need(clock()<deadline and (first is None or equivalent(first,snapshot)))
            first=snapshot
            completed=clock()
            result["samples_completed"]+=1
        result.update(classify(baseline,snapshot,minimum))
    except (trust.Blocked,OSError,ValueError,TypeError,OverflowError):
        pass
    return result
