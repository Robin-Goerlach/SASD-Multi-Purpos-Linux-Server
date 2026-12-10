"""H14: policy-pinned, read-only failed-service recovery candidate.

No service change, approval, sudo, arbitrary command or scheduler.
The same native observation is intended for a later independent postcheck.
"""
from . import inventory, remote, svcctl

ID = "maintain/services/failed-service-recovery"
OPERATION = "maintenance.service-recovery-observe"
# Deliberately small first scope. PostgreSQL aggregate/cluster units, Pi-hole,
# SSH, firewall and network services require separate dependency/console review.
SUPPORTED_UNITS = frozenset({
    "sasd-recovery-lab.service", "apache2.service", "httpd.service",
    "nginx.service", "mariadb.service",
})
PROPERTIES = ("Id", "LoadState", "ActiveState", "SubState", "UnitFileState",
              "Result", "MainPID", "NRestarts", "Type", "CanStart",
              "RefuseManualStart", "NeedDaemonReload", "Restart")


def validate_constraints(constraints):
    """One exact unit and one future action; no wildcard or supplied argv."""
    inventory.require(isinstance(constraints, dict)
                      and set(constraints) == {"unit", "action"}
                      and isinstance(constraints["unit"], str)
                      and constraints["unit"] in SUPPORTED_UNITS
                      and constraints["action"] == "start-failed",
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
    """Strict single manager observation; no raw journal or environment."""
    need(isinstance(stdout, str) and 0 < len(stdout) <= 8192 and stdout.isascii())
    values = {}
    for line in stdout.splitlines():
        if not line:
            continue
        key, sep, value = line.partition("=")
        need(sep and key in PROPERTIES and key not in values
             and 0 < len(value) <= 255 and value.isprintable())
        values[key] = value
    need(set(values) == set(PROPERTIES))
    # Alias resolution is not an authorization to act on a different unit.
    need(values["Id"] == unit)
    for field in ("CanStart", "RefuseManualStart", "NeedDaemonReload"):
        need(values[field] in {"yes", "no"})
    for field in ("MainPID", "NRestarts"):
        number = svcctl.as_counter(values[field])
        need(number is not None)
        values[field] = number
    need(values["MainPID"] <= 2**31 - 1)
    return values


def assess(observation, constraints):
    """Candidate means a narrow observed failure, never permission to start."""
    validate_constraints(constraints)
    need(isinstance(observation, dict) and observation.get("Id") == constraints["unit"])
    blockers = []
    for key, expected in (("LoadState", "loaded"), ("UnitFileState", "enabled"),
                          ("CanStart", "yes"), ("RefuseManualStart", "no"),
                          ("NeedDaemonReload", "no"), ("Restart", "no"),
                          ("NRestarts", 0)):
        if observation.get(key) != expected:
            blockers.append(key)
    if observation.get("Type") not in {"simple", "exec", "forking", "notify"}:
        blockers.append("Type")
    if blockers:
        decision = "blocked"
    elif (observation.get("ActiveState"), observation.get("SubState")) == ("active", "running"):
        decision = "not_needed" if observation.get("MainPID", 0) > 0 else "blocked"
        if decision == "blocked":
            blockers.append("MainPID")
    elif (observation.get("ActiveState"), observation.get("SubState"),
          observation.get("Result"), observation.get("MainPID")) == ("failed", "failed", "exit-code", 0):
        decision = "candidate"
    else:
        # Inactive, transitional, start-limit, OOM, signal/core-dump and
        # unexplained failures must be investigated, not started blindly.
        decision = "blocked"
        blockers.append("failure_state_not_supported")
    return {"decision": decision, "blockers": blockers, "observation": observation,
            "unit": constraints["unit"], "proposed_action": constraints["action"],
            "approval_granted": False, "execution_enabled": False,
            "preconditions_verified": False, "privileges_verified": False,
            "verification_passed": None}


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
        need(isinstance(after, dict) and after.get("Id") == unit)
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
