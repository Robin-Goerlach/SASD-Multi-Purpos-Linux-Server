"""Read-only, selected native RPM lock hints; never acquire or remove locks.

DNF4 PID-file protocols and libzypp global locks are not APT record locks.
Missing or empty markers and /proc/locks are not an exclusivity proof.
Only fixed, reviewed names are accessed. Raw identities stay local.
"""
import os
import re
import stat
import time
from . import apt_target as trust

PATHS={
    "dnf":(("/var/cache/dnf","download_lock.pid"),("/var/cache/dnf","metadata_lock.pid"),
           ("/var/cache/dnf","clean_command.lock"),("/var/lib/dnf","rpmdb_lock.pid"),
           ("/var/log","log_lock.pid")),
    "zypper":(("/run","zypp.pid"),),
}
MAX_PROC_BYTES=512*1024
MAX_ROWS=8192
MAX_SECONDS=8
require=trust.require


def marker(parent,name):
    """No file reads, creation or lock acquisition; distinguish missing name.

    Missing/untrusted parent is an error, not evidence that a lock is free.
    """
    with trust.directory_fd(parent) as fd:
        before=trust.fingerprint(os.fstat(fd))
        try:
            info=os.stat(name,dir_fd=fd,follow_symlinks=False)
        except FileNotFoundError:
            require(trust.fingerprint(os.fstat(fd))==before,"lock_parent_changed")
            return None
        require(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and trust.trusted(info)
                and 0<=info.st_size<=4096,"unsafe_native_lock_marker")
        identity=trust.fingerprint(info)
        require(identity==trust.fingerprint(os.stat(name,dir_fd=fd,follow_symlinks=False))
                and trust.fingerprint(os.fstat(fd))==before,"lock_marker_changed")
        return identity


def proc_rows(raw,keys):
    """Select matching kernel lock rows, including waiters, by device/inode."""
    require(isinstance(raw,bytes) and len(raw)<=MAX_PROC_BYTES,"invalid_kernel_locks")
    lines=raw.splitlines()
    require(len(lines)<=MAX_ROWS,"kernel_lock_limit")
    selected=[]
    for line in lines:
        fields=line.split()
        require(len(fields)>=1 and re.fullmatch(rb"[0-9]+:",fields[0]),"invalid_kernel_lock_row")
        rest=fields[1:]
        waiting=bool(rest and rest[0]==b"->")
        if waiting:
            rest=rest[1:]
        require(len(rest)==7 and rest[0] in {b"POSIX",b"FLOCK",b"OFDLCK",b"LEASE"}
                and re.fullmatch(rb"-?[0-9]+",rest[3]),"invalid_kernel_lock_row")
        match=re.fullmatch(rb"([0-9a-fA-F]+):([0-9a-fA-F]+):([0-9]+)",rest[4])
        require(match is not None,"invalid_kernel_lock_identity")
        major,minor,ino=match.groups()
        key=(int(major,16),int(minor,16),int(ino))
        if key in keys:
            # Include owner/range internally for stability, never export.
            selected.append((waiting,tuple(rest)))
    return tuple(sorted(selected))


def read_kernel():
    with open("/proc/locks","rb") as stream:
        return stream.read(MAX_PROC_BYTES+1)


def snapshot(provider,deadline,clock):
    require(provider in PATHS,"unsupported_rpm_provider")
    records=[]
    for parent,name in PATHS[provider]:
        require(clock()<deadline,"lock_observation_deadline")
        records.append(marker(parent,name))
    keys={(os.major(row[0]),os.minor(row[0]),row[1]) for row in records if row is not None}
    selected=proc_rows(read_kernel(),keys)
    require(clock()<deadline,"lock_observation_deadline")
    return tuple(records),selected


def observe(provider,*,clock=time.monotonic):
    deadline=clock()+MAX_SECONDS
    first=snapshot(provider,deadline,clock)
    second=snapshot(provider,deadline,clock)
    require(first==second and clock()<deadline,"native_lock_evidence_changed")
    records,rows=first
    present=sum(row is not None for row in records)
    nonempty=sum(row is not None and row[5]>0 for row in records)
    held=sum(not waiting for waiting,_ in rows)
    waiters=sum(waiting for waiting,_ in rows)
    # Any existing marker is conservative evidence requiring review, even
    # if empty. No stale-PID classification, no PID signalling or unlink.
    return {"scope":"selected_native_markers_and_kernel_locks",
            "marker_count":len(records),"present_markers":present,
            "nonempty_markers":nonempty,"matching_kernel_locks":held,
            "matching_kernel_waiters":waiters,"snapshot_unchanged":True,
            "decision":"review_required" if present or held or waiters else "no_selected_hint_observed",
            "native_lock_verified":False,"exclusive_access_verified":False}
