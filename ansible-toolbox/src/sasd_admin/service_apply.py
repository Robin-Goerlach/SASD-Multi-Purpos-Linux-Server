"""Unreleased internal H14 attempt sequencing; excluded from check bundle.

No command line, remote operation, sudo rule or enable switch. A native
start is not released until reviewed unit/dependency and independent
functional verification are implemented. Tests substitute dispatch.
"""
import subprocess
import math
import time
from . import apt_target as trust, service_helper, service_model, service_target, service_postcheck, remote, inventory, service_lab_gate

APPLY_ENABLED = False
LAB_UNIT = "sasd-recovery-lab.service"
TOTAL_TIMEOUT = 240


def native_start(unit):
    """One exact lab unit, no restart/reset/enable, no caller options."""
    trust.require(APPLY_ENABLED, "apply_not_released")
    service_lab_gate.require_release()
    trust.require(unit == LAB_UNIT, "native_start_lab_only")
    # Future native path; timeout cannot establish whether a queued job
    # completed. No automatic job cancellation or retry.
    return subprocess.run([service_helper.SYSTEMCTL, "--no-pager", "--no-ask-password",
                           "--job-mode=fail", "start", "--", LAB_UNIT],
                          env=service_helper.ENV, cwd="/", stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          timeout=20, check=False).returncode


def execute_attempt(ledger, grant, *, clock, revalidate, review, observe, dispatch,
                    post_read=None, post_clock=None, post_sleep=None,
                    elapsed_clock=time.monotonic):
    """Internal sequencing for a future trusted helper, fixture-tested only.

    All callbacks are trusted internal functions, never remote inputs.
    review must independently establish configuration/dependency safety.
    Optional post_read is an internal fresh observation adapter, not an
    imported report. Caller must hold the same lock through completion.
    No public entry point supplies this adapter; native apply remains gated.
    """
    trust.require(grant["unit"] == LAB_UNIT, "native_start_lab_only")
    intent = {"unit": LAB_UNIT, "action": "start-failed"}
    result = {"decision": "blocked", "attempt_reserved": False,
              "dispatch_attempted": False, "native_completed": None,
              "verification_passed": None, "changed": False}
    identity = None
    deadline = elapsed_clock()+TOTAL_TIMEOUT

    def remaining():
        left=math.floor(deadline-elapsed_clock())
        trust.require(left>=1,"total_attempt_deadline")
        return left

    def guard():
        # Same internal lock guard used by the durable ledger itself.
        remaining()
        ledger._check()
        revalidate()
        ledger._check()
        remaining()

    try:
        remaining()
        revalidate()
        trust.require(review() is True, "unit_review_not_established")
        remaining()
        first = service_model.assess(observe(), intent)
        if first["decision"] == "not_needed":
            result["decision"] = "not_needed"
            return result
        trust.require(first["decision"] == "candidate", "service_not_candidate")
        remaining()
        identity = ledger.reserve(grant, clock())
        result["attempt_reserved"] = True
        guard()
        trust.require(review() is True, "unit_review_not_established")
        second = service_model.assess(observe(), intent)
        trust.require(second["decision"] == "candidate" and
                      second["observation"] == first["observation"], "service_state_changed")
        guard()
        trust.require(remaining()>=20,"insufficient_native_start_budget")
        result.update(dispatch_attempted=True, changed=None)
        rc = dispatch(LAB_UNIT)
        trust.require(type(rc) is int, "invalid_native_result")
        result["native_completed"] = rc == 0
        remaining()
        if rc != 0:
            ledger.finish(identity, "failed", clock())
            result["decision"] = "native_failed"
        else:
            # Remain reserved unless the same locked call obtains fresh evidence.
            result["decision"] = "awaiting_independent_verification"
            if post_read is not None:
                guard()
                trust.require(review() is True, "unit_review_not_established")
                options = {}
                if post_clock is not None:
                    options["clock"] = post_clock
                if post_sleep is not None:
                    options["sleep"] = post_sleep
                # Establish a fresh post-dispatch instance and require every
                # subsequent sample to match it. No report supplied by a caller.
                def bounded_post_read(operation,limit):
                    raw=post_read(operation,min(limit,remaining()))
                    remaining()
                    return raw

                anchor = service_postcheck.healthy_identity(service_postcheck.decode_state(
                    bounded_post_read(service_postcheck.STATE_OPERATION, 20)))
                trust.require(anchor is not None, "post_start_instance_unavailable")
                guard()
                window=min(120,remaining())
                trust.require(window>=service_postcheck.MIN_TIMEOUT,"insufficient_verification_budget")
                verified = service_postcheck.observe_window(intent, window, read=bounded_post_read,
                    revalidate=guard, expected_identity=anchor, **options)
                guard()
                trust.require(review() is True, "unit_review_not_established")
                guard()
                decision = verified["data"]["verification_passed"]
                outcome = "verified" if decision is True else "failed" if decision is False else "unknown"
                ledger.finish(identity, outcome, clock())
                result["verification_passed"] = decision
                result["decision"] = ("condition_verified" if decision is True else
                                      "verification_failed" if decision is False else "unknown")
                result["verification"] = verified["data"]
        return result
    except (trust.Blocked, OSError, ValueError, TimeoutError, subprocess.TimeoutExpired,
            remote.RemoteError, inventory.InventoryError, TypeError, KeyError):
        if identity is not None:
            try:
                ledger.finish(identity, "unknown", clock())
            except (trust.Blocked, OSError, ValueError, TimeoutError):
                pass  # persisted reserved state remains fail-closed
        result["decision"] = "unknown" if identity is not None or result["dispatch_attempted"] else "blocked"
        return result
