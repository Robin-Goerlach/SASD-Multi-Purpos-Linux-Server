"""Controller validation for exact delegated RPM lock hint observation."""
import hashlib
import json
import re
from . import inventory,remote,rpm_cache_preflight as rpm
from . import rpm_cache_helper as helper,rpm_cache_bundle as bundle,rpm_lock_evidence as locks

need=rpm.need
SHA=re.compile(r"[0-9a-f]{64}\Z")
OPERATIONS={"maintenance.dnf-lock-check":"dnf","maintenance.zypper-lock-check":"zypper"}


def operation_spec(operation):
    inventory.require(operation in OPERATIONS,"Unsupported RPM lock operation.")
    return remote.bounded_command("/usr/bin/sudo","-n","--",helper.INSTALLED,
                                  "--check-"+OPERATIONS[operation],seconds=20)


def interpret(raw,target,provider,constraints):
    need(provider in locks.PATHS and isinstance(raw,str) and 0<len(raw)<=8192)
    try:
        report=json.loads(raw,object_pairs_hook=inventory.unique_json)
    except (ValueError,TypeError,RecursionError,inventory.InventoryError) as exc:
        raise remote.RemoteError("Invalid RPM lock evidence.") from exc
    need(isinstance(report,dict) and set(report)=={
        "schema_version","helper_version","operation","changed","apply_enabled",
        "approval_granted","verification_passed","caller_identity_verified","data",
        "status","caller_account","helper_sha256","exit_code"})
    digest=hashlib.sha256(bundle.build()).hexdigest()
    need(type(report["schema_version"]) is int and report["schema_version"]==1
         and report["helper_version"]==helper.VERSION and report["operation"]=="rpm-cache-lock-check"
         and report["changed"] is False and report["apply_enabled"] is False
         and report["approval_granted"] is False and report["verification_passed"] is None
         and report["caller_identity_verified"] is True and report["caller_account"]==target["user"]
         and report["helper_sha256"]==digest and report["status"]=="observed"
         and type(report["exit_code"]) is int and report["exit_code"]==0)
    data=report["data"]
    need(isinstance(data,dict) and set(data)=={
        "provider","constraints","target_policy_sha256","target_policy_current","lock_observation",
        "effective_configuration_verified","native_provider_version_verified","native_lock_verified"})
    need(data["provider"]==provider and isinstance(data["constraints"],dict)
         and data["constraints"]==constraints
         and all(type(data["constraints"].get(k)) is int for k in (
             "trigger_max_available_bytes","required_min_available_bytes"))
         and isinstance(data["target_policy_sha256"],str) and SHA.fullmatch(data["target_policy_sha256"])
         and data["target_policy_current"] is True
         and all(data[k] is False for k in ("effective_configuration_verified",
                    "native_provider_version_verified","native_lock_verified")))
    value=data["lock_observation"]
    counts=("marker_count","present_markers","nonempty_markers",
            "matching_kernel_locks","matching_kernel_waiters")
    need(isinstance(value,dict) and set(value)==set(counts)|{
        "scope","snapshot_unchanged","decision","native_lock_verified","exclusive_access_verified"}
        and value["scope"]=="selected_native_markers_and_kernel_locks"
        and value["snapshot_unchanged"] is True and value["native_lock_verified"] is False
        and value["exclusive_access_verified"] is False
        and all(type(value[k]) is int and 0<=value[k]<=locks.MAX_ROWS for k in counts))
    n,p,e,h,w=(value[k] for k in counts)
    need(n==len(locks.PATHS[provider]) and 0<=e<=p<=n and h+w<=locks.MAX_ROWS
         and (p>0 or h+w==0)
         and value["decision"]==("review_required" if p or h or w else "no_selected_hint_observed"))
    return {"status":"blocked","exit_code":7,"data":{
        "decision":value["decision"],"provider":provider,"lock_observation":value,
        "target_policy_sha256":data["target_policy_sha256"],"target_policy_current":True,
        "helper_digest_matched":True,"caller_identity_verified":True,
        "privileged_check_completed":True,"host_key_verified":True,
        "native_lock_verified":False,"exclusive_access_verified":False,
        "effective_configuration_verified":False,"native_provider_version_verified":False,
        "privileges_verified":False,"preconditions_verified":False,
        "approval_granted":False,"apply_enabled":False,"execution_enabled":False,
        "verification_passed":None}}


def run(target,identity,constraints,timeout,*,host_key):
    inventory.require(identity in rpm.IDS,"Unsupported RPM cache playbook.")
    provider=rpm.IDS[identity]
    result=remote.ansible_probe(target,"maintenance."+provider+"-lock-check",timeout,host_key=host_key)
    data=result.get("data",{})
    if result["exit_code"]!=0:
        return {"status":"error","exit_code":6 if data.get("rc") in (6,124) else result["exit_code"],
                "data":{"decision":"unknown","privileged_check_completed":False,
                        "approval_granted":False,"apply_enabled":False,"execution_enabled":False}}
    need(isinstance(data,dict) and type(data.get("rc")) is int and data["rc"]==0
         and isinstance(data.get("stderr"),str) and not data["stderr"].strip())
    return interpret(data.get("stdout"),target,provider,constraints)
