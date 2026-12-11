"""Strict controller report for the independent administrative hold check."""
import hashlib
import json
import re
from . import inventory,remote,service_activation as activation
from . import service_activation_target as model,service_activation_helper as helper
from . import service_activation_bundle as bundle

need=activation.need
SHA=re.compile(r"[0-9a-f]{64}\Z")


def interpret(raw,target,constraints):
    activation.validate_constraints(constraints)
    need(isinstance(raw,str) and 0<len(raw)<=8192)
    try:
        row=json.loads(raw,object_pairs_hook=inventory.unique_json)
    except (ValueError,RecursionError,inventory.InventoryError) as exc:
        raise remote.RemoteError("Invalid activation policy evidence.") from exc
    need(isinstance(row,dict) and set(row)=={"schema_version","helper_version","operation",
        "changed","apply_enabled","approval_granted","verification_passed","caller_identity_verified",
        "caller_account","helper_sha256","status","exit_code","data"})
    need(type(row["schema_version"]) is int and row["schema_version"]==1
         and row["helper_version"]==helper.VERSION and row["operation"]=="service-activation-check"
         and row["changed"] is False and row["apply_enabled"] is False and row["approval_granted"] is False
         and row["verification_passed"] is None and row["caller_identity_verified"] is True
         and row["caller_account"]==target["user"] and row["status"]=="observed"
         and type(row["exit_code"]) is int and row["exit_code"]==0
         and row["helper_sha256"]==hashlib.sha256(bundle.build()).hexdigest())
    data=row["data"]
    need(isinstance(data,dict) and set(data)=={
        "unit","action","desired_state","stop_disposition","hold_mode","hold_window_current",
        "hold_review_matches","target_policy_sha256","hold_sha256","target_policy_current",
        "intent_review_eligible","decision","manager_state_verified","dependencies_verified",
        "shared_service_lock_verified","administrator_intent_verified"})
    need(all(data[k]==constraints[k] for k in ("unit","action","desired_state"))
         and isinstance(data["stop_disposition"],str) and data["stop_disposition"] in model.DISPOSITIONS
         and isinstance(data["hold_mode"],str) and data["hold_mode"] in model.MODES
         and all(type(data[k]) is bool for k in ("hold_window_current","hold_review_matches","intent_review_eligible"))
         and all(isinstance(data[k],str) and SHA.fullmatch(data[k]) for k in ("target_policy_sha256","hold_sha256"))
         and data["target_policy_current"] is True
         and all(data[k] is False for k in ("manager_state_verified","dependencies_verified",
                 "shared_service_lock_verified","administrator_intent_verified")))
    eligible=(data["desired_state"]=="running" and data["stop_disposition"]=="reviewed-restart-permitted"
              and data["hold_mode"]=="clear" and data["hold_window_current"] and data["hold_review_matches"])
    need(data["intent_review_eligible"] is eligible and data["decision"]==
         ("intent_review_candidate_only" if eligible else "administrative_block"))
    # Even eligible intent is not a service state or privilege proof.
    return {"status":"blocked","exit_code":7,"data":{**data,"privileged_check_completed":True,
            "helper_digest_matched":True,"caller_identity_verified":True,"host_key_verified":True,
            "target_readiness":"observed","approval_granted":False,"apply_enabled":False,
            "execution_enabled":False,"preconditions_verified":False,"privileges_verified":False,
            "verification_passed":None}}


def run(target,constraints,timeout,*,host_key):
    activation.validate_constraints(constraints)
    result=remote.ansible_probe(target,helper.OPERATION,timeout,host_key=host_key)
    data=result.get("data",{})
    if result["exit_code"]!=0:
        return {"status":"error","exit_code":6 if data.get("rc") in (6,124) else result["exit_code"],
                "data":{"decision":"unknown","privileged_check_completed":False,
                        "approval_granted":False,"apply_enabled":False}}
    need(isinstance(data,dict) and type(data.get("rc")) is int and data["rc"]==0
         and isinstance(data.get("stderr"),str) and not data["stderr"].strip())
    return interpret(data.get("stdout"),target,constraints)
