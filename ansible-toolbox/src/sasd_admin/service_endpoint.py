"""Internal Linux lab listener evidence, not exclusive ownership attestation.

No network scan, arbitrary process selection, writes, CLI or apply entry.
The fixed lab endpoint is checked in the reader's network namespace;
the observed systemd MainPID must hold the sole observed listener inode.
"""
import os
import re
import sys
import time
from . import apt_target as trust, service_postcheck as post
from . import service_native_review as native

PORT = post.PORT
LOOPBACK = "0100007F"
MAX_TABLE = 512*1024
MAX_ROWS = 4096
MAX_FDS = 256
SOCKET = re.compile(r"socket:\[([1-9][0-9]{0,19})\]\Z")
DECIMAL = re.compile(r"[0-9]{1,20}\Z")


def listeners(raw, ipv6=False):
    """Return internal (family, address, inode) of listeners on fixed port."""
    trust.require(isinstance(raw,bytes) and 0<len(raw)<=MAX_TABLE and raw.isascii(),
                  "invalid_socket_table")
    lines=raw.decode("ascii").splitlines()
    trust.require(len(lines)<=MAX_ROWS+1 and lines[0].split()[:4]==
                  ["sl","local_address","rem_address","st"],"invalid_socket_table")
    found=[]
    length=32 if ipv6 else 8
    for line in lines[1:]:
        fields=line.split()
        trust.require(len(fields)>=10 and re.fullmatch(r"[0-9]+:",fields[0]) is not None
                      and re.fullmatch(r"[A-F0-9]{2}",fields[3]) is not None,
                      "invalid_socket_row")
        local=fields[1].split(":")
        remote=fields[2].split(":")
        for parts in (local,remote):
            trust.require(len(parts)==2 and re.fullmatch(r"[0-9A-F]{"+str(length)+"}",parts[0])
                          and re.fullmatch(r"[0-9A-F]{4}",parts[1]),"invalid_socket_address")
        if int(local[1],16)!=PORT or fields[3]!="0A":
            continue
        inode=fields[9]
        trust.require(DECIMAL.fullmatch(inode) and 0<int(inode)<2**64,
                      "invalid_listener_inode")
        found.append(("ipv6" if ipv6 else "ipv4",local[0],int(inode)))
    return tuple(sorted(found))


def process_start(raw,pid):
    """Field 22 of proc stat; comm may contain spaces and parentheses."""
    trust.require(isinstance(raw,bytes) and 0<len(raw)<=8192,
                  "invalid_process_stat")
    prefix,sep,tail=raw.rpartition(b") ")
    trust.require(bool(sep) and prefix.startswith(str(pid).encode("ascii")+b" ("),
                  "process_identity_mismatch")
    fields=tail.split()
    trust.require(len(fields)>=20 and fields[0] in {b"R",b"S",b"D",b"I"}
                  and re.fullmatch(rb"[0-9]{1,20}",fields[19]) is not None,
                  "process_stat_unavailable")
    start=int(fields[19])
    trust.require(0<start<2**64,"invalid_process_start")
    return start


def bounded_file(path,limit):
    with open(path,"rb") as stream:
        raw=stream.read(limit+1)
    trust.require(0<len(raw)<=limit,"proc_evidence_limit")
    return raw


def table():
    # /proc/net describes the current reader's namespace, not all hosts.
    # Linux proc IPv4 hex rendering uses native byte order; narrow first
    # implementation to little-endian Bookworm lab platforms.
    trust.require(sys.byteorder=="little","unsupported_proc_byte_order")
    return tuple(sorted(listeners(bounded_file("/proc/self/net/tcp",MAX_TABLE))+
                        listeners(bounded_file("/proc/self/net/tcp6",MAX_TABLE),True)))


def namespace(path):
    info=os.stat(path)
    return (info.st_dev,info.st_ino)


def socket_fds(pid):
    """Inspect only the systemd-selected main process; no systemwide FD scan."""
    inodes=set()
    with os.scandir("/proc/"+str(pid)+"/fd") as scan:
        for index,entry in enumerate(scan):
            trust.require(index<MAX_FDS and entry.name.isascii()
                          and entry.name.isdecimal(),"process_fd_limit")
            value=os.readlink(entry.path)
            match=SOCKET.fullmatch(value)
            if match:
                inodes.add(int(match[1]))
    return inodes


def snapshot(pid):
    trust.require(type(pid) is int and 1<=pid<=2**31-1,"invalid_main_pid")
    path="/proc/"+str(pid)
    own=namespace("/proc/self/ns/net")
    other=namespace(path+"/ns/net")
    trust.require(own==other,"network_namespace_mismatch")
    start=process_start(bounded_file(path+"/stat",8192),pid)
    current=table()
    trust.require(len(current)==1 and current[0][:2]==("ipv4",LOOPBACK),
                  "listener_missing_or_ambiguous")
    inode=current[0][2]
    trust.require(inode in socket_fds(pid),"listener_not_held_by_main_pid")
    trust.require(namespace(path+"/ns/net")==other
                  and process_start(bounded_file(path+"/stat",8192),pid)==start,
                  "process_identity_changed")
    return (pid,start,other,inode)


def require_root():
    trust.require(os.getuid()==0 and os.geteuid()==0,"root_required")


def preflight():
    """The port must be unoccupied by TCP listeners before a future start."""
    require_root()
    trust.require(table()==(),"lab_port_already_listening")
    return {"no_listener_observed":True,"endpoint_ownership_verified":False,
            "approval_granted":False,"apply_enabled":False}


def owned_http(limit, *, clock=time.monotonic):
    """Bracket fixed HTTP GET with fresh manager and listener observations.

    The same PID/starttime/namespace/inode must appear on both sides.
    Return only existing HTTP status evidence for the common verifier.
    No imported report or caller-supplied PID/port.
    """
    require_root()
    trust.require(type(limit) is int and 1<=limit<=30,"invalid_endpoint_deadline")
    deadline=clock()+limit
    def remaining():
        left=int(deadline-clock())
        trust.require(left>=1,"endpoint_review_deadline")
        return left
    def state():
        raw=native.post_read(post.STATE_OPERATION,remaining())
        identity=post.healthy_identity(post.decode_state(raw))
        trust.require(identity is not None,"endpoint_service_not_healthy")
        return identity

    before=state()
    first=snapshot(before[1])
    raw=native.post_read(post.FUNCTION_OPERATION,remaining())
    after=state()
    trust.require(after==before,"endpoint_service_instance_changed")
    second=snapshot(after[1])
    trust.require(first==second,"listener_identity_changed")
    remaining()
    # Do not expose proc contents, PID, namespace ID or socket inode.
    post.functional_status(raw)
    return raw


def post_read(operation,limit):
    """Internal future adapter: exact state or ownership-bracketed HTTP."""
    require_root()
    if operation==post.STATE_OPERATION:
        return native.post_read(operation,limit)
    trust.require(operation==post.FUNCTION_OPERATION,"unsupported_endpoint_operation")
    return owned_http(limit)
