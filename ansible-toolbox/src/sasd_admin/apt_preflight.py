"""Fixed target-side APT cache observation and conservative controller decision.

No sudo, deletion, package changes, lock acquisition or shell evaluation.
The embedded program is invoked only by the internal maintenance probe.
"""
import json
from . import inventory, remote

ID = "maintain/filesystem/apt-cache-cleanup"
FIELDS = {"state", "root_available_bytes", "root_filesystem", "standard_cache",
          "same_root_mount", "writable_mount", "trusted_cache_directory",
          "package_count", "package_allocated_bytes", "unexpected_entries",
          "partial_inspected"}

TARGET = r"""
import json, os, re, stat, subprocess
from pathlib import Path

CACHE = "/var/cache/apt/archives"
MAX_ENTRIES = 4096
MAX_MOUNTINFO = 512 * 1024
APT_CONFIG = "/usr/bin/apt-config"
ENV = {"PATH":"/usr/bin:/bin","LC_ALL":"C","HOME":"/"}

def mount_evidence(text):
    roots = []
    other = False
    for line in text.splitlines():
        left, sep, right = line.partition(" - ")
        a,b = left.split(),right.split()
        if not sep or len(a)<6 or len(b)<3:
            raise ValueError()
        path=a[4]
        if path=="/":
            roots.append((b[0], a[5], b[2]))
        elif CACHE.startswith(path.rstrip("/")+"/") or path==CACHE or path.startswith(CACHE+"/"):
            other=True
    if len(roots)!=1:
        raise ValueError()
    fs, flags, super_flags=roots[0]
    return fs, not other, "rw" in flags.split(",") and "rw" in super_flags.split(",")

def directory(path):
    info=os.lstat(path)
    return stat.S_ISDIR(info.st_mode) and info.st_uid==0 and not info.st_mode & 0o022

def apt_config():
    # apt-config emits a shell assignment: compare exact bytes, never eval.
    # Outer fixed GNU timeout bounds this subprocess and the target probe.
    with subprocess.Popen([APT_CONFIG,"shell","ARCHIVES","Dir::Cache::archives/d"],
                          env=ENV,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT) as child:
        raw=child.stdout.read(4097)
        if len(raw)>4096:
            child.kill()
            child.wait()
            raise ValueError()
        if child.wait()!=0:
            raise ValueError()
    return raw in (b"ARCHIVES='/var/cache/apt/archives/'\n",
                   b"ARCHIVES='/var/cache/apt/archives'\n")

def observe():
    # Supported initial native provider is Debian 12/13; derivatives are not assumed.
    with open("/etc/os-release","rb") as stream:
        release=stream.read(16385)
    if len(release)>16384:
        raise ValueError()
    lines=release.decode("ascii").splitlines()
    if not any(x in lines for x in ("ID=debian", 'ID="debian"')) or not any(
            x in lines for x in ('VERSION_ID="12"','VERSION_ID="13"',"VERSION_ID=12","VERSION_ID=13")):
        return {"state":"unsupported"}
    with open("/proc/self/mountinfo","rb") as stream:
        raw=stream.read(MAX_MOUNTINFO+1)
    if len(raw)>MAX_MOUNTINFO:
        raise ValueError()
    fs,same,writable=mount_evidence(raw.decode("ascii"))
    root=os.stat("/")
    vfs=os.statvfs("/")
    available=vfs.f_bavail*vfs.f_frsize
    standard=apt_config()
    trusted=all(directory(path) for path in ("/","/var","/var/cache","/var/cache/apt",CACHE))
    same=same and trusted and os.stat(CACHE).st_dev==root.st_dev
    count=0
    allocated=0
    unexpected=0
    partial=False
    if standard and trusted and same and writable and fs in ("ext4","xfs"):
        # Nonrecursive: do not enter partial (normally _apt-owned 0700).
        # Count only singly-linked regular .deb files; no filename output.
        with os.scandir(CACHE) as entries:
            for index,entry in enumerate(entries):
                if index>=MAX_ENTRIES:
                    raise ValueError()
                info=entry.stat(follow_symlinks=False)
                if entry.name=="partial" and stat.S_ISDIR(info.st_mode):
                    continue
                if entry.name=="lock" and stat.S_ISREG(info.st_mode) and info.st_nlink==1:
                    continue
                if (entry.name.endswith(".deb") and stat.S_ISREG(info.st_mode)
                        and info.st_nlink==1 and info.st_uid==0 and not info.st_mode&0o022
                        and info.st_dev==root.st_dev):
                    count+=1
                    allocated+=info.st_blocks*512
                else:
                    unexpected+=1
    return {"state":"observed","root_available_bytes":available,"root_filesystem":fs,
            "standard_cache":standard,"same_root_mount":same,"writable_mount":writable,
            "trusted_cache_directory":trusted,"package_count":count,
            "package_allocated_bytes":allocated,"unexpected_entries":unexpected,
            "partial_inspected":partial}

if __name__=="__main__":
    try:
        print(json.dumps(observe(),ensure_ascii=True))
    except (OSError,ValueError,UnicodeError,OverflowError):
        print('{"state":"unavailable"}')
"""


def need(condition):
    if not condition:
        raise remote.RemoteError("Invalid APT preflight evidence; raw output withheld.")


def decode(raw):
    need(isinstance(raw,str) and 0<len(raw)<=16384)
    try:
        data=json.loads(raw,object_pairs_hook=inventory.unique_json)
    except (ValueError,RecursionError,inventory.InventoryError) as exc:
        raise remote.RemoteError("Invalid APT preflight evidence.") from exc
    need(isinstance(data,dict) and isinstance(data.get("state"),str))
    if data["state"] in {"unsupported","unavailable"}:
        need(set(data)=={"state"})
        return data
    need(set(data)==FIELDS and data["state"]=="observed")
    need(isinstance(data["root_filesystem"],str) and 0<len(data["root_filesystem"])<=64
         and data["root_filesystem"].isascii() and data["root_filesystem"].isprintable())
    for key in ("standard_cache","same_root_mount","writable_mount","trusted_cache_directory","partial_inspected"):
        need(type(data[key]) is bool)
    for key in ("root_available_bytes","package_allocated_bytes","package_count","unexpected_entries"):
        need(type(data[key]) is int and 0<=data[key]<2**64)
    need(data["package_count"]+data["unexpected_entries"]<=4096
         and data["partial_inspected"] is False
         and (data["package_count"]!=0 or data["package_allocated_bytes"]==0))
    return data


def assess(data, constraints):
    """Observation classification, not authorization or a cleanup promise."""
    if data["state"]!="observed":
        return {"decision":"unknown","blockers":[data["state"]],"observation":data}
    blockers=[]
    if data["root_filesystem"] not in {"ext4","xfs"}:
        blockers.append("unsupported_root_filesystem")
    for key in ("standard_cache","same_root_mount","writable_mount","trusted_cache_directory"):
        if not data[key]:
            blockers.append(key+"_not_established")
    if data["unexpected_entries"]:
        blockers.append("unexpected_cache_entries")
    if blockers:
        decision="blocked"
    elif data["root_available_bytes"]>constraints["trigger_max_available_bytes"]:
        decision="not_needed"
    elif data["package_count"]==0 or data["package_allocated_bytes"]==0:
        decision="no_visible_reclaimable_packages"
    else:
        decision="candidate"
    return {"decision":decision,"blockers":blockers,"observation":data,
            "required_min_available_bytes":constraints["required_min_available_bytes"],
            "estimated_visible_allocated_bytes":data["package_allocated_bytes"],
            "reclaimable_bytes_verified":False}


def run(target, constraints, timeout):
    result=remote.ansible_probe(target,"maintenance.apt-preflight",timeout)
    if result["exit_code"]!=0:
        code=6 if result.get("data",{}).get("rc")==124 else result["exit_code"]
        return {"status":"error","exit_code":code,"data":{"decision":"unknown","blockers":["probe_failed"]}}
    native=result.get("data",{})
    need(isinstance(native,dict) and isinstance(native.get("stderr",""),str))
    if native.get("stderr","").strip():
        return {"status":"error","exit_code":7,"data":{"decision":"unknown","blockers":["native_warning"]}}
    data=assess(decode(native.get("stdout")),constraints)
    decision=data["decision"]
    return {"status":"planned" if decision=="candidate" else "not_needed" if decision=="not_needed" else "blocked",
            "exit_code":0 if decision in {"candidate","not_needed"} else 5 if decision=="unknown" else 7,
            "data":data}


def postcondition(before, after, required_minimum, native_completed):
    """Pure future result classification; no proof of causality or execution."""
    for value in (before,after,required_minimum):
        need(type(value) is int and 0<=value<2**64)
    need(type(native_completed) is bool)
    return {"observed_delta_bytes":after-before,"condition_met":after>=required_minimum,
            "native_completed":native_completed,
            "result":"unknown" if not native_completed else "condition_met" if after>=required_minimum
                     else "no_improvement" if after<=before else "insufficient_improvement"}
