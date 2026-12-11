"""Internal RPM rehearsal only, no native cleanup adapter.

Controller precheck JSON and internal review flags are NOT authorization.
The test-only callback is not exposed by CLI, helper, sudo or remote
operation. Real provider dispatch remains unconditionally denied.
"""
from datetime import datetime,timezone
import math
import os
import subprocess
import time
from . import apt_target as trust, service_target as shared
from . import rpm_cache_strategy as strategy, rpm_cache_postcheck as post
from . import rpm_cache_helper as helper, rpm_cache_preflight as rpm, remote

TOTAL_SECONDS=150
require=trust.require


def check_baseline(provider,baseline,constraints,clock):
    require(isinstance(baseline,post.Snapshot) and baseline.provider==provider
            and 0<=clock()-baseline.captured_at<=post.MAX_BASELINE_AGE
            and 0<=baseline.available<=constraints["trigger_max_available_bytes"]
            and post.allocated(baseline)>0,"baseline_not_current_or_no_pressure")


def check_hints(provider,caller,policy,now):
    evidence=helper.check(provider,caller,now=now)
    grant,digest=policy
    constraints={key:grant[key] for key in ("mount","trigger_max_available_bytes",
                                           "required_min_available_bytes")}
    require(evidence["provider"]==provider and evidence["constraints"]==constraints
            and evidence["target_policy_sha256"]==digest
            and evidence["target_policy_current"] is True,"target_policy_changed")
    hints=evidence["lock_observation"]
    require(hints["decision"]=="no_selected_hint_observed" and hints["snapshot_unchanged"] is True
            and all(type(hints[k]) is int and hints[k]==0 for k in (
                "present_markers","nonempty_markers","matching_kernel_locks","matching_kernel_waiters"))
            and hints["native_lock_verified"] is False
            and hints["exclusive_access_verified"] is False,"native_lock_hints_require_review")
    return evidence


def rehearse(provider,caller,ledger,*,review,precheck_raw,simulate,
             now=lambda:datetime.now(timezone.utc),elapsed=time.monotonic,
             wall=shared.read_clock,capture=None,verify=None):
    """Test-substituted sequence under one held scenario lock.

    No native operation exists. The supplied callable is only an internal
    test seam; never expose it to an external request. Reservation precedes
    simulation; no retry or refund even after selected conditions.
    """
    capture=post.capture if capture is None else capture
    verify=post.verify if verify is None else verify
    deadline=elapsed()+TOTAL_SECONDS
    result={"decision":"blocked","attempt_reserved":False,"simulation_called":False,
            "selected_conditions_observed":False,"manual_review_required":True,
            "verification_passed":None,"repair_attributed":False,
            "native_lock_verified":False,"approval_granted":False,"apply_enabled":False}
    identity=None

    def remaining():
        left=math.floor(deadline-elapsed())
        require(left>=1,"attempt_deadline")
        return left

    def guard(policy):
        remaining()
        ledger._check()
        require(helper.load_policy(provider,caller,now())==policy,"target_policy_changed")
        ledger._check()
        remaining()

    try:
        require(os.getuid()==0 and os.geteuid()==0,"root_required")
        require(strategy.assess(provider,review)["decision"]=="review_candidate_only",
                "review_not_established")
        ledger._check()
        policy=helper.load_policy(provider,caller,now())
        grant,digest=policy
        constraints={k:grant[k] for k in ("mount","trigger_max_available_bytes",
                                          "required_min_available_bytes")}
        require(constraints["required_min_available_bytes"]<=post.native.MAX_BYTES,
                "threshold_exceeds_observation_range")
        # Controller evidence is a review input only, not a root assertion.
        observation=rpm.decode(precheck_raw,provider)
        require(rpm.assess(observation,constraints)["decision"]=="review_candidate_only",
                "precheck_not_candidate")
        require(ledger.inspect()["eligible"],"manual_review_required")
        hints=check_hints(provider,caller,policy,now)
        first=capture(provider,clock=elapsed,deadline=deadline)
        check_baseline(provider,first,constraints,elapsed)
        require(len(first.packages)==observation["package_count"]
                and post.allocated(first)==observation["package_allocated_bytes"],
                "package_observation_changed")
        guard(policy)
        require(check_hints(provider,caller,policy,now)==hints,"lock_evidence_changed")
        require(remaining()>=post.WINDOW_SECONDS+1,"insufficient_postcheck_budget")
        stamp=wall()
        require(first.identity[0]==(stamp.boot_id+"\n").encode("ascii"),"attempt_boot_changed")
        identity=ledger.reserve(provider,digest,stamp)
        result["attempt_reserved"]=True
        guard(policy)
        second=capture(provider,clock=elapsed,deadline=deadline)
        check_baseline(provider,second,constraints,elapsed)
        require(post.equivalent(first,second),"candidate_changed")
        require(check_hints(provider,caller,policy,now)==hints,"lock_evidence_changed")
        guard(policy)
        require(remaining()>=post.WINDOW_SECONDS+1,"insufficient_postcheck_budget")
        check_baseline(provider,second,constraints,elapsed)
        result["simulation_called"]=True
        require(simulate() is True,"simulation_outcome_unknown")
        guard(policy)
        require(remaining()>=post.WINDOW_SECONDS,"insufficient_postcheck_budget")
        observed=verify(second,constraints["required_min_available_bytes"],clock=elapsed)
        guard(policy)
        require(check_hints(provider,caller,policy,now)==hints,"lock_evidence_changed")
        guard(policy)
        selected=(isinstance(observed,dict) and observed.get("decision")=="selected_conditions_observed"
                  and observed.get("selected_conditions_observed") is True
                  and type(observed.get("samples_completed")) is int
                  and observed["samples_completed"]==post.ROUNDS
                  and observed.get("selected_protected_metadata_unchanged") is True
                  and observed.get("space_condition_met") is True
                  and observed.get("verification_passed") is None
                  and observed.get("native_lock_verified") is False
                  and observed.get("approval_granted") is False
                  and observed.get("apply_enabled") is False)
        outcome="selected_conditions_observed" if selected else "unknown"
        ledger.finish(provider,identity,outcome,wall())
        result.update(decision=outcome,selected_conditions_observed=selected)
    except (trust.Blocked,remote.RemoteError,OSError,ValueError,TypeError,KeyError,IndexError,
            OverflowError,subprocess.TimeoutExpired):
        if identity is not None:
            result["decision"]="unknown"
            try:
                ledger.finish(provider,identity,"unknown" if result["simulation_called"] else
                              "not_dispatched",wall())
            except (trust.Blocked,OSError,ValueError,TypeError):
                pass
        # A partial reserve may exist even when attempt_reserved is false.
    return result


def native_apply():
    strategy.require_release()
