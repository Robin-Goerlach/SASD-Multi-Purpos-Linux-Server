"""H15 bounded process-leader FD and mmap evidence for already observed inodes.

No arbitrary target selection, file content access, signals or changes.
Raw process identities, addresses and inode numbers are internal only.
Even two consistent snapshots cannot prove all kernel references absent.
"""
import os
import re
import stat
import time
from . import log_reopen_probe as probe

MAX_PROCESSES=256
MAX_FDS_PER_PROCESS=512
MAX_TOTAL_FDS=8192
MAX_MAP_BYTES=512*1024
MAX_TOTAL_MAP_BYTES=8*1024*1024
MAX_TOTAL_MAP_ROWS=32768
MAX_SECONDS=12
SCOPE="visible_process_leaders_fd_and_maps"
need=probe.need


def process_ids():
    result=set()
    with os.scandir("/proc") as entries:
        for entry in entries:
            if not (entry.name.isascii() and entry.name.isdecimal()):
                continue
            pid=int(entry.name)
            need(0<pid<=2**31-1 and pid not in result)
            result.add(pid)
            need(len(result)<=MAX_PROCESSES)
    return tuple(sorted(result))


def identity(pid):
    with open("/proc/"+str(pid)+"/stat","rb") as stream:
        raw=stream.read(8193)
    head,sep,tail=raw.rpartition(b") ")
    need(0<len(raw)<=8192 and sep and head.startswith(str(pid).encode("ascii")+b" ("))
    fields=tail.split()
    # Other leaders may be stopped or zombies, not only running services.
    need(len(fields)>=20 and fields[0] in {b"R",b"S",b"D",b"I",b"T",b"t",b"Z",b"X",b"P"}
         and re.fullmatch(rb"[0-9]{1,20}",fields[19]))
    start=int(fields[19])
    need(0<start<2**64)
    return start


def parse_maps(raw,keys):
    """Match device major/minor and inode, not paths or the '(deleted)' suffix.

    Mapping rows count VMAs, not unique files or allocated bytes. Path
    bytes may be arbitrary and are never decoded, collected or reported.
    """
    need(isinstance(raw,bytes) and len(raw)<=MAX_MAP_BYTES)
    matches=[]
    lines=raw.splitlines()
    need(len(lines)<=MAX_TOTAL_MAP_ROWS)
    previous_end=0
    for line in lines:
        fields=line.split(None,5)
        need(len(fields)>=5)
        address,perms,offset,device,inode=fields[:5]
        need(re.fullmatch(rb"[0-9a-f]{1,16}-[0-9a-f]{1,16}",address)
             and re.fullmatch(rb"[r-][w-][x-][ps]",perms)
             and re.fullmatch(rb"[0-9a-f]{1,16}",offset)
             and re.fullmatch(rb"[0-9a-f]{1,8}:[0-9a-f]{1,8}",device)
             and re.fullmatch(rb"[0-9]{1,20}",inode))
        start,end=(int(x,16) for x in address.split(b"-"))
        need(previous_end<=start<end)
        previous_end=end
        major,minor=(int(x,16) for x in device.split(b":"))
        number=int(inode)
        if (major,minor,number) in keys:
            matches.append((start,end,perms,offset,major,minor,number))
    return tuple(matches),len(lines)


def snapshot(files,deadline,clock):
    """Two passes are orchestrated by observe; any inaccessible entry fails.

    Query only proc metadata. Do not follow an FD by opening the underlying
    object. os.stat is used to match inode even under a different pathname.
    """
    def guard():
        need(clock()<deadline)

    guard()
    pids=process_ids()
    identities={}
    holders={}
    total_fds=total_maps=total_rows=0
    keys={(os.major(dev),os.minor(dev),ino) for dev,ino in files}
    for pid in pids:
        guard()
        start=identity(pid)
        prefix="/proc/"+str(pid)
        matched=[]
        with os.scandir(prefix+"/fd") as entries:
            for index,entry in enumerate(entries):
                guard()
                total_fds+=1
                need(index<MAX_FDS_PER_PROCESS and total_fds<=MAX_TOTAL_FDS
                     and entry.name.isascii() and entry.name.isdecimal())
                info=os.stat(entry.path)
                key=(info.st_dev,info.st_ino)
                if key in files:
                    need(stat.S_ISREG(info.st_mode) and probe.file_identity(info)==files[key])
                    matched.append((int(entry.name),key))
        guard()
        with open(prefix+"/maps","rb") as stream:
            raw=stream.read(min(MAX_MAP_BYTES,MAX_TOTAL_MAP_BYTES-total_maps)+1)
        total_maps+=len(raw)
        need(total_maps<=MAX_TOTAL_MAP_BYTES)
        mappings,rows=parse_maps(raw,keys)
        total_rows+=rows
        need(total_rows<=MAX_TOTAL_MAP_ROWS)
        need(identity(pid)==start)
        identities[pid]=start
        if matched or mappings:
            holders[pid]=(tuple(sorted(matched)),mappings)
    guard()
    need(process_ids()==pids)
    guard()
    return identities,holders


def summarize(before,after,main_pid,main_count):
    need(before==after)
    identities,holders=before
    need(main_pid in identities and main_pid in holders)
    fds,maps=holders[main_pid]
    need(len(fds)==main_count)
    return {"scope":SCOPE,"scan_status":"observed",
            "observed_process_count":len(identities),
            "holder_process_count":len(holders),
            "main_fd_count":len(fds),"main_mapping_count":len(maps),
            "other_fd_count":sum(len(value[0]) for pid,value in holders.items() if pid!=main_pid),
            "other_mapping_count":sum(len(value[1]) for pid,value in holders.items() if pid!=main_pid),
            "snapshot_unchanged":True}


def observe(*,clock=time.monotonic):
    """Bracket two host-visible scans by the same exact lab inode observation."""
    deadline=clock()+MAX_SECONDS
    report,ident,files=probe.observe_details()
    need(clock()<deadline)
    if not files:
        return report,{"scope":SCOPE,"scan_status":"not_needed_no_matching_inode"}
    first=snapshot(files,deadline,clock)
    second=snapshot(files,deadline,clock)
    final=probe.observe_details()
    need(clock()<deadline and final==(report,ident,files))
    pid=ident[0][0]
    need(first[0].get(pid)==ident[1])
    summary=summarize(first,second,pid,report["matching_descriptors"])
    return report,summary
