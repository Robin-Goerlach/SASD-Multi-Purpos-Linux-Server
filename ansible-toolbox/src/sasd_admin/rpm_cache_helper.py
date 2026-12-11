"""Exact delegated RPM lock observation, shared trust primitives; no apply."""
from datetime import datetime,timedelta,timezone
import hashlib
import json
import os
import re
import signal
import sys
from . import apt_target as trust, rpm_lock_evidence as locks

VERSION="0.35.3"
INSTALLED="/usr/local/libexec/sasd/rpm-cache-check"
POLICY="/etc/sasd-maintenance/rpm-cache.json"
ARGS={("--check-dnf",):"dnf",("--check-zypper",):"zypper"}
require=trust.require


def parse_policy(raw,provider,now):
    require(provider in locks.PATHS and isinstance(raw,bytes) and 0<len(raw)<=16384,
            "invalid_rpm_policy")
    data=json.loads(raw.decode("utf-8"),object_pairs_hook=trust.unique)
    require(isinstance(data,dict) and set(data)=={"schema_version","grant"}
            and type(data["schema_version"]) is int and data["schema_version"]==1,
            "invalid_rpm_policy")
    grant=data["grant"]
    require(isinstance(grant,dict) and set(grant)=={"provider","account","uid","mount",
        "trigger_max_available_bytes","required_min_available_bytes","not_before_utc","expires_at_utc"},
        "invalid_rpm_grant")
    require(grant["provider"]==provider and grant["mount"]=="/"
            and isinstance(grant["account"],str) and trust.NAME.fullmatch(grant["account"])
            and grant["account"] not in {"root","_apt"} and trust.integer(grant["uid"],1,2**32-2),
            "invalid_rpm_identity")
    start,end=trust.timestamp(grant["not_before_utc"]),trust.timestamp(grant["expires_at_utc"])
    require(timedelta(0)<end-start<=timedelta(days=30) and start<=now<end,"target_grant_not_current")
    low,high=grant["trigger_max_available_bytes"],grant["required_min_available_bytes"]
    require(trust.integer(low,0,2**64-1) and trust.integer(high,1,2**64-1) and low<high,
            "invalid_rpm_thresholds")
    return grant


def load_policy(provider,caller,now):
    raw=trust.read_trusted(POLICY,16384,0o600)
    grant=parse_policy(raw,provider,now)
    accounts=trust.local_accounts(trust.read_trusted("/etc/passwd",256*1024))
    require(caller==(grant["account"],grant["uid"]) and accounts.get(caller[0])==caller[1],
            "target_account_mismatch")
    return grant,hashlib.sha256(raw).hexdigest()


def release(provider):
    """Trusted vendor OS file only; do not source it or run a package manager."""
    raw=trust.read_trusted("/usr/lib/os-release",16384)
    values={}
    for line in raw.decode("utf-8").splitlines():
        key,sep,value=line.partition("=")
        if key not in {"ID","VERSION_ID"}:
            continue
        require(sep and key not in values,"ambiguous_os_release")
        if value.startswith('"') and value.endswith('"'):
            value=value[1:-1]
        require(re.fullmatch(r"[a-zA-Z0-9_.-]{1,64}",value),"invalid_os_release")
        values[key]=value
    require(set(values)=={"ID","VERSION_ID"},"invalid_os_release")
    version=values["VERSION_ID"]
    supported=(values["ID"]=="rocky" and version.split(".")[0] in {"8","9","10"}
               if provider=="dnf" else values["ID"]=="opensuse-leap" and version in {"15.6","16.0"})
    require(supported,"unsupported_os")
    return raw


def check(provider,caller,*,now=lambda:datetime.now(timezone.utc)):
    snapshot=load_policy(provider,caller,now())
    os_release=release(provider)
    evidence=locks.observe(provider)
    require(release(provider)==os_release and load_policy(provider,caller,now())==snapshot,
            "target_policy_or_release_changed")
    grant,digest=snapshot
    return {"provider":provider,"constraints":{k:grant[k] for k in (
            "mount","trigger_max_available_bytes","required_min_available_bytes")},
            "target_policy_sha256":digest,"target_policy_current":True,
            "lock_observation":evidence,"effective_configuration_verified":False,
            "native_provider_version_verified":False,"native_lock_verified":False}


def installed_digest():
    require(os.path.abspath(sys.argv[0])==INSTALLED,"unexpected_helper_location")
    return hashlib.sha256(trust.read_trusted(INSTALLED,512*1024,0o755)).hexdigest()


def main(argv=None):
    argv=sys.argv[1:] if argv is None else argv
    result={"schema_version":1,"helper_version":VERSION,"operation":"rpm-cache-lock-check",
            "changed":False,"apply_enabled":False,"approval_granted":False,
            "verification_passed":None,"caller_identity_verified":False}
    code=7
    try:
        require(tuple(argv) in ARGS,"only_check_supported")
        require(os.getuid()==0 and os.geteuid()==0 and sys.flags.isolated and sys.flags.no_site,
                "root_isolated_python_required")
        signal.signal(signal.SIGALRM,trust.alarm_handler)
        signal.alarm(15)
        caller=trust.delegated_identity(os.environ)
        digest=installed_digest()
        result["data"]=check(ARGS[tuple(argv)],caller)
        result.update(status="observed",caller_identity_verified=True,
                      caller_account=caller[0],helper_sha256=digest)
        code=0
    except trust.Blocked as exc:
        code=3 if str(exc)=="only_check_supported" else 7
        result.update(status="blocked",data={"reason":str(exc)})
    except TimeoutError:
        code=6
        result.update(status="error",data={"reason":"helper_deadline"})
    except (OSError,ValueError,TypeError,UnicodeError,OverflowError,RecursionError):
        result.update(status="error",data={"reason":"local_evidence_unavailable"})
    finally:
        signal.alarm(0)
    result["exit_code"]=code
    print(json.dumps(result,ensure_ascii=True,allow_nan=False))
    return code


if __name__=="__main__":
    raise SystemExit(main())
