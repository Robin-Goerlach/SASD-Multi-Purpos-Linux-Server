"""Shared stdlib-only H14 state model, used by controller and target helper."""
# Deliberately small first scope. PostgreSQL aggregate/cluster units, Pi-hole,
# SSH, firewall and network services require separate dependency/console review.
SUPPORTED_UNITS = frozenset({
    "sasd-recovery-lab.service", "apache2.service", "httpd.service",
    "nginx.service", "mariadb.service",
})
PROPERTIES = ("Id", "LoadState", "ActiveState", "SubState", "UnitFileState",
              "Result", "MainPID", "NRestarts", "Type", "CanStart",
              "RefuseManualStart", "NeedDaemonReload", "Restart")



class EvidenceError(ValueError):
    """Invalid or inconsistent manager evidence."""


def valid_constraints(constraints):
    return (isinstance(constraints, dict) and set(constraints) == {"unit", "action"}
            and isinstance(constraints["unit"], str)
            and constraints["unit"] in SUPPORTED_UNITS
            and constraints["action"] == "start-failed")


def as_counter(value):
    if not isinstance(value, str) or not value.isascii() or not value.isdecimal() or len(value) > 20:
        return None
    number = int(value)
    return number if number < 2**64-1 else None


def validate_observation(observation, unit):
    """Validate already parsed evidence without coercing types."""
    need(isinstance(observation, dict) and set(observation) == set(PROPERTIES)
         and observation["Id"] == unit and isinstance(unit, str) and unit in SUPPORTED_UNITS)
    for key in PROPERTIES:
        value = observation[key]
        if key in {"MainPID", "NRestarts"}:
            need(type(value) is int and 0 <= value < 2**64-1)
        else:
            need(isinstance(value, str) and 0 < len(value) <= 255
                 and value.isascii() and value.isprintable())
    need(observation["MainPID"] <= 2**31-1)
    for key in ("CanStart", "RefuseManualStart", "NeedDaemonReload"):
        need(observation[key] in {"yes", "no"})
    return observation


def need(condition):
    if not condition:
        raise EvidenceError("Malformed or incomplete service recovery evidence.")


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
        number = as_counter(values[field])
        need(number is not None)
        values[field] = number
    need(values["MainPID"] <= 2**31 - 1)
    return values


def assess(observation, constraints):
    """Candidate means a narrow observed failure, never permission to start."""
    need(valid_constraints(constraints))
    validate_observation(observation, constraints["unit"])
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

