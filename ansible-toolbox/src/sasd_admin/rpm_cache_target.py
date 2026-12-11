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
import selectors
import subprocess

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


DNF_CONFIG="/etc/dnf/dnf.conf"
DNF_LAUNCHER="/usr/bin/dnf"
DNF_SCRIPTS={"/usr/bin/dnf","/usr/bin/dnf-3","/usr/bin/dnf4"}
DNF_PYTHON={"/usr/bin/python3","/usr/libexec/platform-python"}
DNF_ENV={"PATH":"/usr/bin:/bin","LC_ALL":"C","HOME":"/"}
DNF_CHILD=r"""
import json
import os
import re
import sys
if os.getuid()==0 or os.geteuid()==0 or not sys.flags.isolated:
    raise SystemExit(3)
import dnf
from dnf.conf import Conf
version=dnf.__version__
if not isinstance(version,str) or not re.fullmatch(r"4\.[0-9]{1,3}\.[0-9]{1,3}",version):
    raise SystemExit(3)
conf=Conf()
conf.read("/etc/dnf/dnf.conf")
if not all(type(getattr(conf,key)) is bool for key in ("plugins","keepcache","cacheonly")):
    raise SystemExit(3)
print(json.dumps({
    "api_version":version,
    "main_config_standard":conf.config_file_path=="/etc/dnf/dnf.conf",
    "cache_standard":conf.cachedir=="/var/cache/dnf",
    "system_cache_standard":conf.system_cachedir=="/var/cache/dnf",
    "installroot_standard":conf.installroot=="/",
    "persistdir_standard":conf.persistdir=="/var/lib/dnf",
    "reposdir_standard":list(conf.reposdir)==["/etc/yum.repos.d"],
    "plugins_enabled":conf.plugins,
    "keepcache":conf.keepcache,
    "cacheonly":conf.cacheonly
},ensure_ascii=True,allow_nan=False))
"""
DNF_FIELDS={"api_version","main_config_standard","cache_standard","system_cache_standard",
            "installroot_standard","persistdir_standard","reposdir_standard",
            "plugins_enabled","keepcache","cacheonly"}


def trusted_read(path,device,limit):
    parent,name=path.rsplit("/",1)
    with directory(parent,device) as fd:
        streamfd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
        with os.fdopen(streamfd,"rb") as stream:
            info=os.fstat(stream.fileno())
            need(stat.S_ISREG(info.st_mode) and info.st_uid==0
                 and not info.st_mode&0o022 and info.st_nlink==1 and info.st_dev==device)
            raw=stream.read(limit+1)
            need(0<len(raw)<=limit and info.st_size==len(raw)
                 and fingerprint(info)==fingerprint(os.fstat(stream.fileno()))
                 and fingerprint(info)==fingerprint(os.stat(name,dir_fd=fd,follow_symlinks=False)))
            return raw,fingerprint(info)


def dnf_main_profile(raw):
    """Narrow static gate before native Conf.read, not a general INI parser.

    Accept one [main] section with simple single-line options. No include,
    continuation, expansion in cache-critical paths, or duplicate keys.
    Values are never returned, logged, executed or used as native argv.
    """
    need(isinstance(raw,bytes) and 0<len(raw)<=16384)
    keys={}
    section=False
    for line in raw.decode("ascii").splitlines():
        stripped=line.strip()
        if not stripped or stripped.startswith(("#",";")):
            continue
        need(line==line.lstrip())
        if stripped=="[main]":
            need(not section)
            section=True
            continue
        key,sep,value=stripped.partition("=")
        key=key.strip()
        value=value.strip()
        need(section and sep and re.fullmatch(r"[a-z][a-z0-9_]{0,63}",key)
             and key not in keys and key!="include" and not value.endswith("\\")
             and all(32<=ord(c)<127 for c in value))
        keys[key]=value
    need(section)
    for key in ("cachedir","system_cachedir","installroot","persistdir","reposdir",
                "config_file_path","pluginpath","pluginconfpath","varsdir"):
        if key in keys:
            need(re.fullmatch(r"[a-zA-Z0-9_./ ,:-]{1,256}",keys[key]))
    return True


def dnf_launcher(device):
    """Observe trusted on-disk wrapper, never run it or infer from OS alone."""
    with directory("/usr/bin",device) as fd:
        entry=os.stat("dnf",dir_fd=fd,follow_symlinks=False)
        need(entry.st_uid==0)
        if stat.S_ISLNK(entry.st_mode):
            link=os.readlink("dnf",dir_fd=fd)
            path=link if link.startswith("/") else "/usr/bin/"+link
        else:
            path=DNF_LAUNCHER
        if path not in DNF_SCRIPTS:
            return None
        raw,info=trusted_read(path,device,32768)
        need(info[2]&0o111)
        need(fingerprint(entry)==fingerprint(os.stat("dnf",dir_fd=fd,follow_symlinks=False)))
    first=raw.split(b"\n",1)[0]
    # Only the known Python launcher family, not a shell or DNF5 ELF.
    if not first.startswith(b"#!"):
        return None
    interpreter=first[2:].decode("ascii").strip()
    if interpreter not in DNF_PYTHON or b"dnf.cli" not in raw:
        return None
    # Interpreter path may be an OS-owned symlink. Restrict its resolved
    # location to the standard system binary directories and trust owner.
    resolved=os.path.realpath(interpreter)
    need(re.fullmatch(r"/usr/(?:bin/python3(?:\.[0-9]+)?|libexec/platform-python(?:[0-9.]*)?)",resolved))
    with directory(resolved.rsplit("/",1)[0],device) as parent:
        executable=os.stat(resolved.rsplit("/",1)[1],dir_fd=parent,follow_symlinks=False)
        need(stat.S_ISREG(executable.st_mode) and executable.st_uid==0
             and not executable.st_mode&0o022 and executable.st_mode&0o111)
    return interpreter,(fingerprint(entry),info,fingerprint(executable))


def dnf_native(interpreter,deadline,clock):
    """Only unprivileged Conf construction/read; no Base, repo or plugin init.

    Isolated interpreter with system site-packages enabled for distro DNF
    bindings; suppress bytecode writes. Installed OS code remains trusted.
    """
    need(interpreter in DNF_PYTHON and os.getuid()!=0 and os.geteuid()!=0)
    end=min(deadline,clock()+4)
    output=bytearray()
    child=subprocess.Popen([interpreter,"-IB","-c",DNF_CHILD],cwd="/",env=DNF_ENV,
                           stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    try:
        with selectors.DefaultSelector() as sel:
            os.set_blocking(child.stdout.fileno(),False)
            sel.register(child.stdout,selectors.EVENT_READ)
            while True:
                left=end-clock()
                need(left>0 and sel.select(left))
                try:
                    chunk=os.read(child.stdout.fileno(),4097-len(output))
                except BlockingIOError:
                    continue
                if not chunk:
                    break
                output.extend(chunk)
                need(len(output)<=4096)
        need(child.wait(timeout=max(0,end-clock()))==0 and clock()<end)
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=0.5)
        child.stdout.close()
    return decode_dnf_native(bytes(output))


def unique(pairs):
    result={}
    for key,value in pairs:
        need(key not in result)
        result[key]=value
    return result


def decode_dnf_native(raw):
    need(isinstance(raw,bytes) and 0<len(raw)<=4096)
    data=json.loads(raw.decode("ascii"),object_pairs_hook=unique)
    need(isinstance(data,dict) and set(data)==DNF_FIELDS
         and isinstance(data["api_version"],str)
         and re.fullmatch(r"4\.[0-9]{1,3}\.[0-9]{1,3}",data["api_version"])
         and all(type(data[k]) is bool for k in DNF_FIELDS-{"api_version"}))
    return data


def dnf_configuration(device,deadline,clock):
    """Observe selected library values twice, bracketed by trusted files."""
    try:
        need(clock()<deadline)
        launcher=dnf_launcher(device)
        if launcher is None:
            return {"state":"unsupported_launcher"},None
        raw,identity=trusted_read(DNF_CONFIG,device,16384)
        dnf_main_profile(raw)
        interpreter=launcher[0]
        observed=dnf_native(interpreter,deadline,clock)
        need(trusted_read(DNF_CONFIG,device,16384)==(raw,identity)
             and dnf_launcher(device)==launcher and clock()<deadline)
        return {"state":"observed",**observed},(launcher,identity,raw)
    except (OSError,ValueError,TypeError,OverflowError,RecursionError,subprocess.TimeoutExpired):
        return {"state":"unavailable"},None


ZYPP_MAIN=("/etc/zypp/zypp.conf","/usr/etc/zypp/zypp.conf")
ZYPP_CLIENT=("/etc/zypp/zypper.conf","/usr/etc/zypp/zypper.conf")
ZYPP_DROPINS=("/etc/zypp/zypp.conf.d","/usr/etc/zypp/zypp.conf.d",
              "/etc/zypp/zypper.conf.d","/usr/etc/zypp/zypper.conf.d")
ZYPP_DEFAULTS={"cachedir":"/var/cache/zypp","metadatadir":"/var/cache/zypp/raw",
               "solvfilesdir":"/var/cache/zypp/solv","packagesdir":"/var/cache/zypp/packages",
               "configdir":"/etc/zypp","reposdir":"/etc/zypp/repos.d",
               "servicesdir":"/etc/zypp/services.d","varsdir":"/etc/zypp/vars.d",
               "vendordir":"/etc/zypp/vendors.d"}
ZYPP_FLAGS={key+"_standard" for key in ZYPP_DEFAULTS}
ZYPP_CONFIG_LIMIT=64*1024
ZYPP_DROPIN_LIMIT=64


def zypp_parse(raw,*,main_only):
    """Selected static INI profile, not a replacement for libzypp parsing.

    No expansion, includes, duplicate keys, inline comments or multiline
    settings. Unrelated well-formed main values are not interpreted.
    """
    need(isinstance(raw,bytes) and 0<len(raw)<=ZYPP_CONFIG_LIMIT)
    sections={}
    current=None
    for line in raw.decode("utf-8").splitlines():
        stripped=line.strip()
        if not stripped or stripped.startswith(("#",";")):
            continue
        need(line==line.lstrip())
        if re.fullmatch(r"\[[A-Za-z0-9_.-]{1,64}\]",stripped):
            current=stripped[1:-1]
            need(current.lower() not in sections and (not main_only or current=="main"))
            sections[current.lower()]={}
            continue
        key,sep,value=stripped.partition("=")
        key=key.strip()
        value=value.strip()
        need(current is not None and sep and re.fullmatch(r"[A-Za-z0-9_.-]{1,128}",key)
             and key.lower() not in sections[current.lower()]
             and "include" not in key.lower() and not value.endswith("\\")
             and all(32<=ord(c)<127 for c in value) and "#" not in value and ";" not in value)
        sections[current.lower()][key.lower()]=value
    if main_only:
        need(set(sections)=={"main"})
    return sections


def zypp_selected_paths(raw):
    """Compare explicit literal paths or documented dependent defaults.

    If a parent differs, omitted child options cannot be reported as
    standard. No custom path is ever accessed using a config value.
    """
    options=zypp_parse(raw,main_only=True)["main"]
    for key in ZYPP_DEFAULTS:
        if key in options:
            need(re.fullmatch(r"/[A-Za-z0-9_./-]{1,255}",options[key])
                 and all(part not in {"",".",".."} for part in options[key][1:].split("/")))
    values={}
    for key,default in ZYPP_DEFAULTS.items():
        parent="cachedir" if key in {"metadatadir","solvfilesdir","packagesdir"} else (
            "configdir" if key in {"reposdir","servicesdir","varsdir","vendordir"} else None)
        value=options.get(key,default)
        values[key+"_standard"]=(value==default and (key in options or parent is None
                                                        or values[parent+"_standard"]))
    return values


def optional_trusted(path,device):
    try:
        return trusted_read(path,device,ZYPP_CONFIG_LIMIT)
    except FileNotFoundError:
        return None


def dropin_snapshot(path,device,deadline,clock):
    """Inventory names/metadata only. Any entry requires later review."""
    try:
        with directory(path,device) as fd:
            before=fingerprint(os.fstat(fd))
            entries=[]
            with os.scandir(fd) as iterator:
                for entry in iterator:
                    need(clock()<deadline and len(entries)<ZYPP_DROPIN_LIMIT)
                    entries.append((entry.name,fingerprint(entry.stat(follow_symlinks=False))))
            need(fingerprint(os.fstat(fd))==before)
            return before,tuple(sorted(entries))
    except FileNotFoundError:
        # A disappearing entry is not equivalent to an absent directory.
        try:
            with directory(path,device):
                pass
        except FileNotFoundError:
            return None
        raise Unknown()


def zypp_launcher(device):
    """Observe ELF header and trusted metadata; do not execute the binary."""
    with directory("/usr/bin",device) as fd:
        child=os.open("zypper",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
        with os.fdopen(child,"rb") as stream:
            info=os.fstat(stream.fileno())
            need(stat.S_ISREG(info.st_mode) and info.st_uid==0
                 and not info.st_mode&0o022 and info.st_mode&0o111
                 and info.st_nlink==1 and info.st_dev==device)
            header=stream.read(4)
            identity=fingerprint(info)
            need(identity==fingerprint(os.fstat(stream.fileno()))
                 and identity==fingerprint(os.stat("zypper",dir_fd=fd,follow_symlinks=False)))
            return identity if header==b"\x7fELF" else None


def zypp_retention_marker(device):
    """Record the fixed package-cache preservation marker, not its contents."""
    with directory(PROFILES["zypper"][2],device) as fd:
        try:
            return fingerprint(os.stat(".no_auto_prune",dir_fd=fd,follow_symlinks=False))
        except FileNotFoundError:
            return None


def zypp_configuration(device,deadline,clock):
    """Static system/vendor evidence; never invoke Zypper or libzypp."""
    try:
        need(clock()<deadline)
        launcher=zypp_launcher(device)
        if launcher is None:
            return {"state":"unsupported_launcher"},None
        main=tuple(optional_trusted(path,device) for path in ZYPP_MAIN)
        client=tuple(optional_trusted(path,device) for path in ZYPP_CLIENT)
        layers=tuple(dropin_snapshot(path,device,deadline,clock) for path in ZYPP_DROPINS)
        marker=zypp_retention_marker(device)
        env=any(key.startswith(("ZYPP_","ZYPPER_")) for key in os.environ)
        snapshot=(launcher,main,client,layers,marker,env)
        need(clock()<deadline)
        if (sum(item is not None for item in main)!=1
                or sum(item is not None for item in client)>1
                or any(item is not None and item[1] for item in layers)):
            return {"state":"unreviewed_layers"},snapshot
        index=0 if main[0] is not None else 1
        flags=zypp_selected_paths(main[index][0])
        client_active=any(any(zypp_parse(item[0],main_only=False).values())
                          for item in client if item is not None)
        need(clock()<deadline)
        return {"state":"observed","main_source":"system" if index==0 else "vendor",
                **flags,"client_settings_present":client_active,
                "environment_override_present":env,"retention_marker_present":marker is not None,
                "native_version_verified":False},snapshot
    except (OSError,ValueError,TypeError,OverflowError,RecursionError):
        return {"state":"unavailable"},None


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
    configuration=dnf_configuration if provider=="dnf" else zypp_configuration
    config=configuration(dev,deadline,clock)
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
    need(configuration(dev,deadline,clock)==config)
    need(clock()<deadline and os.stat("/").st_dev==dev
         and read("/proc/self/mountinfo",512*1024)==mounts
         and read("/etc/os-release",16384)==first)
    report={"schema_version":1,"provider":provider,"state":"observed",
            "root_filesystem":fs,"root_available_bytes":available,**a[0],
            "fixed_path_observed":True,"effective_configuration_verified":False,
            "native_lock_verified":False,"reclaimable_bytes_verified":False}
    report[provider+"_configuration"]=config[0]
    return report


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
