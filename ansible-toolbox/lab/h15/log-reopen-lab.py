#!/usr/bin/python3 -IS
"""Disposable H15 fixture. Creates a new synthetic file, never overwrites."""
import os
import stat
import time

DIRECTORY="/var/log/sasd-reopen-lab"
NAME="test.log"
SIZE=64*1024


def main():
    if os.getuid()==0 or os.geteuid()==0:
        return 3
    directory=os.open(DIRECTORY,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        info=os.fstat(directory)
        if info.st_uid!=os.geteuid() or stat.S_IMODE(info.st_mode)!=0o700:
            return 3
        # A previous fixture or unrelated file must not be overwritten.
        fd=os.open(NAME,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,
                   0o600,dir_fd=directory)
        try:
            data=b"SASD disposable synthetic log record\n"
            payload=(data*((SIZE+len(data)-1)//len(data)))[:SIZE]
            # Bounded write, no ongoing disk growth.
            with os.fdopen(os.dup(fd),"wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            duplicate=os.dup(fd)
            try:
                # The lab operator can unlink the synthetic name manually.
                # Two descriptors retain one inode until the process exits.
                while True:
                    time.sleep(1)
            finally:
                os.close(duplicate)
        finally:
            os.close(fd)
    finally:
        os.close(directory)


if __name__=="__main__":
    raise SystemExit(main())
