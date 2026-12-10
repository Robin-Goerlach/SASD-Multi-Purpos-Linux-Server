"""Composed APT maintenance readiness check and future result contract.

No mutation dispatch. The independent measurement is a baseline here,
not a postcondition of an executed operation.
"""
import math
import time
from . import apt_preflight, apt_privileged, apt_postcheck, inventory, remote

need=apt_preflight.need
MAX_BYTES=2**64-1

def unsigned(value, maximum=MAX_BYTES):
    return type(value) is int and 0<=value<=maximum

def measurement(data, minimum):
    """Reject missing, contradictory or unpinned evidence."""
    need(isinstance(data,dict) and {"available_bytes","verification_passed","exit_code"}<=set(data))
    value=data["available_bytes"]
    if data["verification_passed"] is None:
        need(value is None and type(data.get("exit_code")) is int and data["exit_code"]!=0)
        return None
    need(unsigned(value) and data.get("host_key_verified") is True
         and data.get("mount")=="/" and data.get("required_min_available_bytes")==minimum
         and data.get("verification_passed") is (value>=minimum)
         and type(data.get("exit_code")) is int and data["exit_code"]==(0 if value>=minimum else 7))
    return value

def check(target,constraints,timeout,*,host_key,revalidate):
    """Run up to three fixed observations with a shared controller budget."""
    deadline=time.monotonic()+timeout
    stages={}
    effective=None
    def budget():
        remaining=deadline-time.monotonic()
        if remaining<=0:
            raise remote.RemoteError("Maintenance readiness deadline.",6)
        return min(120,math.ceil(remaining))
    def step(name,call):
        revalidate()
        stages[name]={"status":"attempted"}
        value=call(budget())
        stages[name]=value
        if time.monotonic()>deadline:
            raise remote.RemoteError("Maintenance readiness deadline.",6)
        return value
    def finish(status,code,decision):
        return {"status":status,"exit_code":code,"data":{
            "decision":decision,"stages":stages,"effective_constraints":effective,
            "approval_granted":False,"apply_enabled":False,"execution_enabled":False,
            "verification_passed":None,"mutation_attempted":False,
            "target_readiness":"observed" if any(isinstance(v.get("data"),dict)
                 and "observation" in v["data"] for v in stages.values()) else "not_checked"}}
    try:
        first=step("unprivileged",lambda t:apt_preflight.run(target,constraints,t,host_key=host_key))
        if first["exit_code"]!=0:
            return finish("blocked",first["exit_code"],"unprivileged_check_failed")
        if first["data"]["decision"]=="not_needed":
            revalidate()
            need(first["data"].get("host_key_verified") is True)
            return finish("not_needed",0,"above_controller_trigger")
        need(first["data"]["decision"]=="candidate" and first["data"].get("host_key_verified") is True)
        second=step("privileged",lambda t:apt_privileged.run(target,constraints,t,host_key=host_key))
        if second["exit_code"]!=0:
            return finish("blocked",second["exit_code"],"privileged_check_failed")
        evidence=second["data"]
        need(evidence.get("privileged_check_completed") is True
             and evidence.get("host_key_verified") is True and evidence.get("helper_digest_matched") is True
             and evidence.get("caller_identity_verified") is True)
        effective=evidence["effective_constraints"]
        low,high=effective["trigger_max_available_bytes"],effective["required_min_available_bytes"]
        need(effective.get("mount")=="/" and unsigned(low) and unsigned(high)
             and low<high and low<=constraints["trigger_max_available_bytes"]
             and high>=constraints["required_min_available_bytes"])
        baseline=step("independent_baseline",lambda t:apt_postcheck.run(target,high,t,host_key=host_key))
        value=measurement(baseline,high)
        revalidate()
        if value is None:
            return finish("error",baseline["exit_code"],"baseline_unavailable")
        if value>low:
            return finish("not_needed",0,"above_effective_trigger")
        if evidence["decision"]!="candidate":
            return finish("blocked",7,"observations_changed")
        return finish("planned",0,"candidate_only")
    except inventory.InventoryError:
        return finish("denied",3,"policy_or_inventory_changed")
    except remote.RemoteError as exc:
        return finish("error",exc.code,"readiness_evidence_unavailable")
    except (OSError,ValueError,TypeError,KeyError):
        return finish("error",7,"readiness_evidence_unavailable")

def completion(cleanup, verification, minimum):
    """Validate future apply evidence, not an authorization or dispatch API.

    Independent condition and confirmed completion are separate. A missing
    report after dispatch must be represented by None, never a zero-change
    synthetic report.
    """
    need(unsigned(minimum) and minimum>0)
    value=measurement(verification,minimum)
    observed=None if value is None else value>=minimum
    base={"outcome":"unknown","changed":None,"operation_completed":False,
          "verification_passed":None,"independent_condition_met":observed,
          "independent_available_bytes":value,"confirmed_removed_count":None}
    if cleanup is None:
        return base
    need(isinstance(cleanup,dict) and set(cleanup) in (
         {"attempted_count","confirmed_removed_count","confirmed_allocated_bytes_removed","changed",
          "before_available_bytes","after_available_bytes","condition_met","verification_passed","status"},
         {"attempted_count","confirmed_removed_count","confirmed_allocated_bytes_removed","changed",
          "before_available_bytes","after_available_bytes","condition_met","verification_passed","status","reason"}))
    attempted,removed,allocated=(cleanup[k] for k in ("attempted_count","confirmed_removed_count","confirmed_allocated_bytes_removed"))
    before,after=cleanup["before_available_bytes"],cleanup["after_available_bytes"]
    status=cleanup["status"]
    need(isinstance(status,str))
    need(unsigned(attempted,4096) and unsigned(removed,attempted) and unsigned(allocated)
         and (removed>0 or allocated==0) and cleanup["verification_passed"] is None
         and cleanup["changed"] is (True if removed else None if attempted else False)
         and (before is None or unsigned(before)) and (after is None or unsigned(after)))
    base.update(changed=cleanup["changed"],confirmed_removed_count=removed)
    if status in {"unknown","blocked"}:
        need((status=="unknown") is (attempted>0) and after is None
             and cleanup["condition_met"] is None
             and cleanup.get("reason")=="cleanup_interrupted_or_precondition_failed")
        if status=="blocked":
            base["outcome"]="blocked"
        return base
    need(status in {"not_needed","condition_observed","no_improvement","insufficient_improvement"}
         and "reason" not in cleanup and attempted==removed and unsigned(before) and unsigned(after)
         and cleanup["condition_met"] is (after>=minimum))
    if status=="not_needed":
        need(attempted==0)
        return {**base,"outcome":"not_needed","operation_completed":True}
    need((status=="condition_observed" and after>=minimum and removed>0)
         or (status=="no_improvement" and after<=before and after<minimum)
         or (status=="insufficient_improvement" and before<after<minimum))
    base["operation_completed"]=True
    if observed is None:
        return base
    return {**base,"verification_passed":observed,
            "outcome":"condition_verified" if observed else
                       "no_improvement" if value<=before else "insufficient_improvement"}
