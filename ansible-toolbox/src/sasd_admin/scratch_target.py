"""Standalone check-only scratch helper entry point; no producer or apply CLI."""
from datetime import datetime, timezone
import hashlib
import json
import os
import signal
import sys
from . import apt_target as trust, scratch_cleanup as scratch

VERSION="0.32.1"
INSTALLED="/usr/local/libexec/sasd/scratch-check"

def installed_digest():
    trust.require(os.path.abspath(sys.argv[0])==INSTALLED,"unexpected_helper_location")
    return hashlib.sha256(trust.read_trusted(INSTALLED,512*1024,0o755)).hexdigest()

def check(caller=None):
    raw=trust.read_trusted(scratch.POLICY,16384,0o600)
    grant=trust.parse_policy(raw,datetime.now(timezone.utc))
    intended=(grant["account"],grant["uid"])
    if caller is not None:
        trust.require(caller==intended,"delegated_account_mismatch")
    # Use target thresholds only. A future controller intersects its own
    # thresholds and independently measures the root mount.
    constraints={"mount":"/","trigger_max_available_bytes":grant["trigger_max_available_bytes"],
                 "required_min_available_bytes":grant["required_min_available_bytes"]}
    result=scratch.candidate(constraints,intended)
    trust.require(trust.read_trusted(scratch.POLICY,16384,0o600)==raw,"target_policy_changed")
    trust.parse_policy(raw,datetime.now(timezone.utc))
    return result

def main(argv=None):
    argv=sys.argv[1:] if argv is None else argv
    result={"schema_version":1,"helper_version":VERSION,"operation":"scratch-check",
            "changed":False,"apply_enabled":False,"approval_granted":False,
            "verification_passed":None,"caller_identity_verified":False}
    code=7
    try:
        trust.require(argv in (["--check"],["--check-delegated"]),"only_check_supported")
        trust.require(os.getuid()==0 and os.geteuid()==0 and sys.flags.isolated and sys.flags.no_site,
                      "root_console_isolated_python_required")
        signal.signal(signal.SIGALRM,trust.alarm_handler)
        signal.alarm(35)
        digest=installed_digest()
        caller=trust.delegated_identity(os.environ) if argv==["--check-delegated"] else None
        result["data"]=check(caller)
        result["helper_sha256"]=digest
        if caller is not None:
            result.update(caller_identity_verified=True,caller_account=caller[0])
        decision=result["data"]["decision"]
        code=0 if decision in {"candidate","not_needed"} else 7
        result["status"]="planned" if decision=="candidate" else "not_needed" if code==0 else "blocked"
    except trust.Blocked as exc:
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
