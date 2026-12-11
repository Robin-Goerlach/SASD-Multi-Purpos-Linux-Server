"""H15 fixed delegated observation; no signal, reopen, file change or apply."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
from . import apt_target as trust, log_reopen_probe as probe, log_reopen_holders as holders

VERSION="0.34.3"
INSTALLED="/usr/local/libexec/sasd/log-reopen-check"
POLICY="/etc/sasd-maintenance/log-reopen.json"
OPERATION="maintenance.deleted-open-log-privileged-check"
REFERENCE=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}\Z")
UNIT_PATH="/etc/systemd/system/"+probe.UNIT
PROGRAM_PATH="/usr/local/libexec/sasd/log-reopen-lab.py"
UNIT_BYTES="[Unit]\nDescription=SASD disposable H15 deleted-open log fixture\nAfter=local-fs.target\n\n[Service]\nType=simple\nUser=sasd-log-lab\nGroup=sasd-log-lab\nLogsDirectory=sasd-reopen-lab\nLogsDirectoryMode=0700\nExecStart=/usr/bin/python3 -IS /usr/local/libexec/sasd/log-reopen-lab.py\nRestart=no\nNoNewPrivileges=yes\nUMask=0077\n\n[Install]\nWantedBy=multi-user.target\n".encode("ascii")
PROGRAM_BYTES="#!/usr/bin/python3 -IS\n\"\"\"Disposable H15 fixture: one synthetic log, one manual reopen request.\n\nThe signal handler records intent only. The main loop may create a new\nfile exactly once, never overwrite, unlink, truncate or read a log.\nNot a production log daemon or a privileged toolbox operation.\n\"\"\"\nimport os\nimport signal\nimport stat\nimport time\n\nDIRECTORY=\"/var/log/sasd-reopen-lab\"\nNAME=\"test.log\"\nSIZE=64*1024\nINITIAL=b\"SASD disposable synthetic log record\\n\"\nREOPENED=b\"SASD disposable synthetic reopened log record\\n\"\n\n\nclass Refused(ValueError):\n    pass\n\n\ndef require(condition):\n    if not condition:\n        raise Refused(\"fixture_precondition_failed\")\n\n\ndef pair_identity(first,second,uid,links):\n    a,b=os.fstat(first),os.fstat(second)\n    require(all(stat.S_ISREG(info.st_mode) and info.st_uid==uid\n                and stat.S_IMODE(info.st_mode)==0o600 and info.st_nlink==links\n                and info.st_size==SIZE for info in (a,b)))\n    require((a.st_dev,a.st_ino)==(b.st_dev,b.st_ino))\n    return (a.st_dev,a.st_ino)\n\n\ndef create_pair(directory,record,uid):\n    \"\"\"Exclusive creation, bounded synthetic write, sync, then duplicate.\n\n    If any step fails retain any new file for inspection; never unlink\n    or truncate a name to make another attempt succeed.\n    \"\"\"\n    info=os.fstat(directory)\n    require(stat.S_ISDIR(info.st_mode) and info.st_uid==uid\n            and stat.S_IMODE(info.st_mode)==0o700)\n    fd=os.open(NAME,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,\n               0o600,dir_fd=directory)\n    duplicate=None\n    try:\n        payload=(record*((SIZE+len(record)-1)//len(record)))[:SIZE]\n        with os.fdopen(os.dup(fd),\"wb\") as stream:\n            stream.write(payload)\n            stream.flush()\n            os.fsync(stream.fileno())\n        duplicate=os.dup(fd)\n        key=pair_identity(fd,duplicate,uid,1)\n        current=os.stat(NAME,dir_fd=directory,follow_symlinks=False)\n        require(stat.S_ISREG(current.st_mode) and (current.st_dev,current.st_ino)==key\n                and current.st_dev==info.st_dev and current.st_nlink==1)\n        os.fsync(directory)\n        return fd,duplicate\n    except BaseException:\n        if duplicate is not None:\n            os.close(duplicate)\n        os.close(fd)\n        raise\n\n\ndef prepare_reopen(directory,old,uid):\n    \"\"\"Prepare new descriptors while the old unlinked inode remains held.\"\"\"\n    old_key=pair_identity(*old,uid,0)\n    require(old_key[0]==os.fstat(directory).st_dev)\n    new=create_pair(directory,REOPENED,uid)\n    try:\n        require(pair_identity(*new,uid,1)!=old_key\n                and pair_identity(*old,uid,0)==old_key)\n        current=os.stat(NAME,dir_fd=directory,follow_symlinks=False)\n        require(stat.S_ISREG(current.st_mode)\n                and (current.st_dev,current.st_ino)==pair_identity(*new,uid,1))\n        return new\n    except BaseException:\n        for fd in new:\n            os.close(fd)\n        raise\n\n\nclass Request:\n    \"\"\"One consumed request per process lifetime, no retry or queue.\"\"\"\n    def __init__(self):\n        self.pending=False\n        self.consumed=False\n\n    def receive(self,signum,frame):\n        if not self.consumed:\n            self.pending=True\n\n    def take(self):\n        if not self.pending or self.consumed:\n            return False\n        self.consumed=True\n        self.pending=False\n        return True\n\n\ndef main():\n    uid=os.geteuid()\n    if os.getuid()==0 or uid==0 or os.getuid()!=uid:\n        return 3\n    directory=os.open(DIRECTORY,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)\n    pair=None\n    request=Request()\n    try:\n        signal.signal(signal.SIGHUP,request.receive)\n        pair=create_pair(directory,INITIAL,uid)\n        while True:\n            if request.take():\n                try:\n                    new=prepare_reopen(directory,pair,uid)\n                except (OSError,ValueError):\n                    # Retain old handles and any new artifact. No retry.\n                    print(\"SASD fixture reopen refused or incomplete\",flush=True)\n                else:\n                    old,pair=pair,new\n                    for fd in old:\n                        os.close(fd)\n                    print(\"SASD fixture descriptors switched\",flush=True)\n            time.sleep(0.25)\n    finally:\n        if pair is not None:\n            for fd in pair:\n                os.close(fd)\n        os.close(directory)\n\n\nif __name__==\"__main__\":\n    raise SystemExit(main())\n".encode("ascii")


def parse_policy(raw,now):
    trust.require(isinstance(raw,bytes) and 0<len(raw)<=16384,"invalid_policy_size")
    try:
        data=json.loads(raw.decode("utf-8"),object_pairs_hook=trust.unique)
    except (ValueError,UnicodeError,RecursionError) as exc:
        raise trust.Blocked("invalid_log_policy") from exc
    trust.require(isinstance(data,dict) and set(data)=={"schema_version","grant"}
                  and type(data["schema_version"]) is int and data["schema_version"]==1,
                  "invalid_log_policy")
    grant=data["grant"]
    trust.require(isinstance(grant,dict) and set(grant)=={
        "account","uid","unit","action","minimum_allocated_bytes","approval_ref",
        "not_before_utc","expires_at_utc"},"invalid_log_grant")
    trust.require(isinstance(grant["account"],str) and trust.NAME.fullmatch(grant["account"])
                  and grant["account"] not in {"root","_apt","sasd-log-lab"}
                  and trust.integer(grant["uid"],1,2**32-2),"invalid_log_account")
    trust.require(grant["unit"]==probe.UNIT and grant["action"]=="reopen-log"
                  and trust.integer(grant["minimum_allocated_bytes"],1,probe.MAX_BYTES),
                  "invalid_log_constraints")
    trust.require(isinstance(grant["approval_ref"],str) and REFERENCE.fullmatch(grant["approval_ref"]),
                  "invalid_approval_reference")
    start,end=trust.timestamp(grant["not_before_utc"]),trust.timestamp(grant["expires_at_utc"])
    trust.require(isinstance(now,datetime) and now.utcoffset()==timedelta(0)
                  and timedelta(0)<end-start<=timedelta(days=30) and start<=now<end,
                  "target_grant_not_current")
    return grant


def load_policy(caller,now):
    raw=trust.read_trusted(POLICY,16384,0o600)
    grant=parse_policy(raw,now)
    accounts=trust.local_accounts(trust.read_trusted("/etc/passwd",256*1024))
    trust.require(caller==(grant["account"],grant["uid"])
                  and accounts.get(grant["account"])==grant["uid"]
                  and accounts.get("sasd-log-lab",0)>0,"target_account_mismatch")
    return grant,hashlib.sha256(raw).hexdigest()


def fixture_matches():
    trust.require(trust.read_trusted(UNIT_PATH,16384,0o644)==UNIT_BYTES
                  and trust.read_trusted(PROGRAM_PATH,16384,0o644)==PROGRAM_BYTES,
                  "fixture_bytes_changed")


def check(caller,*,now=lambda:datetime.now(timezone.utc)):
    snapshot=load_policy(caller,now())
    fixture_matches()
    observed,references=holders.observe()
    fixture_matches()
    trust.require(load_policy(caller,now())==snapshot,"target_policy_changed")
    grant,digest=snapshot
    return {"unit":grant["unit"],"action":grant["action"],
            "minimum_allocated_bytes":grant["minimum_allocated_bytes"],
            "target_policy_sha256":digest,"target_policy_current":True,
            "fixture_files_match":True,"manager_configuration_verified":False,
            "all_holders_verified":False,"observation":observed,"holder_observation":references}


def installed_digest():
    trust.require(os.path.abspath(sys.argv[0])==INSTALLED,"unexpected_helper_location")
    return hashlib.sha256(trust.read_trusted(INSTALLED,512*1024,0o755)).hexdigest()


def main(argv=None):
    argv=sys.argv[1:] if argv is None else argv
    result={"schema_version":1,"helper_version":VERSION,"operation":"log-reopen-check",
            "changed":False,"apply_enabled":False,"approval_granted":False,
            "caller_identity_verified":False,"verification_passed":None}
    code=7
    try:
        trust.require(argv==["--check-delegated"],"only_check_supported")
        trust.require(os.getuid()==0 and os.geteuid()==0 and sys.flags.isolated
                      and sys.flags.no_site,"root_isolated_python_required")
        signal.signal(signal.SIGALRM,trust.alarm_handler)
        signal.alarm(20)
        digest=installed_digest()
        caller=trust.delegated_identity(os.environ)
        result["data"]=check(caller)
        result.update(status="observed",caller_identity_verified=True,
                      caller_account=caller[0],helper_sha256=digest)
        code=0
    except trust.Blocked as exc:
        code=3 if str(exc)=="only_check_supported" else 7
        result.update(status="blocked",data={"reason":str(exc)})
    except (TimeoutError,subprocess.TimeoutExpired):
        code=6
        result.update(status="error",data={"reason":"helper_deadline"})
    except (OSError,ValueError,UnicodeError,OverflowError):
        code=7
        result.update(status="error",data={"reason":"local_evidence_unavailable"})
    finally:
        signal.alarm(0)
    result["exit_code"]=code
    print(json.dumps(result,ensure_ascii=True,allow_nan=False))
    return code
