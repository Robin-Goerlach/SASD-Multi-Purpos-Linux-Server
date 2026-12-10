"""H14 independent, pinned, read-only lab functional/stability observation.

No mutation, privileged helper, attempt completion or causal recovery claim.
Only the reviewed fixed lab HTTP endpoint, never a caller-selected URL.
"""
import json
import math
from pathlib import Path
import re
import time

from . import inventory, remote, service_model, service_recovery

LAB_UNIT = "sasd-recovery-lab.service"
STATE_OPERATION = "maintenance.service-stability-observe"
FUNCTION_OPERATION = "maintenance.service-lab-http"
EXTRA = ("InvocationID", "ActiveEnterTimestampMonotonic", "ExecMainStartTimestampMonotonic")
PROPERTIES = service_model.PROPERTIES + EXTRA
INVOCATION = re.compile(r"[0-9a-f]{32}\Z")
ADDRESS = "127.0.0.1"
PORT = 18080
PATH = "/healthz"
EXPECTED_STATUS = 200
ROUNDS = 3
INTERVAL = 5
MIN_TIMEOUT = 30
MAX_TIMEOUT = 120
need = service_recovery.need


def validate_constraints(constraints):
    service_recovery.validate_constraints(constraints)
    inventory.require(constraints["unit"] == LAB_UNIT,
                      "Independent service postcheck currently supports the lab unit only.")


def state_spec():
    return remote.bounded_command("/usr/bin/systemctl", "--no-pager", "--all", "show",
                                  "--property=" + ",".join(PROPERTIES), "--", LAB_UNIT)


def functional_spec():
    # Reuse verifyctl's exact fixed HTTP backend without requiring a target
    # installation of the controller package or a general HTTP URL argument.
    source = Path(__file__).with_name("http_probe.py").read_text(encoding="utf-8")
    need(0 < len(source) <= 16384)
    return remote.bounded_command("/usr/bin/python3", "-IS", "-c", source,
                                  ADDRESS, str(PORT), ADDRESS, PATH, "http", seconds=10)


def decode_state(raw):
    need(isinstance(raw, str) and 0 < len(raw) <= 8192 and raw.isascii())
    values = {}
    for line in raw.splitlines():
        if not line:
            continue
        key, sep, value = line.partition("=")
        need(sep and key in PROPERTIES and key not in values
             and len(value) <= 255 and (not value or value.isprintable()))
        values[key] = value
    need(set(values) == set(PROPERTIES))
    base = service_recovery.decode("\n".join(k+"="+values[k] for k in service_model.PROPERTIES), LAB_UNIT)
    invocation = values["InvocationID"]
    need(invocation == "" or INVOCATION.fullmatch(invocation))
    result = {**base, "InvocationID": invocation}
    for key in EXTRA[1:]:
        number = service_model.as_counter(values[key])
        need(number is not None)
        result[key] = number
    return result


def healthy_identity(state):
    """Return a stable instance fingerprint, None for observed unhealthy state."""
    base = {k:state[k] for k in service_model.PROPERTIES}
    assessed = service_recovery.assess(base, {"unit": LAB_UNIT, "action": "start-failed"})
    if assessed["decision"] != "not_needed" or base["Result"] != "success":
        return None
    invocation = state["InvocationID"]
    active, started = (state[k] for k in EXTRA[1:])
    # An active service without instance evidence is unknown, not healthy.
    need(INVOCATION.fullmatch(invocation) and invocation != "0"*32
         and active > 0 and started > 0 and started <= active)
    return (invocation, base["MainPID"], active, started, base["NRestarts"])


def native(result):
    need(isinstance(result, dict) and type(result.get("exit_code")) is int
         and isinstance(result.get("data"), dict))
    data = result["data"]
    if result["exit_code"] != 0:
        code = 6 if data.get("rc") in (6,124) else result["exit_code"]
        raise remote.RemoteError("Independent probe failed; native output withheld.", code)
    need(type(data.get("rc")) is int and data["rc"] == 0
         and isinstance(data.get("stderr"), str) and not data["stderr"].strip()
         and isinstance(data.get("stdout"), str))
    return data["stdout"]


def functional_status(raw):
    need(isinstance(raw,str) and 0 < len(raw) <= 2048)
    try:
        report = json.loads(raw, object_pairs_hook=inventory.unique_json)
    except (ValueError, RecursionError, inventory.InventoryError) as exc:
        raise remote.RemoteError("Invalid lab HTTP evidence.") from exc
    need(isinstance(report,dict) and set(report) == {"exit_code","status","data"}
         and type(report["exit_code"]) is int and report["exit_code"] == 0
         and report["status"] == "ok" and isinstance(report["data"],dict)
         and set(report["data"]) == {"http_status","tls_verified"})
    data = report["data"]
    need(type(data["http_status"]) is int and 200 <= data["http_status"] <= 599
         and data["tls_verified"] is False)
    return data["http_status"]


def run(target, constraints, timeout, *, host_key, revalidate,
        clock=time.monotonic, sleep=time.sleep):
    """Controller transport adapter: only the exact pinned operations."""
    observed = False

    def read(operation, limit):
        nonlocal observed
        raw = native(remote.ansible_probe(target,operation,limit,host_key=host_key))
        observed = True
        return raw

    result = observe_window(constraints, timeout, read=read, revalidate=revalidate,
                            clock=clock, sleep=sleep)
    result["data"].update(host_key_verified=observed,
                          target_readiness="observed" if observed else "not_checked")
    return result


def observe_window(constraints, timeout, *, read, revalidate,
                   clock=time.monotonic, sleep=time.sleep, expected_identity=None):
    """Three state/HTTP/state rounds under one deadline and policy snapshot.

    Fixed monotonic intervals between completed rounds; every native
    observation is independently SSH-pinned and policy-revalidated.
    Success describes observed conditions only, never authorship of repair.
    """
    validate_constraints(constraints)
    inventory.require(type(timeout) is int and MIN_TIMEOUT <= timeout <= MAX_TIMEOUT,
                      "Service postcheck timeout must be 30..120 seconds.")
    deadline = clock()+timeout
    samples = []
    identity = expected_identity
    first_completed = None
    last_completed = None
    state_passed = None
    functional_passed = None
    stability_passed = None

    def remaining():
        left = deadline-clock()
        if left <= 0:
            raise remote.RemoteError("Independent verification deadline.",6)
        return left

    def probe(operation):
        revalidate()
        # Round down so an individual transport cannot exceed the budget.
        left = math.floor(remaining())
        if left < 1:
            raise remote.RemoteError("Independent verification deadline.",6)
        raw = read(operation,min(30,left))
        revalidate()
        remaining()
        return raw

    def finish(decision, code):
        elapsed = (last_completed-first_completed
                   if first_completed is not None and last_completed is not None else 0)
        passed = True if decision == "condition_observed" else (
            False if decision == "verification_failed" else None)
        return {"status": "ok" if passed is True else "verification_failed" if passed is False else "error",
                "exit_code": code, "data": {"decision": decision, "unit": LAB_UNIT,
                "functional_condition": {"perspective":"target-loopback","address":ADDRESS,
                                         "port":PORT,"path":PATH,"http_status":EXPECTED_STATUS},
                "samples":samples,"samples_required":ROUNDS,"samples_completed":len(samples),
                "minimum_interval_seconds":INTERVAL,
                "observed_window_ms":max(0,math.floor(elapsed*1000)),
                "state_passed":state_passed,"functional_passed":functional_passed,
                "stability_passed":stability_passed,"verification_passed":passed,
                "native_start_attempted":False,"repair_attributed":False,
                "attempt_ledger_changed":False,"execution_enabled":False,
                "approval_granted":False,"apply_enabled":False}}

    try:
        for index in range(ROUNDS):
            if index:
                # Reject early wakeup or a clock that did not advance.
                if remaining() <= INTERVAL:
                    raise remote.RemoteError("Independent verification deadline.",6)
                sleep(INTERVAL)
                if clock() < last_completed+INTERVAL:
                    raise remote.RemoteError("Stability interval not established.",7)
                remaining()
            before = healthy_identity(decode_state(probe(STATE_OPERATION)))
            if before is None:
                state_passed = False
                return finish("verification_failed",7)
            if identity is not None and before != identity:
                stability_passed = False
                return finish("verification_failed",7)
            status = functional_status(probe(FUNCTION_OPERATION))
            after = healthy_identity(decode_state(probe(STATE_OPERATION)))
            samples.append({"round":index+1,"http_status":status,
                            "same_instance":after is not None and before==after})
            if status != EXPECTED_STATUS:
                functional_passed = False
            if after is None:
                state_passed = False
            elif after != before:
                stability_passed = False
            if state_passed is False or functional_passed is False or stability_passed is False:
                return finish("verification_failed",7)
            identity = after
            last_completed = clock()
            if first_completed is None:
                first_completed = last_completed
        revalidate()
        remaining()
        need(last_completed-first_completed >= (ROUNDS-1)*INTERVAL)
        state_passed = functional_passed = stability_passed = True
        return finish("condition_observed",0)
    except inventory.InventoryError:
        return finish("policy_or_inventory_changed",3)
    except remote.RemoteError as exc:
        return finish("unknown",exc.code if exc.code else 7)
    except (OSError,ValueError,TypeError,KeyError,OverflowError):
        return finish("unknown",7)
