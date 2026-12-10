"""Unreleased internal H14 attempt sequencing; excluded from check bundle.

No command line, remote operation, sudo rule or enable switch. A native
start is not released until reviewed unit/dependency and independent
functional verification are implemented. Tests substitute dispatch.
"""
import subprocess
from . import apt_target as trust, service_helper, service_model, service_target

APPLY_ENABLED = False
LAB_UNIT = "sasd-recovery-lab.service"


def native_start(unit):
    """One exact lab unit, no restart/reset/enable, no caller options."""
    trust.require(APPLY_ENABLED, "apply_not_released")
    trust.require(unit == LAB_UNIT, "native_start_lab_only")
    # Future native path; timeout cannot establish whether a queued job
    # completed. No automatic job cancellation or retry.
    return subprocess.run([service_helper.SYSTEMCTL, "--no-pager", "--no-ask-password",
                           "--job-mode=fail", "start", "--", LAB_UNIT],
                          env=service_helper.ENV, cwd="/", stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          timeout=20, check=False).returncode


def execute_attempt(ledger, grant, *, clock, revalidate, review, observe, dispatch):
    """Internal sequencing for a future trusted helper, fixture-tested only.

    All callbacks are trusted internal functions, never remote inputs.
    review must independently establish configuration/dependency safety.
    No successful native result is classified as verified. Caller must
    hold the same lock through later independent verification/completion.
    """
    trust.require(grant["unit"] == LAB_UNIT, "native_start_lab_only")
    intent = {"unit": LAB_UNIT, "action": "start-failed"}
    result = {"decision": "blocked", "attempt_reserved": False,
              "dispatch_attempted": False, "native_completed": None,
              "verification_passed": None, "changed": False}
    identity = None
    try:
        revalidate()
        trust.require(review() is True, "unit_review_not_established")
        first = service_model.assess(observe(), intent)
        if first["decision"] == "not_needed":
            result["decision"] = "not_needed"
            return result
        trust.require(first["decision"] == "candidate", "service_not_candidate")
        identity = ledger.reserve(grant, clock())
        result["attempt_reserved"] = True
        revalidate()
        trust.require(review() is True, "unit_review_not_established")
        second = service_model.assess(observe(), intent)
        trust.require(second["decision"] == "candidate" and
                      second["observation"] == first["observation"], "service_state_changed")
        revalidate()
        result.update(dispatch_attempted=True, changed=None)
        rc = dispatch(LAB_UNIT)
        trust.require(type(rc) is int, "invalid_native_result")
        result["native_completed"] = rc == 0
        if rc != 0:
            ledger.finish(identity, "failed", clock())
            result["decision"] = "native_failed"
        else:
            # Remain reserved, with no reusable authorization token.
            result["decision"] = "awaiting_independent_verification"
        return result
    except (trust.Blocked, OSError, ValueError, TimeoutError, subprocess.TimeoutExpired):
        if identity is not None:
            try:
                ledger.finish(identity, "unknown", clock())
            except (trust.Blocked, OSError, ValueError, TimeoutError):
                pass  # persisted reserved state remains fail-closed
        result["decision"] = "unknown" if identity is not None or result["dispatch_attempted"] else "blocked"
        return result
