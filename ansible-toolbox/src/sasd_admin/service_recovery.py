"""H14: policy-pinned, read-only failed-service recovery candidate.

No service change, approval, sudo, arbitrary command or scheduler.
The same native observation is intended for a later independent postcheck.
"""
from . import inventory, remote, service_model
from .service_model import PROPERTIES, SUPPORTED_UNITS

ID = "maintain/services/failed-service-recovery"
OPERATION = "maintenance.service-recovery-observe"

def validate_constraints(constraints):
    inventory.require(service_model.valid_constraints(constraints),
                      "Unsupported failed-service recovery constraints.")

def observation_spec(unit):
    validate_constraints({"unit": unit, "action": "start-failed"})
    # Retain the exact-name validation from the existing svcctl backend.
    remote.service_operation_spec("service.status", unit)
    return remote.bounded_command("/usr/bin/systemctl", "--no-pager", "--all",
                                  "show", "--property=" + ",".join(PROPERTIES),
                                  "--", unit)


def need(condition):
    if not condition:
        raise remote.RemoteError("Malformed or incomplete service recovery evidence.")


def decode(stdout, unit):
    try:
        return service_model.decode(stdout, unit)
    except service_model.EvidenceError as exc:
        raise remote.RemoteError(str(exc)) from exc


def assess(observation, constraints):
    validate_constraints(constraints)
    try:
        return service_model.assess(observation, constraints)
    except service_model.EvidenceError as exc:
        raise remote.RemoteError(str(exc)) from exc


def run(target, constraints, timeout, *, host_key):
    validate_constraints(constraints)
    unit = constraints["unit"]
    result = remote.ansible_probe(target, OPERATION, timeout, unit=unit, host_key=host_key)
    native = result.get("data", {})
    if result["exit_code"] != 0:
        code = 6 if native.get("rc") == 124 else result["exit_code"]
        return {"status": "error", "exit_code": code,
                "data": {"decision": "unknown", "blockers": ["probe_failed"]}}
    need(isinstance(native, dict) and type(native.get("rc")) is int and native["rc"] == 0
         and isinstance(native.get("stderr"), str))
    if native["stderr"].strip():
        return {"status": "error", "exit_code": 7,
                "data": {"decision": "unknown", "blockers": ["native_warning"]}}
    data = assess(decode(native.get("stdout"), unit), constraints)
    data.update(host_key_verified=True, target_readiness="observed")
    decision = data["decision"]
    return {"status": "planned" if decision == "candidate" else decision,
            "exit_code": 0 if decision in {"candidate", "not_needed"} else 7,
            "data": data}


def postcondition(unit, after, *, native_completed, functional_passed):
    """Future result classifier, not a dispatch or claim of causality.

    functional_passed is a trusted independent verifyctl condition result,
    not caller authorization. The future workflow must bind it to the same
    target, approved endpoint and fresh observation.
    """
    validate_constraints({"unit": unit, "action": "start-failed"})
    need(native_completed is None or type(native_completed) is bool)
    need(functional_passed is None or type(functional_passed) is bool)
    if after is None:
        state_passed = None
    else:
        try:
            service_model.validate_observation(after, unit)
        except service_model.EvidenceError as exc:
            raise remote.RemoteError(str(exc)) from exc
        state_passed = (after.get("LoadState"), after.get("ActiveState"),
                        after.get("SubState")) == ("loaded", "active", "running")
        pid = after.get("MainPID")
        state_passed = state_passed and type(pid) is int and 0 < pid <= 2**31 - 1
    if native_completed is None or state_passed is None:
        decision = "unknown"
    elif not native_completed:
        decision = "native_failed"
    elif not state_passed or functional_passed is False:
        decision = "verification_failed"
    elif functional_passed is None:
        decision = "unknown"
    else:
        decision = "condition_met"
    return {"decision": decision, "state_passed": state_passed,
            "functional_passed": functional_passed,
            "verification_passed": True if decision == "condition_met" else
            False if decision == "verification_failed" else None}
