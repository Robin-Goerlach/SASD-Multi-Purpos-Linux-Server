"""Controller validation of the fixed, pinned H14 target check report."""
import hashlib
import json
import re
from . import inventory, remote, service_bundle, service_helper, service_model, service_recovery

SHA = re.compile(r"[0-9a-f]{64}\Z")
REASONS = {"attempt_budget_exhausted", "previous_attempt_requires_manual_review",
           "cooldown_active", "budget_available"}
need = service_recovery.need


def interpret(raw, target, constraints):
    service_recovery.validate_constraints(constraints)
    need(isinstance(raw, str) and 0 < len(raw) <= 16384)
    try:
        report = json.loads(raw, object_pairs_hook=inventory.unique_json)
    except (ValueError, RecursionError, inventory.InventoryError) as exc:
        raise remote.RemoteError("Invalid service check evidence.") from exc
    need(isinstance(report, dict) and set(report) == {
        "schema_version", "helper_version", "operation", "changed", "apply_enabled",
        "approval_granted", "verification_passed", "caller_identity_verified",
        "caller_account", "helper_sha256", "status", "exit_code", "data"})
    digest = hashlib.sha256(service_bundle.build()).hexdigest()
    need(type(report["schema_version"]) is int and report["schema_version"] == 1
         and report["helper_version"] == service_helper.VERSION
         and report["operation"] == "service-recovery-check"
         and report["changed"] is False and report["apply_enabled"] is False
         and report["approval_granted"] is False and report["verification_passed"] is None
         and report["caller_identity_verified"] is True and report["caller_account"] == target["user"]
         and report["helper_sha256"] == digest
         and type(report["exit_code"]) is int and report["exit_code"] == 0)
    data = report["data"]
    need(isinstance(data, dict) and set(data) == {
        "decision", "unit", "action", "target_policy_sha256", "observation",
        "budget", "state_decision", "target_policy_current", "host_lock_obtained",
        "configuration_verified", "dependencies_verified"})
    need(data["unit"] == constraints["unit"] and data["action"] == constraints["action"]
         and isinstance(data["target_policy_sha256"], str) and SHA.fullmatch(data["target_policy_sha256"])
         and data["target_policy_current"] is True and data["host_lock_obtained"] is True
         and data["configuration_verified"] is False and data["dependencies_verified"] is False)
    state = service_recovery.assess(data["observation"], constraints)
    budget = data["budget"]
    need(isinstance(budget, dict) and set(budget) == {
        "attempts_used", "attempts_remaining", "cooldown_seconds", "wait_seconds", "eligible", "reason"})
    used, left, cooldown, wait, eligible, reason = (budget[k] for k in (
        "attempts_used", "attempts_remaining", "cooldown_seconds", "wait_seconds", "eligible", "reason"))
    need(type(used) is int and type(left) is int and 0 <= used <= 3 and 0 <= left <= 3
         and 1 <= used+left <= 3 and type(cooldown) is int and 300 <= cooldown <= 86400
         and (wait is None or type(wait) is int and 0 <= wait <= cooldown)
         and type(eligible) is bool and isinstance(reason, str) and reason in REASONS)
    if reason == "budget_available":
        need(eligible and left > 0 and wait == 0)
    elif reason == "cooldown_active":
        need(not eligible and used > 0 and left > 0 and wait is not None and wait > 0)
    elif reason == "attempt_budget_exhausted":
        need(not eligible and used > 0 and left == 0 and wait is None)
    else:
        need(not eligible and used > 0 and wait is None)
    decision = state["decision"]
    if decision == "candidate" and not eligible:
        decision = "blocked"
    status = "planned" if decision == "candidate" else decision
    need(data["state_decision"] == state["decision"] and data["decision"] == decision
         and report["status"] == status)
    return {"status": status, "exit_code": 7 if decision == "blocked" else 0,
            "data": {**data, "host_key_verified": True, "helper_digest_matched": True,
                     "helper_sha256": digest, "caller_identity_verified": True,
                     "privileged_check_completed": True, "target_readiness": "observed",
                     "execution_enabled": False, "apply_enabled": False,
                     "approval_granted": False, "privileges_verified": False,
                     "preconditions_verified": False, "verification_passed": None}}


def run(target, constraints, timeout, *, host_key):
    service_recovery.validate_constraints(constraints)
    result = remote.ansible_probe(target, service_helper.OPERATION, timeout, host_key=host_key)
    native = result.get("data", {})
    if result["exit_code"] != 0:
        code = 6 if native.get("rc") in {6,124} else result["exit_code"]
        return {"status": "error", "exit_code": code, "data": {
            "decision": "unknown", "privileged_check_completed": False,
            "blockers": ["delegated_probe_failed"]}}
    need(isinstance(native, dict) and type(native.get("rc")) is int and native["rc"] == 0
         and isinstance(native.get("stderr"), str))
    if native["stderr"].strip():
        return {"status": "error", "exit_code": 7, "data": {
            "decision": "unknown", "privileged_check_completed": False,
            "blockers": ["native_warning"]}}
    return interpret(native.get("stdout"), target, constraints)
