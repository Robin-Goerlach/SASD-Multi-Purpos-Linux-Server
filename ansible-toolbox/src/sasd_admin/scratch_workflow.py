"""Pinned scratch readiness, check-only. No apply dispatch."""
import hashlib
import json
import math
import time
from . import apt_preflight, apt_postcheck, apt_workflow, apt_privileged
from . import inventory, remote, scratch_bundle, scratch_target

ID="maintain/filesystem/tmp-scratch-cleanup"
need=apt_preflight.need
unsigned=apt_workflow.unsigned

def interpret(raw,target,constraints):
    need(isinstance(raw,str) and 0<len(raw)<=16384)
    try:
        report=json.loads(raw,object_pairs_hook=inventory.unique_json)
    except (ValueError,RecursionError,inventory.InventoryError) as exc:
        raise remote.RemoteError("Invalid scratch check evidence.") from exc
    need(isinstance(report,dict) and set(report)=={
        "schema_version","helper_version","operation","changed","apply_enabled",
        "approval_granted","verification_passed","caller_identity_verified","caller_account",
        "helper_sha256","status","exit_code","data"})
    digest=hashlib.sha256(scratch_bundle.build()).hexdigest()
    need(type(report["schema_version"]) is int and report["schema_version"]==1
         and report["helper_version"]==scratch_target.VERSION and report["operation"]=="scratch-check"
         and report["changed"] is False and report["apply_enabled"] is False
         and report["approval_granted"] is False and report["verification_passed"] is None
         and report["caller_identity_verified"] is True and report["caller_account"]==target["user"]
         and report["helper_sha256"]==digest and type(report["exit_code"]) is int
         and report["exit_code"]==0)
    data=report["data"]
    need(isinstance(data,dict) and set(data)=={
        "decision","active_count","recent_discard_count","eligible_count","eligible_allocated_bytes",
        "root_available_bytes","effective_constraints","changed","apply_enabled",
        "approval_granted","verification_passed","caller_identity_verified"})
    need(all(data[key] is False for key in ("changed","apply_enabled","approval_granted",
                                            "caller_identity_verified"))
         and data["verification_passed"] is None)
    counts=("active_count","recent_discard_count","eligible_count")
    need(all(unsigned(data[key],4094) for key in counts)
         and sum(data[key] for key in counts)<=4094
         and unsigned(data["eligible_allocated_bytes"]) and unsigned(data["root_available_bytes"])
         and (data["eligible_count"]>0 or data["eligible_allocated_bytes"]==0))
    limits=data["effective_constraints"]
    need(isinstance(limits,dict) and set(limits)=={"mount","trigger_max_available_bytes",
                                                  "required_min_available_bytes"} and limits["mount"]=="/")
    low,high=limits["trigger_max_available_bytes"],limits["required_min_available_bytes"]
    effective=apt_privileged.intersect(constraints,low,high)
    free=data["root_available_bytes"]
    native="not_needed" if free>low else "candidate" if data["eligible_allocated_bytes"] else "no_eligible_scratch"
    need(native in {"candidate","not_needed"} and data["decision"]==native
         and report["status"]==("planned" if native=="candidate" else "not_needed"))
    decision="not_needed" if free>effective["trigger_max_available_bytes"] else "candidate"
    need(decision!="candidate" or data["eligible_allocated_bytes"]>0)
    return {"status":"planned" if decision=="candidate" else "not_needed","exit_code":0,
            "data":{"decision":decision,"observation":{key:data[key] for key in
                     (*counts,"eligible_allocated_bytes","root_available_bytes")},
                    "effective_constraints":effective,"host_key_verified":True,
                    "caller_identity_verified":True,"helper_digest_matched":True,
                    "helper_sha256":digest,"privileged_check_completed":True,
                    "apply_enabled":False,"approval_granted":False,"verification_passed":None}}

def privileged(target,constraints,timeout,*,host_key):
    result=remote.ansible_probe(target,"maintenance.scratch-privileged-check",timeout,host_key=host_key)
    if result["exit_code"]!=0:
        code=6 if result.get("data",{}).get("rc")==124 else result["exit_code"]
        return {"status":"error","exit_code":code,"data":{"decision":"unknown",
                    "privileged_check_completed":False,"blockers":["delegated_probe_failed"]}}
    native=result.get("data",{})
    need(isinstance(native,dict) and isinstance(native.get("stderr",""),str))
    if native.get("stderr","").strip():
        return {"status":"error","exit_code":7,"data":{"decision":"unknown",
                    "privileged_check_completed":False,"blockers":["native_warning"]}}
    return interpret(native.get("stdout"),target,constraints)

def check(target,constraints,timeout,*,host_key,revalidate):
    deadline=time.monotonic()+timeout
    stages={}
    effective=None
    def step(name,call):
        revalidate()
        remaining=deadline-time.monotonic()
        if remaining<=0:
            raise remote.RemoteError("Maintenance readiness deadline.",6)
        stages[name]={"status":"attempted"}
        value=call(min(120,math.ceil(remaining)))
        stages[name]=value
        if time.monotonic()>deadline:
            raise remote.RemoteError("Maintenance readiness deadline.",6)
        return value
    def finish(status,code,decision):
        observed=any(v.get("host_key_verified") is True or
                     (isinstance(v.get("data"),dict) and v["data"].get("host_key_verified") is True)
                     for v in stages.values())
        return {"status":status,"exit_code":code,"data":{
            "decision":decision,"stages":stages,"effective_constraints":effective,
            "approval_granted":False,"apply_enabled":False,"execution_enabled":False,
            "verification_passed":None,"mutation_attempted":False,
            "host_key_verified":observed,"target_readiness":"observed" if observed else "not_checked"}}
    try:
        minimum=constraints["required_min_available_bytes"]
        first=step("root_baseline",lambda t:apt_postcheck.run(target,minimum,t,host_key=host_key))
        free=apt_workflow.measurement(first,minimum)
        if free is None:
            return finish("error",first["exit_code"],"baseline_unavailable")
        if free>constraints["trigger_max_available_bytes"]:
            revalidate()
            return finish("not_needed",0,"above_controller_trigger")
        second=step("privileged",lambda t:privileged(target,constraints,t,host_key=host_key))
        if second["exit_code"]!=0:
            return finish("blocked",second["exit_code"],"privileged_check_failed")
        evidence=second["data"]
        need(all(evidence.get(k) is True for k in ("privileged_check_completed","host_key_verified",
                                                   "helper_digest_matched","caller_identity_verified")))
        effective=evidence["effective_constraints"]
        low,high=effective["trigger_max_available_bytes"],effective["required_min_available_bytes"]
        need(effective["mount"]=="/" and unsigned(low) and unsigned(high) and low<high
             and low<=constraints["trigger_max_available_bytes"] and high>=minimum)
        last=step("independent_baseline",lambda t:apt_postcheck.run(target,high,t,host_key=host_key))
        value=apt_workflow.measurement(last,high)
        revalidate()
        if value is None:
            return finish("error",last["exit_code"],"baseline_unavailable")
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
