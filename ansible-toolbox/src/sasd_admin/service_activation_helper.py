"""Delegated check-only intent and hold observation, no manager command."""
import hashlib
import json
import os
import signal
import sys
from . import apt_target as trust,service_activation_target as target

VERSION="0.36.1"
INSTALLED="/usr/local/libexec/sasd/service-activation-check"
OPERATION="maintenance.service-activation-privileged-check"


def installed_digest():
    trust.require(os.path.abspath(sys.argv[0])==INSTALLED,"unexpected_helper_location")
    return hashlib.sha256(trust.read_trusted(INSTALLED,512*1024,0o755)).hexdigest()


def main(argv=None):
    argv=sys.argv[1:] if argv is None else argv
    result={"schema_version":1,"helper_version":VERSION,"operation":"service-activation-check",
            "changed":False,"apply_enabled":False,"approval_granted":False,
            "verification_passed":None,"caller_identity_verified":False}
    code=7
    try:
        trust.require(argv==["--check-delegated"],"only_check_supported")
        trust.require(os.getuid()==0 and os.geteuid()==0 and sys.flags.isolated and sys.flags.no_site,
                      "root_isolated_python_required")
        signal.signal(signal.SIGALRM,trust.alarm_handler)
        signal.alarm(15)
        caller=trust.delegated_identity(os.environ)
        digest=installed_digest()
        result["data"]=target.check(caller)
        result.update(status="observed",caller_identity_verified=True,caller_account=caller[0],
                      helper_sha256=digest)
        code=0
    except trust.Blocked as exc:
        code=3 if str(exc)=="only_check_supported" else 7
        result.update(status="blocked",data={"reason":str(exc)})
    except TimeoutError:
        code=6
        result.update(status="error",data={"reason":"helper_deadline"})
    except (OSError,ValueError,TypeError,OverflowError,RecursionError):
        result.update(status="error",data={"reason":"local_evidence_unavailable"})
    finally:
        signal.alarm(0)
    result["exit_code"]=code
    print(json.dumps(result,ensure_ascii=True,allow_nan=False))
    return code


if __name__=="__main__":
    raise SystemExit(main())
