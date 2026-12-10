"""Fixed H15 target probe, stdlib-only; no file content reads or changes."""
import json
import os
import re
import stat
import subprocess
import selectors
import time
import sys

UNIT="sasd-log-reopen-lab.service"
LOG="/var/log/sasd-reopen-lab/test.log"
PROPERTIES=("Id","LoadState","ActiveState","SubState","MainPID","InvocationID","NeedDaemonReload")
MAX_FDS=256
MAX_BYTES=2**63-1
ENV={"PATH":"/usr/bin:/bin","LC_ALL":"C","HOME":"/","SYSTEMD_PAGER":"cat","SYSTEMD_COLORS":"0"}


class Unknown(ValueError):
    pass


def need(condition):
    if not condition:
        raise Unknown("incomplete_observation")


def manager_output():
    """Fixed query with a bounded merged stream and monotonic deadline."""
    argv=["/usr/bin/systemctl","--no-pager","--all","show",
          "--property="+",".join(PROPERTIES),"--",UNIT]
    deadline=time.monotonic()+5
    output=bytearray()
    child=subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT,env=ENV,cwd="/")
    try:
        with selectors.DefaultSelector() as selector:
            os.set_blocking(child.stdout.fileno(),False)
            selector.register(child.stdout,selectors.EVENT_READ)
            while True:
                left=deadline-time.monotonic()
                need(left>0 and selector.select(left))
                try:
                    chunk=os.read(child.stdout.fileno(),8193-len(output))
                except BlockingIOError:
                    continue
                if not chunk:
                    break
                output.extend(chunk)
                need(len(output)<=8192)
        need(child.wait(timeout=max(0,deadline-time.monotonic()))==0)
        need(time.monotonic()<deadline and output)
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=0.5)
        child.stdout.close()
    return bytes(output)


def manager():
    # Any warning or extra field in the merged stream denies the observation.
    values={}
    for line in manager_output().decode("ascii").splitlines():
        if not line:
            continue
        key,sep,value=line.partition("=")
        need(bool(sep) and key in PROPERTIES and key not in values)
        values[key]=value
    need(set(values)==set(PROPERTIES) and values["Id"]==UNIT
         and values["LoadState"]=="loaded" and values["ActiveState"]=="active"
         and values["SubState"]=="running" and values["NeedDaemonReload"]=="no"
         and re.fullmatch(r"[0-9]{1,10}",values["MainPID"])
         and re.fullmatch(r"[0-9a-f]{32}",values["InvocationID"])
         and values["InvocationID"]!="0"*32)
    pid=int(values["MainPID"])
    need(0<pid<=2**31-1)
    return pid,values["InvocationID"]


def starttime(pid):
    with open("/proc/"+str(pid)+"/stat","rb") as stream:
        raw=stream.read(8193)
    head,sep,tail=raw.rpartition(b") ")
    need(0<len(raw)<=8192 and sep and head.startswith(str(pid).encode("ascii")+b" ("))
    fields=tail.split()
    need(len(fields)>=20 and fields[0] in {b"R",b"S",b"D",b"I"}
         and re.fullmatch(rb"[0-9]{1,20}",fields[19]))
    result=int(fields[19])
    need(0<result<2**64)
    return result


def file_identity(info):
    need(stat.S_ISREG(info.st_mode) and info.st_nlink==0
         and 0<=info.st_size<=MAX_BYTES and 0<=info.st_blocks<=MAX_BYTES//512
         and info.st_ino>0)
    return (info.st_dev,info.st_ino,info.st_size,info.st_blocks*512)


def scan(pid,root_device):
    """Stat proc FD links only; never open a referenced log or read its data."""
    matches={}
    descriptors=0
    with os.scandir("/proc/"+str(pid)+"/fd") as entries:
        for index,entry in enumerate(entries):
            need(index<MAX_FDS and entry.name.isascii() and entry.name.isdecimal())
            name=os.readlink(entry.path)
            # Ignore all other descriptor paths and never emit them.
            if name!=LOG+" (deleted)":
                continue
            info=os.stat(entry.path)
            key=file_identity(info)
            need(key[0]==root_device and os.readlink(entry.path)==name
                 and file_identity(os.stat(entry.path))==key)
            previous=matches.setdefault(key[:2],key)
            need(previous==key)
            descriptors+=1
    return matches,descriptors


def observe_details():
    """Internal identity and inode keys; never serialized by the public probe."""
    first=manager()
    pid=first[0]
    start=starttime(pid)
    # Restrict estimates to the same mount and network-independent PID
    # context; do not identify arbitrary filesystems by pathname alone.
    own=os.stat("/proc/self/ns/mnt")
    target=os.stat("/proc/"+str(pid)+"/ns/mnt")
    need((own.st_dev,own.st_ino)==(target.st_dev,target.st_ino))
    device=os.stat("/").st_dev
    a,afd=scan(pid,device)
    b,bfd=scan(pid,device)
    last=manager()
    target_after=os.stat("/proc/"+str(pid)+"/ns/mnt")
    need(first==last and starttime(pid)==start and a==b and afd==bfd
         and os.stat("/").st_dev==device
         and (target_after.st_dev,target_after.st_ino)==(target.st_dev,target.st_ino))
    logical=sum(row[2] for row in a.values())
    allocated=sum(row[3] for row in a.values())
    need(logical<=MAX_BYTES and allocated<=MAX_BYTES)
    report={"schema_version":1,"unit":UNIT,"observation_complete":True,
            "matching_descriptors":afd,"unique_unlinked_files":len(a),
            "logical_bytes":logical,"allocated_bytes":allocated}
    return report,(first,start,device,(target.st_dev,target.st_ino)),a


def observe():
    return observe_details()[0]


def main():
    if len(sys.argv)!=1:
        return 3
    try:
        report=observe()
    except (OSError,ValueError,UnicodeError,subprocess.TimeoutExpired,OverflowError):
        # No raw stderr, names, process IDs, inode numbers or private paths.
        report={"schema_version":1,"unit":UNIT,"observation_complete":False}
    print(json.dumps(report,ensure_ascii=True))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
