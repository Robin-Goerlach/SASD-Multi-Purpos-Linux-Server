"""Fixed-path, metadata-only RPM cache observations; no package-manager execution.

Provider selection is explicit. Paths are observation scopes, NOT proof
of effective configuration or permission to delete. No paths or names
from the target are exported.
"""
from contextlib import contextmanager
import json
import os
import re
import stat
import sys
import time

PROFILES={
    "dnf":("rocky",("8","9","10"),"/var/cache/dnf"),
    "zypper":("opensuse-leap",("15.6","16.0"),"/var/cache/zypp/packages"),
}
MAX_ENTRIES=4096
MAX_DEPTH=5
MAX_BYTES=2**63-1
MAX_SECONDS=12
DIR_FLAGS=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW


class Unknown(ValueError):
    pass


def need(condition):
    if not condition:
        raise Unknown()


def read(path,limit):
    with open(path,"rb") as stream:
        raw=stream.read(limit+1)
    need(0<len(raw)<=limit)
    return raw


def release(raw):
    values={}
    for line in raw.decode("ascii").splitlines():
        key,sep,value=line.partition("=")
        if key not in {"ID","VERSION_ID"}:
            continue
        need(sep and key not in values)
        if value.startswith('"') and value.endswith('"'):
            value=value[1:-1]
        need(re.fullmatch(r"[a-zA-Z0-9_.-]{1,64}",value))
        values[key]=value
    need(set(values)=={"ID","VERSION_ID"})
    return values["ID"],values["VERSION_ID"]


def mount_layout(raw,path):
    """Reject nested mounts/binds, including mounts on ancestors of scope."""
    root=[]
    other=False
    for line in raw.decode("ascii").splitlines():
        left,sep,right=line.partition(" - ")
        a,b=left.split(),right.split()
        need(sep and len(a)>=6 and len(b)>=3)
        mount=a[4]
        if mount=="/":
            root.append((b[0],a[5],b[2]))
        elif path.startswith(mount.rstrip("/")+"/") or mount==path or mount.startswith(path+"/"):
            other=True
    need(len(root)==1)
    fs,flags,superflags=root[0]
    need(re.fullmatch(r"[a-zA-Z0-9_.-]{1,64}",fs))
    return fs,not other,"rw" in flags.split(",") and "rw" in superflags.split(",")


def trusted_dir(info,device):
    return stat.S_ISDIR(info.st_mode) and info.st_uid==0 and not info.st_mode&0o022 and info.st_dev==device


@contextmanager
def directory(path,device):
    fd=os.open("/",DIR_FLAGS)
    try:
        need(trusted_dir(os.fstat(fd),device))
        for part in path.split("/")[1:]:
            need(part and part not in {".",".."})
            child=os.open(part,DIR_FLAGS,dir_fd=fd)
            os.close(fd)
            fd=child
            need(trusted_dir(os.fstat(fd),device))
        yield fd
    finally:
        os.close(fd)


def fingerprint(info):
    return (info.st_dev,info.st_ino,info.st_mode,info.st_uid,info.st_nlink,
            info.st_size,info.st_blocks,info.st_mtime_ns,info.st_ctime_ns)


def scan(fd,provider,device,deadline,clock=time.monotonic):
    """DNF: repo/packages subtrees only; Zypper: package tree only.

    Metadata outside DNF packages directories is ignored. Inside scope,
    unexpected files, symlinks, hardlinks or unsafe directories block
    review; no following links and no package payload reads.
    """
    need(provider in PROFILES)
    seen=set()
    files={}
    count=unexpected=0

    def guard():
        need(clock()<deadline)

    def visit(folder,depth,inside):
        nonlocal count,unexpected
        guard()
        before=os.fstat(folder)
        need(trusted_dir(before,device))
        key=(before.st_dev,before.st_ino)
        need(key not in seen and depth<=MAX_DEPTH)
        seen.add(key)
        with os.scandir(folder) as entries:
            for entry in entries:
                guard()
                count+=1
                need(count<=MAX_ENTRIES)
                info=entry.stat(follow_symlinks=False)
                # DNF top-level repo directory, then exact "packages".
                if provider=="dnf" and not inside:
                    if depth==0:
                        descend=stat.S_ISDIR(info.st_mode)
                    else:
                        descend=entry.name=="packages"
                    if not descend:
                        continue
                    next_inside=depth==1
                else:
                    descend=stat.S_ISDIR(info.st_mode)
                    next_inside=True
                    if not descend:
                        if (stat.S_ISREG(info.st_mode) and info.st_uid==0
                                and not info.st_mode&0o022 and info.st_nlink==1
                                and info.st_dev==device and entry.name.endswith(".rpm")
                                and 0<=info.st_size<=MAX_BYTES
                                and 0<=info.st_blocks<=MAX_BYTES//512):
                            identity=(info.st_dev,info.st_ino)
                            need(identity not in files)
                            files[identity]=fingerprint(info)
                            need(fingerprint(entry.stat(follow_symlinks=False))==files[identity])
                        else:
                            unexpected+=1
                        continue
                need(depth<MAX_DEPTH)
                if not trusted_dir(info,device):
                    unexpected+=1
                    continue
                child=os.open(entry.name,DIR_FLAGS,dir_fd=folder)
                try:
                    need(fingerprint(os.fstat(child))==fingerprint(info))
                    visit(child,depth+1,next_inside)
                    need(fingerprint(os.stat(entry.name,dir_fd=folder,follow_symlinks=False))==fingerprint(info))
                finally:
                    os.close(child)
        need(fingerprint(os.fstat(folder))==fingerprint(before))
    visit(fd,0,provider=="zypper")
    guard()
    allocated=sum(row[6]*512 for row in files.values())
    need(allocated<=MAX_BYTES)
    return {"package_count":len(files),"package_allocated_bytes":allocated,
            "unexpected_entries":unexpected,"entries_examined":count},files


def observe(provider,*,clock=time.monotonic):
    need(provider in PROFILES)
    expected,versions,path=PROFILES[provider]
    deadline=clock()+MAX_SECONDS
    first=read("/etc/os-release",16384)
    os_id,version=release(first)
    supported=(version.split(".")[0] in versions if provider=="dnf" else version in versions)
    if os_id!=expected or not supported:
        return {"schema_version":1,"provider":provider,"state":"unsupported"}
    mounts=read("/proc/self/mountinfo",512*1024)
    fs,same,writable=mount_layout(mounts,path)
    if not same or not writable:
        return {"schema_version":1,"provider":provider,"state":"layout_blocked"}
    dev=os.stat("/").st_dev
    with directory(path,dev) as fd:
        first_stat=fingerprint(os.fstat(fd))
        a=scan(fd,provider,dev,deadline,clock)
        b=scan(fd,provider,dev,deadline,clock)
        need(a==b and fingerprint(os.fstat(fd))==first_stat)
        with directory(path,dev) as again:
            need(fingerprint(os.fstat(again))==first_stat)
        root=os.statvfs("/")
        local=os.fstatvfs(fd)
        need((root.f_fsid,root.f_frsize,root.f_blocks)==(local.f_fsid,local.f_frsize,local.f_blocks)
             and root.f_frsize>0 and 0<=root.f_bavail<=root.f_blocks)
        available=root.f_bavail*root.f_frsize
        need(0<=available<=MAX_BYTES)
    need(clock()<deadline and os.stat("/").st_dev==dev
         and read("/proc/self/mountinfo",512*1024)==mounts
         and read("/etc/os-release",16384)==first)
    return {"schema_version":1,"provider":provider,"state":"observed",
            "root_filesystem":fs,"root_available_bytes":available,**a[0],
            "fixed_path_observed":True,"effective_configuration_verified":False,
            "native_lock_verified":False,"reclaimable_bytes_verified":False}


def main():
    if len(sys.argv)!=2 or sys.argv[1] not in PROFILES:
        return 3
    provider=sys.argv[1]
    try:
        data=observe(provider)
    except (OSError,ValueError,TypeError,OverflowError,RecursionError):
        data={"schema_version":1,"provider":provider,"state":"unavailable"}
    print(json.dumps(data,ensure_ascii=True,allow_nan=False))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
