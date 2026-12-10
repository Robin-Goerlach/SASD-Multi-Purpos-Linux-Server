"""Strict evidence contract for delegated APT safety checks, not mutation."""
import hashlib
import json
from pathlib import Path
from . import apt_preflight, inventory, remote

HELPER_VERSION="0.31.3"
def expected_digest():
    return hashlib.sha256(Path(__file__).with_name("apt_target.py").read_bytes()).hexdigest()

def intersect(controller, target_low, target_high):
    """Both policies must be satisfied; neither can broaden the other."""
    need=apt_preflight.need
    need(type(target_low) is int and type(target_high) is int and
         0<=target_low<target_high<2**64)
    return {"mount":"/",
            "trigger_max_available_bytes":min(controller["trigger_max_available_bytes"],target_low),
            "required_min_available_bytes":max(controller["required_min_available_bytes"],target_high)}

def interpret(raw,target,constraints):
    need=apt_preflight.need
    need(isinstance(raw,str) and 0<len(raw)<=16384)
    try:
        report=json.loads(raw,object_pairs_hook=inventory.unique_json)
    except (ValueError,RecursionError,inventory.InventoryError) as exc:
        raise remote.RemoteError("Invalid delegated check evidence.") from exc
    need(isinstance(report,dict) and set(report)=={
        "schema_version","helper_version","operation","changed","apply_enabled",
        "approval_granted","verification_passed","caller_identity_verified","caller_account",
        "helper_sha256","status","exit_code","data"})
    need(type(report["schema_version"]) is int and report["schema_version"]==1
         and report["helper_version"]==HELPER_VERSION and report["operation"]=="apt-cache-check"
         and report["changed"] is False and report["apply_enabled"] is False
         and report["approval_granted"] is False and report["verification_passed"] is None
         and report["caller_identity_verified"] is True and report["caller_account"]==target["user"]
         and report["helper_sha256"]==expected_digest()
         and type(report["exit_code"]) is int and report["exit_code"]==0)
    data=report["data"]
    need(isinstance(data,dict) and set(data)=={
        "decision","target_policy_current","account_exists","native_locks_obtained_during_check",
        "partial_empty_at_check","observation","required_min_available_bytes","trigger_max_available_bytes"})
    for key in ("target_policy_current","account_exists","native_locks_obtained_during_check","partial_empty_at_check"):
        need(data[key] is True)
    low,high=data["trigger_max_available_bytes"],data["required_min_available_bytes"]
    effective=intersect(constraints,low,high)
    observed=apt_preflight.decode(json.dumps(data["observation"]))
    native=apt_preflight.assess(observed,{"trigger_max_available_bytes":low,"required_min_available_bytes":high})
    need(native["decision"] in {"candidate","not_needed"} and native["decision"]==data["decision"]
         and report["status"]==("planned" if data["decision"]=="candidate" else "not_needed"))
    assessed=apt_preflight.assess(observed,effective)
    need(assessed["decision"] in {"candidate","not_needed"})
    return {"status":"planned" if assessed["decision"]=="candidate" else "not_needed","exit_code":0,
            "data":{**assessed,"effective_constraints":effective,"host_key_verified":True,
                    "caller_identity_verified":True,"helper_digest_matched":True,
                    "helper_sha256":report["helper_sha256"],
                    "native_locks_obtained_during_check":True,"partial_empty_at_check":True,
                    "target_policy_current":True,"privileged_check_completed":True,
                    "apply_enabled":False,"approval_granted":False,"verification_passed":None}}

def run(target,constraints,timeout,*,host_key):
    outcome=remote.ansible_probe(target,"maintenance.apt-privileged-check",timeout,host_key=host_key)
    if outcome["exit_code"]!=0:
        # Never echo sudo or helper failure output; no positive evidence.
        code=6 if outcome.get("data",{}).get("rc")==124 else outcome["exit_code"]
        return {"status":"error","exit_code":code,"data":{"decision":"unknown",
                    "privileged_check_completed":False,"blockers":["delegated_probe_failed"]}}
    native=outcome.get("data",{})
    apt_preflight.need(isinstance(native,dict) and isinstance(native.get("stderr",""),str))
    if native.get("stderr","").strip():
        return {"status":"error","exit_code":7,"data":{"decision":"unknown",
                    "privileged_check_completed":False,"blockers":["native_warning"]}}
    return interpret(native.get("stdout"),target,constraints)
