"""Combined H14 readiness; observation only, no attempt reservation or apply."""
import math
import time
from . import inventory, remote, service_recovery, service_privileged

ID = service_recovery.ID


def check(target, constraints, timeout, *, host_key, revalidate, clock=time.monotonic):
    service_recovery.validate_constraints(constraints)
    inventory.require(type(timeout) is int and 1 <= timeout <= 120, "Timeout must be 1..120 seconds.")
    deadline = clock()+timeout
    stages = {}
    observed = False

    def finish(decision, code):
        return {"status":"planned" if decision=="candidate_only" else
                "not_needed" if decision=="not_needed" else "denied" if code==3 else
                "blocked" if code==7 else "error", "exit_code":code,
                "data":{"decision":decision,"stages":stages,"host_key_verified":observed,
                        "target_readiness":"observed" if observed else "not_checked",
                        "approval_granted":False,"apply_enabled":False,"execution_enabled":False,
                        "configuration_verified":False,"dependencies_verified":False,
                        "preconditions_verified":False,"privileges_verified":False,
                        "verification_passed":None,"mutation_attempted":False}}

    def step(name, fn):
        nonlocal observed
        revalidate()
        left = math.floor(deadline-clock())
        if left < 1:
            raise remote.RemoteError("Service readiness deadline.",6)
        value = fn(target,constraints,min(45,left),host_key=host_key)
        service_recovery.need(isinstance(value,dict) and type(value.get("exit_code")) is int
                              and isinstance(value.get("data"),dict))
        data = value["data"]
        stages[name] = {"decision":data.get("decision"),"exit_code":value["exit_code"]}
        if data.get("host_key_verified") is True:
            observed = True
        revalidate()
        if clock() >= deadline:
            raise remote.RemoteError("Service readiness deadline.",6)
        return value

    def observation(value):
        data = value["data"]
        service_recovery.need(data.get("host_key_verified") is True)
        obs = data.get("observation")
        return obs, service_recovery.assess(obs,constraints)["decision"]

    try:
        first = step("initial_state",service_recovery.run)
        if first["exit_code"] != 0:
            return finish("initial_state_blocked_or_unknown",first["exit_code"])
        initial, initial_decision = observation(first)
        service_recovery.need(first["data"]["decision"]==initial_decision)
        if initial_decision == "not_needed":
            return finish("not_needed",0)
        service_recovery.need(initial_decision=="candidate")
        second = step("delegated_readiness",service_privileged.run)
        if second["exit_code"] != 0:
            return finish("delegated_blocked_or_unknown",second["exit_code"])
        delegated, delegated_decision = observation(second)
        evidence=second["data"]
        service_recovery.need(all(evidence.get(k) is True for k in (
            "privileged_check_completed","caller_identity_verified","helper_digest_matched",
            "target_policy_current","host_lock_obtained")))
        if delegated_decision != "candidate" or evidence.get("decision")!="candidate" or delegated!=initial:
            return finish("observations_changed",7)
        service_recovery.need(isinstance(evidence.get("budget"),dict) and
                              evidence["budget"].get("eligible") is True)
        third = step("independent_state",service_recovery.run)
        if third["exit_code"] != 0:
            return finish("final_state_blocked_or_unknown",third["exit_code"])
        final, final_decision=observation(third)
        if final_decision!="candidate" or third["data"]["decision"]!="candidate" or final!=delegated:
            return finish("observations_changed",7)
        return finish("candidate_only",0)
    except inventory.InventoryError:
        return finish("policy_or_inventory_changed",3)
    except remote.RemoteError as exc:
        return finish("evidence_unavailable",exc.code or 7)
    except (OSError,ValueError,TypeError,KeyError,OverflowError):
        return finish("evidence_unavailable",7)
