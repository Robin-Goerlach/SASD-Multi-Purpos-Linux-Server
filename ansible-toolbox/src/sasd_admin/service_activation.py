"""Policy-pinned review of a desired runtime state, never a service change.

Initial scope is the existing synthetic H14 lab unit. H14's frozen
model and helpers remain unchanged. No enable/disable/mask/start or
stop route; no inference of intent from systemd enablement.
"""
from . import inventory, remote, service_model

ID="maintain/services/inactive-service-activation"
OPERATION="maintenance.service-activation-observe"
UNIT="sasd-recovery-lab.service"
EXTRA=("Job","TriggeredBy","StopWhenUnneeded")
PROPERTIES=service_model.PROPERTIES+EXTRA
DESIRED={"running","stopped","on-demand"}


def validate_constraints(constraints):
    inventory.require(isinstance(constraints,dict)
        and set(constraints)=={"unit","action","desired_state"}
        and constraints["unit"]==UNIT and constraints["action"]=="review-activation"
        and isinstance(constraints["desired_state"],str)
        and constraints["desired_state"] in DESIRED,
        "Unsupported activation review constraints.")


def need(condition):
    if not condition:
        raise remote.RemoteError("Invalid activation observation; raw evidence withheld.")


def observation_spec(unit):
    inventory.require(unit==UNIT,"Only the exact activation lab unit is supported.")
    remote.service_operation_spec("service.status",unit)
    return remote.bounded_command("/usr/bin/systemctl","--no-pager","--all","show",
                                  "--property="+",".join(PROPERTIES),"--",UNIT)


def decode(stdout,unit):
    need(unit==UNIT and isinstance(stdout,str) and 0<len(stdout)<=8192 and stdout.isascii())
    values={}
    for line in stdout.splitlines():
        if not line:
            continue
        key,sep,value=line.partition("=")
        need(sep and key in PROPERTIES and key not in values
             and len(value)<=255 and (not value or value.isprintable()))
        values[key]=value
    need(set(values)==set(PROPERTIES))
    try:
        core=service_model.decode("\n".join(k+"="+values[k] for k in service_model.PROPERTIES),unit)
    except service_model.EvidenceError as exc:
        raise remote.RemoteError("Invalid activation observation.") from exc
    # systemctl may render a null job as an empty value or zero. Other
    # printable representations are NOT interpreted as absence.
    need(values["StopWhenUnneeded"] in {"yes","no"})
    return {**core,"pending_job_hint":values["Job"] not in {"","0"},
            "trigger_source_hint":bool(values["TriggeredBy"]),
            "stop_when_unneeded":values["StopWhenUnneeded"]=="yes"}


def assess(observation,constraints):
    validate_constraints(constraints)
    hints={"pending_job_hint","trigger_source_hint","stop_when_unneeded"}
    need(isinstance(observation,dict) and set(observation)==set(service_model.PROPERTIES)|hints
         and all(type(observation[k]) is bool for k in hints))
    try:
        service_model.validate_observation({k:observation[k] for k in service_model.PROPERTIES},UNIT)
    except service_model.EvidenceError as exc:
        raise remote.RemoteError("Invalid activation observation.") from exc
    desired=constraints["desired_state"]
    active=observation["ActiveState"]
    sub=observation["SubState"]
    result={"unit":UNIT,"desired_state":desired,"observation":observation,
            "decision":"blocked","blockers":[],"approval_granted":False,
            "execution_enabled":False,"apply_enabled":False,"verification_passed":None,
            "preconditions_verified":False,"privileges_verified":False,
            "dependencies_verified":False,"administrator_intent_verified":False}
    blockers=result["blockers"]
    if observation["LoadState"]!="loaded":
        blockers.append("unit_not_loaded")
    if observation["UnitFileState"] in {"masked","masked-runtime"}:
        blockers.append("unit_masked")
    if observation["pending_job_hint"] or active in {"activating","deactivating","reloading","refreshing"}:
        blockers.append("transition_or_job_observed")
    if observation["NeedDaemonReload"]!="no":
        blockers.append("manager_reload_needed")
    if blockers:
        return result
    if active=="failed":
        blockers.append("failed_state_requires_separate_recovery_review")
        return result
    running=(active,sub)==("active","running") and observation["MainPID"]>0
    stopped=(active,sub)==("inactive","dead") and observation["MainPID"]==0 and observation["Result"]=="success"
    if not (running or stopped):
        blockers.append("runtime_state_not_supported")
        return result
    if desired=="on-demand":
        result["decision"]="on_demand_no_action"
        return result
    if desired=="stopped":
        result["decision"]="desired_state_observed" if stopped else "unexpected_running_review"
        return result
    if running:
        result["decision"]="desired_state_observed"
        return result
    for key,expected in (("UnitFileState","enabled"),("CanStart","yes"),
                         ("RefuseManualStart","no"),("Restart","no"),("NRestarts",0)):
        if observation[key]!=expected:
            blockers.append(key)
    if observation["Type"] not in {"simple","exec"}:
        blockers.append("Type")
    if observation["trigger_source_hint"] or observation["stop_when_unneeded"]:
        blockers.append("demand_activation_or_auto_stop_hint")
    if not blockers:
        result["decision"]="review_candidate_only"
    return result


def run(target,constraints,timeout,*,host_key):
    validate_constraints(constraints)
    response=remote.ansible_probe(target,OPERATION,timeout,unit=UNIT,host_key=host_key)
    data=response.get("data",{})
    if response["exit_code"]!=0:
        return {"status":"error","exit_code":6 if data.get("rc")==124 else response["exit_code"],
                "data":{"decision":"unknown","approval_granted":False,"apply_enabled":False}}
    need(isinstance(data,dict) and type(data.get("rc")) is int and data["rc"]==0
         and isinstance(data.get("stderr"),str))
    if data["stderr"].strip():
        return {"status":"error","exit_code":7,"data":{"decision":"unknown",
                    "approval_granted":False,"apply_enabled":False}}
    result=assess(decode(data.get("stdout"),UNIT),constraints)
    result.update(host_key_verified=True,target_readiness="observed")
    decision=result["decision"]
    return {"status":"planned" if decision=="review_candidate_only" else
            "not_needed" if decision in {"desired_state_observed","on_demand_no_action"} else "blocked",
            "exit_code":0 if decision in {"review_candidate_only","desired_state_observed","on_demand_no_action"} else 7,
            "data":result}
