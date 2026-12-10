"""Unreleased APT cleanup candidate.

No CLI, remote operation, sudo rule or import by the installed check-only
helper. Real application is deliberately gated until native lab acceptance.
Only disposable fixture directories are mutated in tests.
"""
import os
import re
import stat
from datetime import datetime, timezone
import time
from . import apt_target as target

APPLY_ENABLED = False
PACKAGE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9.+~%_:-]{0,250}\.deb\Z")


def package(info, root_dev):
    return (stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and target.trusted(info) and info.st_dev == root_dev)


def plan(directory, root_dev):
    """Validate the entire nonrecursive directory before any unlink.

    Return internal names/fingerprints only; never put them in reports.
    Both native lock and partial must exist, but are never candidates.
    """
    entries = []
    reserved = set()
    with os.scandir(directory) as scan:
        for index, entry in enumerate(scan):
            target.require(index < target.MAX_ENTRIES, "cache_entry_limit")
            info = entry.stat(follow_symlinks=False)
            if entry.name == "lock":
                target.require(package(info, root_dev), "unsafe_archive_lock")
                reserved.add("lock")
            elif entry.name == "partial":
                target.require(stat.S_ISDIR(info.st_mode) and info.st_dev == root_dev,
                               "unsafe_partial_directory")
                reserved.add("partial")
            else:
                target.require(PACKAGE_NAME.fullmatch(entry.name) and package(info,root_dev),
                               "unexpected_cache_entry")
                entries.append((entry.name,target.fingerprint(info),info.st_blocks*512))
    target.require(reserved == {"lock","partial"}, "missing_cache_metadata")
    # Largest first; stop once the measured target is met. Deterministic
    # order does not imply actual reclaimability of allocated blocks.
    return sorted(entries,key=lambda item:(-item[2],item[0]))


def available(directory):
    vfs=os.fstatvfs(directory)
    value=vfs.f_bavail*vfs.f_frsize
    target.require(target.integer(value,0,target.U64),"invalid_available_bytes")
    return value


def execute_plan(directory, root_dev, entries, constraints, guard):
    """Apply a previously checked plan; caller must hold all native locks.

    guard checks actual policy, directory and mount identity immediately
    before each attempt. A failed/interrupted syscall is not assumed to
    have left the filesystem unchanged. No retries and no filename output.
    """
    low,high=constraints["trigger_max_available_bytes"],constraints["required_min_available_bytes"]
    target.require(target.integer(low,0,target.U64) and target.integer(high,1,target.U64)
                   and low<high,"invalid_cleanup_thresholds")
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
        target.require(bool(entries),"no_visible_reclaimable_packages")
        for name,fingerprint,blocks in entries:
            guard()
            if available(directory)>=high:
                break
            info=os.stat(name,dir_fd=directory,follow_symlinks=False)
            target.require(PACKAGE_NAME.fullmatch(name) and package(info,root_dev)
                           and target.fingerprint(info)==fingerprint,"cache_entry_changed")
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
    except (target.Blocked,OSError,ValueError,TimeoutError):
        # Even if the syscall returned an error, a partially completed
        # operation must not be reported as a clean rollback.
        result["status"]="unknown" if result["attempted_count"] else "blocked"
        result["reason"]="cleanup_interrupted_or_precondition_failed"
    return result


def candidate(controller_constraints, caller):
    """Future root-side orchestration; not callable via a supported CLI.

    There is no runtime switch, environment override or caller approval
    that enables this version. Tests exercise execute_plan on fixtures.
    """
    target.require(APPLY_ENABLED,"apply_not_released")
    target.require(os.getuid()==0 and os.geteuid()==0,"root_required")
    raw=target.read_trusted(target.POLICY,16384,0o600)
    grant=target.parse_policy(raw,datetime.now(timezone.utc))
    accounts=target.local_accounts(target.read_trusted("/etc/passwd",256*1024))
    target.require(caller==(grant["account"],grant["uid"])
                   and accounts.get(grant["account"])==grant["uid"]
                   and accounts.get("_apt",0)!=0,"target_account_mismatch")
    # This input is internal, not an approved remote argument contract.
    low=controller_constraints["trigger_max_available_bytes"]
    high=controller_constraints["required_min_available_bytes"]
    target.require(target.integer(low,0,target.U64) and target.integer(high,1,target.U64)
                   and low<high and controller_constraints["mount"]=="/","invalid_cleanup_thresholds")
    effective={"trigger_max_available_bytes":min(low,grant["trigger_max_available_bytes"]),
               "required_min_available_bytes":max(high,grant["required_min_available_bytes"])}

    def safe_observation():
        data=target.observe()
        target.require(data.get("state")=="observed" and data["root_filesystem"] in {"ext4","xfs"}
                       and all(data[key] for key in ("standard_cache","same_root_mount",
                             "writable_mount","trusted_cache_directory"))
                       and not data["unexpected_entries"],"unsafe_cache_layout")
        return data

    deadline=time.monotonic()+30
    safe_observation()
    target.require(target.locking_enabled(),"native_locking_disabled_or_unknown")
    with target.native_locks():
        data=safe_observation()
        root=os.stat("/")
        with target.directory_fd(target.CACHE) as directory:
            cached=os.fstat(directory)
            identity=(cached.st_dev,cached.st_ino)
            target.require(cached.st_dev==root.st_dev,"cache_mount_changed")
            def guard():
                target.require(time.monotonic()<deadline,"cleanup_deadline")
                with open("/proc/self/mountinfo","rb") as stream:
                    mountinfo=stream.read(target.MAX_MOUNTINFO+1)
                target.require(len(mountinfo)<=target.MAX_MOUNTINFO,"mountinfo_oversized")
                fs,same,writable=target.mount_evidence(mountinfo.decode("ascii"))
                target.require(fs==data["root_filesystem"] and same and writable,"cache_mount_changed")
                current=os.stat(target.CACHE,follow_symlinks=False)
                current_root=os.stat("/")
                target.require((current.st_dev,current.st_ino)==identity
                               and (current_root.st_dev,current_root.st_ino)==(root.st_dev,root.st_ino)
                               and target.trusted(current),"cache_mount_changed")
                fresh=target.read_trusted(target.POLICY,16384,0o600)
                target.require(fresh==raw,"target_policy_changed")
                target.parse_policy(fresh,datetime.now(timezone.utc))
                target.require(target.partial_empty(accounts["_apt"]),"partial_not_empty")
            guard()
            entries=plan(directory,root.st_dev)
            target.require(len(entries)==data["package_count"]
                           and sum(item[2] for item in entries)==data["package_allocated_bytes"],
                           "cache_observation_changed")
            return execute_plan(directory,root.st_dev,entries,effective,guard)
