"""Disposable synthetic log writer; never install on a real service host."""
import os
import signal
import stat
import sys
import time

LOG = '/var/log/sasd-lab-reopen/fixture.log'
FD = 3
MARKER = b'SASD synthetic fixture\n'


def open_log(path):
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if not (stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                and info.st_uid == os.geteuid() and info.st_gid == os.getegid()
                and stat.S_IMODE(info.st_mode) == 0o600):
            raise ValueError('unexpected fixture log metadata')
        return fd
    except BaseException:
        os.close(fd)
        raise


def run(path=LOG):
    reopen = False

    def request_reopen(_signum, _frame):
        nonlocal reopen
        reopen = True

    signal.signal(signal.SIGHUP, request_reopen)
    fd = open_log(path)
    if fd != FD:
        os.dup2(fd, FD, inheritable=False)
        os.close(fd)
    try:
        while True:
            if reopen:
                reopen = False
                new = None
                try:
                    old_info = os.fstat(FD)
                    new = open_log(path)
                    new_info = os.fstat(new)
                    if (old_info.st_nlink != 0 or old_info.st_dev != new_info.st_dev
                            or old_info.st_ino == new_info.st_ino):
                        raise ValueError('not a deleted log with distinct same-device replacement')
                    os.dup2(new, FD, inheritable=False)
                except (OSError, ValueError):
                    print('fixture reopen rejected', file=sys.stderr, flush=True)
                finally:
                    if new is not None:
                        os.close(new)
            if os.write(FD, MARKER) != len(MARKER):
                raise OSError('short fixture write')
            time.sleep(0.25)
    finally:
        os.close(FD)


if __name__ == '__main__':
    run()
