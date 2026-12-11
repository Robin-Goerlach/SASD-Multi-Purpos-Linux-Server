#!/usr/bin/python3 -IS
"""Disposable H15 fixture: one synthetic log, one manual reopen request.

The signal handler records intent only. The main loop may create a new
file exactly once, never overwrite, unlink, truncate or read a log.
Not a production log daemon or a privileged toolbox operation.
"""
import os
import signal
import stat
import time

DIRECTORY="/var/log/sasd-reopen-lab"
NAME="test.log"
SIZE=64*1024
INITIAL=b"SASD disposable synthetic log record\n"
REOPENED=b"SASD disposable synthetic reopened log record\n"


class Refused(ValueError):
    pass


def require(condition):
    if not condition:
        raise Refused("fixture_precondition_failed")


def pair_identity(first,second,uid,links):
    a,b=os.fstat(first),os.fstat(second)
    require(all(stat.S_ISREG(info.st_mode) and info.st_uid==uid
                and stat.S_IMODE(info.st_mode)==0o600 and info.st_nlink==links
                and info.st_size==SIZE for info in (a,b)))
    require((a.st_dev,a.st_ino)==(b.st_dev,b.st_ino))
    return (a.st_dev,a.st_ino)


def create_pair(directory,record,uid):
    """Exclusive creation, bounded synthetic write, sync, then duplicate.

    If any step fails retain any new file for inspection; never unlink
    or truncate a name to make another attempt succeed.
    """
    info=os.fstat(directory)
    require(stat.S_ISDIR(info.st_mode) and info.st_uid==uid
            and stat.S_IMODE(info.st_mode)==0o700)
    fd=os.open(NAME,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,
               0o600,dir_fd=directory)
    duplicate=None
    try:
        payload=(record*((SIZE+len(record)-1)//len(record)))[:SIZE]
        with os.fdopen(os.dup(fd),"wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        duplicate=os.dup(fd)
        key=pair_identity(fd,duplicate,uid,1)
        current=os.stat(NAME,dir_fd=directory,follow_symlinks=False)
        require(stat.S_ISREG(current.st_mode) and (current.st_dev,current.st_ino)==key
                and current.st_dev==info.st_dev and current.st_nlink==1)
        os.fsync(directory)
        return fd,duplicate
    except BaseException:
        if duplicate is not None:
            os.close(duplicate)
        os.close(fd)
        raise


def prepare_reopen(directory,old,uid):
    """Prepare new descriptors while the old unlinked inode remains held."""
    old_key=pair_identity(*old,uid,0)
    require(old_key[0]==os.fstat(directory).st_dev)
    new=create_pair(directory,REOPENED,uid)
    try:
        require(pair_identity(*new,uid,1)!=old_key
                and pair_identity(*old,uid,0)==old_key)
        current=os.stat(NAME,dir_fd=directory,follow_symlinks=False)
        require(stat.S_ISREG(current.st_mode)
                and (current.st_dev,current.st_ino)==pair_identity(*new,uid,1))
        return new
    except BaseException:
        for fd in new:
            os.close(fd)
        raise


class Request:
    """One consumed request per process lifetime, no retry or queue."""
    def __init__(self):
        self.pending=False
        self.consumed=False

    def receive(self,signum,frame):
        if not self.consumed:
            self.pending=True

    def take(self):
        if not self.pending or self.consumed:
            return False
        self.consumed=True
        self.pending=False
        return True


def main():
    uid=os.geteuid()
    if os.getuid()==0 or uid==0 or os.getuid()!=uid:
        return 3
    directory=os.open(DIRECTORY,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    pair=None
    request=Request()
    try:
        signal.signal(signal.SIGHUP,request.receive)
        pair=create_pair(directory,INITIAL,uid)
        while True:
            if request.take():
                try:
                    new=prepare_reopen(directory,pair,uid)
                except (OSError,ValueError):
                    # Retain old handles and any new artifact. No retry.
                    print("SASD fixture reopen refused or incomplete",flush=True)
                else:
                    old,pair=pair,new
                    for fd in old:
                        os.close(fd)
                    print("SASD fixture descriptors switched",flush=True)
            time.sleep(0.25)
    finally:
        if pair is not None:
            for fd in pair:
                os.close(fd)
        os.close(directory)


if __name__=="__main__":
    raise SystemExit(main())
