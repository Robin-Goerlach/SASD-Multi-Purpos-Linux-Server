#!/usr/bin/python3 -IS
import json, os, re, stat, subprocess, selectors, time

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

def bounded_config(*arguments):
    """Fixed apt-config invocation; bounded bytes and monotonic deadline."""
    deadline=time.monotonic()+5
    with subprocess.Popen([APT_CONFIG,*arguments],env=ENV,cwd="/",
                          stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT) as child:
        output=bytearray()
        try:
            with selectors.DefaultSelector() as selector:
                os.set_blocking(child.stdout.fileno(),False)
                selector.register(child.stdout,selectors.EVENT_READ)
                while True:
                    remaining=deadline-time.monotonic()
                    if remaining<=0 or not selector.select(remaining):
                        raise ValueError("APT configuration observation timeout")
                    try:
                        chunk=os.read(child.stdout.fileno(),4097-len(output))
                    except BlockingIOError:
                        continue
                    if not chunk:
                        break
                    output.extend(chunk)
                    if len(output)>4096:
                        raise ValueError("APT configuration observation oversized")
            if child.wait(timeout=max(0,deadline-time.monotonic()))!=0:
                raise ValueError("APT configuration observation failed")
        except subprocess.TimeoutExpired as exc:
            raise ValueError("APT configuration observation timeout") from exc
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
    return bytes(output)

def apt_config():
    # Compare exact shell assignment, never evaluate it.
    raw=bounded_config("shell","ARCHIVES","Dir::Cache::archives/d")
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


# SASD_ROOT_CHECK_SECTION
# Only this separately installed, administrator-reviewed file contains the
# root-side code. The unprivileged Ansible probe receives the prefix only.
from contextlib import contextmanager, ExitStack
from datetime import datetime, timedelta, timezone
import errno
import hashlib
import fcntl
import signal
import sys

VERSION="0.31.3"
INSTALLED="/usr/local/libexec/sasd/apt-cache-check"
POLICY="/etc/sasd-maintenance/apt-cache.json"
LOCKS=("/var/lib/dpkg/lock-frontend","/var/lib/dpkg/lock",
       "/var/lib/apt/lists/lock",CACHE+"/lock")
NAME=re.compile(r"[a-z_][a-z0-9_-]{0,31}\Z")
DATE=re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z\Z")
U64=2**64-1

class Blocked(Exception):
    """Only fixed reason codes, never native errors or file names."""

def require(condition,reason):
    if not condition:
        raise Blocked(reason)

def integer(value,low,high):
    return type(value) is int and low<=value<=high

def unique(pairs):
    result={}
    for key,value in pairs:
        require(key not in result,"duplicate_policy_key")
        result[key]=value
    return result

def timestamp(value):
    require(isinstance(value,str) and DATE.fullmatch(value),"invalid_policy_time")
    try:
        return datetime.strptime(value,"%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise Blocked("invalid_policy_time") from exc

def parse_policy(raw,now):
    require(isinstance(raw,bytes) and 0<len(raw)<=16384,"invalid_policy_size")
    try:
        data=json.loads(raw.decode("utf-8"),object_pairs_hook=unique)
    except (ValueError,UnicodeError,RecursionError) as exc:
        raise Blocked("invalid_policy_json") from exc
    require(isinstance(data,dict) and set(data)=={"schema_version","grant"}
            and type(data["schema_version"]) is int and data["schema_version"]==1,
            "invalid_policy_schema")
    grant=data["grant"]
    require(grant is not None,"no_target_grant")
    require(isinstance(grant,dict) and set(grant)=={"account","uid","not_before_utc",
            "expires_at_utc","trigger_max_available_bytes","required_min_available_bytes"},
            "invalid_target_grant")
    require(isinstance(grant["account"],str) and NAME.fullmatch(grant["account"])
            and grant["account"] not in {"root","_apt"} and integer(grant["uid"],1,2**32-2),
            "invalid_target_account")
    start,end=timestamp(grant["not_before_utc"]),timestamp(grant["expires_at_utc"])
    require(timedelta(0)<end-start<=timedelta(days=30) and start<=now<end,
            "target_grant_not_current")
    low,high=grant["trigger_max_available_bytes"],grant["required_min_available_bytes"]
    require(integer(low,0,U64) and integer(high,1,U64) and low<high,"invalid_target_thresholds")
    return grant

def trusted(info,mode=None):
    return (info.st_uid==0 and not info.st_mode&0o022 and
            (mode is None or stat.S_IMODE(info.st_mode)==mode))

@contextmanager
def directory_fd(path):
    """Fixed absolute paths, trusted root-owned directories, no symlinks."""
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
    fd=os.open("/",flags)
    try:
        require(trusted(os.fstat(fd)),"unsafe_directory")
        for part in path.split("/")[1:]:
            if not part:
                continue
            require(part not in {".",".."},"unsafe_directory")
            child=os.open(part,flags,dir_fd=fd)
            os.close(fd)
            fd=child
            require(trusted(os.fstat(fd)),"unsafe_directory")
        yield fd
    finally:
        os.close(fd)

def fingerprint(info):
    return (info.st_dev,info.st_ino,info.st_uid,info.st_mode,info.st_nlink,
            info.st_size,info.st_mtime_ns,info.st_ctime_ns)

def read_trusted(path,limit,mode=None):
    parent,name=path.rsplit("/",1)
    with directory_fd(parent) as directory:
        fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=directory)
        with os.fdopen(fd,"rb") as stream:
            before=os.fstat(stream.fileno())
            require(stat.S_ISREG(before.st_mode) and before.st_nlink==1 and trusted(before,mode),
                    "unsafe_local_file")
            raw=stream.read(limit+1)
            require(len(raw)<=limit and before.st_size==len(raw)
                    and fingerprint(before)==fingerprint(os.fstat(stream.fileno())),
                    "local_file_changed_or_oversized")
            return raw

def local_accounts(raw):
    records={}
    uids=set()
    for line in raw.decode("utf-8").splitlines():
        fields=line.split(":")
        require(len(fields)==7 and fields[2].isascii() and fields[2].isdigit(),"invalid_local_accounts")
        name,uid=fields[0],int(fields[2])
        require(name not in records and uid not in uids and integer(uid,0,2**32-2),
                "ambiguous_local_accounts")
        records[name]=uid
        uids.add(uid)
    return records

@contextmanager
def native_locks(paths=LOCKS):
    """Nonblocking POSIX record locks on existing trusted native files.

    No create/truncate/delete. Hold all for the observation, release on exit.
    This is not a reservation for a future apt-get process.
    """
    with ExitStack() as stack:
        seen=set()
        for path in paths:
            parent,name=path.rsplit("/",1)
            directory=stack.enter_context(directory_fd(parent))
            fd=os.open(name,os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=directory)
            stack.callback(os.close,fd)
            info=os.fstat(fd)
            require(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and trusted(info),
                    "unsafe_native_lock")
            key=(info.st_dev,info.st_ino)
            require(key not in seen,"ambiguous_native_lock")
            seen.add(key)
            try:
                fcntl.lockf(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except OSError as exc:
                if exc.errno in {errno.EACCES,errno.EAGAIN}:
                    raise Blocked("native_lock_busy") from exc
                raise
            current=os.stat(name,dir_fd=directory,follow_symlinks=False)
            require((current.st_dev,current.st_ino)==key,"native_lock_changed")
        yield

def partial_empty(apt_uid):
    """Conservative first stage: refuse any partial contents, even valid downloads."""
    with directory_fd(CACHE) as directory:
        fd=os.open("partial",os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=directory)
        try:
            info=os.fstat(fd)
            require(info.st_uid in {0,apt_uid} and stat.S_IMODE(info.st_mode)==0o700
                    and info.st_dev==os.stat("/").st_dev,"unsafe_partial_directory")
            with os.scandir(fd) as entries:
                return next(entries,None) is None
        finally:
            os.close(fd)

def locking_enabled():
    # An absent setting is the native default; accept explicit false forms only.
    raw=bounded_config("shell","NOLOCK","Debug::NoLocking")
    return raw in (b"",b"NOLOCK=''\n",b"NOLOCK='false'\n",b"NOLOCK='0'\n",b"NOLOCK='no'\n")

def delegated_identity(env):
    """Sudo-provided identity, trusted only under the documented exact rule."""
    user,uid=env.get("SUDO_USER"),env.get("SUDO_UID")
    require(isinstance(user,str) and NAME.fullmatch(user) and user not in {"root","_apt"}
            and isinstance(uid,str) and re.fullmatch(r"[1-9][0-9]{0,9}",uid),
            "delegated_identity_missing")
    require(integer(int(uid),1,2**32-2),"delegated_identity_invalid")
    return user,int(uid)

def installed_digest():
    require(os.path.abspath(__file__)==INSTALLED,"unexpected_helper_location")
    return hashlib.sha256(read_trusted(INSTALLED,128*1024,0o755)).hexdigest()

def check(now,caller=None):
    grant=parse_policy(read_trusted(POLICY,16384,0o600),now)
    accounts=local_accounts(read_trusted("/etc/passwd",256*1024))
    require(accounts.get(grant["account"])==grant["uid"] and "_apt" in accounts
            and accounts["_apt"]!=0,"target_account_mismatch")
    if caller is not None:
        require(caller==(grant["account"],grant["uid"]),"delegated_account_mismatch")
    # Check layout before opening any native lock for writing.
    first=observe()
    require(first.get("state")=="observed","observation_unavailable")
    require(first["root_filesystem"] in {"ext4","xfs"} and all(first[key] for key in
            ("standard_cache","same_root_mount","writable_mount","trusted_cache_directory"))
            and not first["unexpected_entries"],"unsafe_cache_layout")
    require(locking_enabled(),"native_locking_disabled_or_unknown")
    with native_locks():
        data=observe()
        require(data.get("state")=="observed" and data["root_filesystem"] in {"ext4","xfs"}
                and all(data[key] for key in ("standard_cache","same_root_mount",
                      "writable_mount","trusted_cache_directory")) and not data["unexpected_entries"],
                "unsafe_cache_layout")
        require(partial_empty(accounts["_apt"]),"partial_not_empty")
        # Never confuse the held-lock observation with authorization.
        if data["root_available_bytes"]>grant["trigger_max_available_bytes"]:
            decision="not_needed"
        elif not data["package_count"] or not data["package_allocated_bytes"]:
            decision="no_visible_reclaimable_packages"
        else:
            decision="candidate"
        return {"decision":decision,"target_policy_current":True,"account_exists":True,
                "native_locks_obtained_during_check":True,"partial_empty_at_check":True,
                "observation":data,"required_min_available_bytes":grant["required_min_available_bytes"],
                "trigger_max_available_bytes":grant["trigger_max_available_bytes"]}

def alarm_handler(signum,frame):
    raise TimeoutError()

def main(argv=None):
    argv=sys.argv[1:] if argv is None else argv
    result={"schema_version":1,"helper_version":VERSION,"operation":"apt-cache-check",
            "changed":False,"apply_enabled":False,"approval_granted":False,
            "verification_passed":None,"caller_identity_verified":False}
    code=7
    try:
        require(argv in (["--check"],["--check-delegated"]),"only_check_supported")
        require(os.getuid()==0 and os.geteuid()==0 and sys.flags.isolated and sys.flags.no_site,
                "root_console_isolated_python_required")
        signal.signal(signal.SIGALRM,alarm_handler)
        signal.alarm(20)
        if argv==["--check-delegated"]:
            caller=delegated_identity(os.environ)
            digest=installed_digest()
            result["data"]=check(datetime.now(timezone.utc),caller)
            result.update(caller_identity_verified=True,caller_account=caller[0],
                          helper_sha256=digest)
        else:
            result["data"]=check(datetime.now(timezone.utc))
        code=0 if result["data"]["decision"] in {"candidate","not_needed"} else 7
        result["status"]="planned" if result["data"]["decision"]=="candidate" else "not_needed" if code==0 else "blocked"
    except Blocked as exc:
        result.update(status="blocked",data={"reason":str(exc)})
        code=3 if str(exc)=="only_check_supported" else 7
    except TimeoutError:
        result.update(status="error",data={"reason":"helper_deadline"})
        code=6
    except (OSError,ValueError,UnicodeError,OverflowError):
        result.update(status="error",data={"reason":"local_evidence_unavailable"})
        code=5
    finally:
        signal.alarm(0)
    result["exit_code"]=code
    print(json.dumps(result,ensure_ascii=True,allow_nan=False))
    return code

if __name__=="__main__":
    sys.exit(main())
