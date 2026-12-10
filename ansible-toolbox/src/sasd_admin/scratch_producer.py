"""Local API for trusted SASD producers of genuinely disposable data.

Never expose these functions through sudo or an untrusted request. No
automatic creation/adoption of the workspace, no general file API.
"""
from contextlib import contextmanager
import os
import re
import time
from . import scratch_cleanup as scratch

IDENTIFIER=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}\Z")


def names(identifier):
    scratch.require(isinstance(identifier,str) and IDENTIFIER.fullmatch(identifier),
                    "invalid_scratch_identifier")
    return "work-"+identifier+".tmp","discard-"+identifier+".tmp"


def absent(directory,name):
    try:
        os.stat(name,dir_fd=directory,follow_symlinks=False)
    except FileNotFoundError:
        return
    raise scratch.trust.Blocked("scratch_identifier_exists")


def same_entry(directory,name,info,dev):
    current=os.stat(name,dir_fd=directory,follow_symlinks=False)
    scratch.require(scratch.safe_file(current,dev) and
                    scratch.fingerprint(current)==scratch.fingerprint(info),
                    "scratch_entry_changed")


@contextmanager
def work_file(identifier):
    """Create one private binary stream under the shared lock.

    No overwrite or automatic release, even on successful context exit.
    Exceptions retain the active file for explicit operator review. Callers
    must not duplicate or retain the descriptor or stream after exit.
    """
    work,discard=names(identifier)
    scratch.require(os.getuid()==0 and os.geteuid()==0,"root_required")
    with scratch.locked_workspace() as (directory,dev,guard):
        _,summary=scratch.plan(directory,dev,time.time_ns())
        scratch.require(sum(summary[k] for k in ("active_count","recent_discard_count",
                        "eligible_count"))+2<scratch.MAX_ENTRIES,"scratch_entry_limit")
        absent(directory,discard)
        guard()
        fd=os.open(work,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,
                   0o600,dir_fd=directory)
        with os.fdopen(fd,"wb") as stream:
            os.fchmod(stream.fileno(),0o600)
            scratch.require(scratch.safe_file(os.fstat(stream.fileno()),dev),"unsafe_scratch_entry")
            yield stream
            stream.flush()
            os.fsync(stream.fileno())
            info=os.fstat(stream.fileno())
        guard()
        same_entry(directory,work,info,dev)
        os.fsync(directory)


def release(identifier):
    """Explicitly mark a closed work file disposable, without overwriting.

    The caller guarantees all users are finished and all handles closed.
    link + unlink provides no-replace semantics without an external tool.
    A crash or failure between the two may leave both names, which blocks
    subsequent scans; never automatically roll back an ambiguous state.
    """
    work,discard=names(identifier)
    scratch.require(os.getuid()==0 and os.geteuid()==0,"root_required")
    with scratch.locked_workspace() as (directory,dev,guard):
        scratch.plan(directory,dev,time.time_ns())
        absent(directory,discard)
        info=os.stat(work,dir_fd=directory,follow_symlinks=False)
        scratch.require(scratch.safe_file(info,dev),"unsafe_scratch_entry")
        guard()
        same_entry(directory,work,info,dev)
        os.link(work,discard,src_dir_fd=directory,dst_dir_fd=directory,follow_symlinks=False)
        guard()
        # The link changes ctime/nlink. Require both names to identify the
        # exact originally inspected regular inode before removing work.
        for name in (work,discard):
            current=os.stat(name,dir_fd=directory,follow_symlinks=False)
            scratch.require((current.st_dev,current.st_ino)==(info.st_dev,info.st_ino)
                            and current.st_nlink==2 and scratch.trust.trusted(current,0o600),
                            "scratch_publication_changed")
        os.unlink(work,dir_fd=directory)
        final=os.stat(discard,dir_fd=directory,follow_symlinks=False)
        scratch.require(scratch.safe_file(final,dev) and final.st_ino==info.st_ino,
                        "scratch_publication_changed")
        guard()
        os.fsync(directory)
