"""Internal H15 integration plan and attempt-bound observation.

No native signal dispatch exists. The rehearsal is an internal callback
sequence for fixture tests, not a released root helper. Review booleans
and callbacks must never be accepted from a remote caller.
"""
from datetime import datetime,timezone
import math
import subprocess
import time
from . import apt_target as trust, log_reopen_strategy as strategy
from . import log_reopen_helper as helper, log_reopen_postcheck as post
from . import log_reopen_probe as probe, service_target as shared

TOTAL_SECONDS=150
MIN_POST_SECONDS=post.WINDOW_SECONDS
require=trust.require


def same_candidate(first,second):
    """Ignore measurement time and free-space drift, not inode identity."""
    return (first.boot,first.identity,first.directory,first.uid,first.old,first.filesystem)==(
            second.boot,second.identity,second.directory,second.uid,second.old,second.filesystem)


def check_candidate(baseline,grant,clock):
    require(isinstance(baseline,post.Baseline)
            and baseline.old[3]>=grant["minimum_allocated_bytes"]
            and 0<=clock()-baseline.captured_at<=post.MAX_BASELINE_AGE,
            "baseline_not_current_or_below_threshold")


def plan(caller,ledger,*,review,now=lambda:datetime.now(timezone.utc),
         clock=time.monotonic,capture=None):
    """Fresh internal read-only plan, under an already held H15 lock.

    No persistence or authorization. Actual capture checks exact fixture,
    selected holder evidence and filesystem; review flags are placeholders.
    """
    capture=post.capture if capture is None else capture
    ledger._check()
    policy=helper.load_policy(caller,now())
    budget=ledger.inspect()
    require(budget["eligible"],"manual_review_required")
    baseline=capture(clock=clock)
    check_candidate(baseline,policy[0],clock)
    observation={"unit":probe.UNIT,"observation_complete":True,
                 "unique_unlinked_files":1,"matching_descriptors":2}
    references={"scope":"visible_process_leaders_fd_and_maps","scan_status":"observed",
                "snapshot_unchanged":True,"holder_process_count":1,"main_fd_count":2,
                "other_fd_count":0,"main_mapping_count":0,"other_mapping_count":0}
    decision=strategy.assess(probe.UNIT,observation,references,review)
    require(decision["decision"]=="review_candidate_only","review_not_established")
    require(helper.load_policy(caller,now())==policy,"target_policy_changed")
    ledger._check()
    return policy,baseline


def rehearse(caller,ledger,*,review,simulate,now=lambda:datetime.now(timezone.utc),
             elapsed=time.monotonic,wall=shared.read_clock,capture=None,verify=None):
    """Internal orchestration for substituted lab fixtures only.

    simulate is a trusted test callback, never a native signal adapter.
    There is no public call site. A reservation is spent before this
    callback; even positive selected observations do not verify recovery.
    """
    capture=post.capture if capture is None else capture
    verify=post.verify if verify is None else verify
    deadline=elapsed()+TOTAL_SECONDS
    result={"decision":"blocked","attempt_reserved":False,"simulation_called":False,
            "selected_conditions_observed":False,"verification_passed":None,
            "repair_attributed":False,"approval_granted":False,"apply_enabled":False}
    identity=None

    def remaining():
        left=math.floor(deadline-elapsed())
        require(left>=1,"attempt_deadline")
        return left

    def guard(policy):
        remaining()
        ledger._check()
        require(helper.load_policy(caller,now())==policy,"target_policy_changed")
        ledger._check()
        remaining()

    try:
        policy,first=plan(caller,ledger,review=review,now=now,clock=elapsed,capture=capture)
        guard(policy)
        require(remaining()>=MIN_POST_SECONDS+1,"insufficient_postcheck_budget")
        stamp=wall()
        require(stamp.boot_id==first.boot,"attempt_boot_changed")
        identity=ledger.reserve(policy[1],stamp)
        result["attempt_reserved"]=True
        guard(policy)
        second=capture(clock=elapsed)
        check_candidate(second,policy[0],elapsed)
        require(same_candidate(first,second),"candidate_changed")
        guard(policy)
        require(remaining()>=MIN_POST_SECONDS+1,"insufficient_postcheck_budget")
        check_candidate(second,policy[0],elapsed)
        result["simulation_called"]=True
        require(simulate() is True,"simulation_outcome_unknown")
        guard(policy)
        require(remaining()>=MIN_POST_SECONDS,"insufficient_postcheck_budget")
        observed=verify(second,clock=elapsed)
        guard(policy)
        selected=(isinstance(observed,dict)
                  and observed.get("decision")=="selected_conditions_observed"
                  and observed.get("selected_conditions_observed") is True
                  and observed.get("samples_completed")==post.ROUNDS
                  and observed.get("verification_passed") is None
                  and observed.get("apply_enabled") is False
                  and observed.get("approval_granted") is False)
        outcome="selected_conditions_observed" if selected else "unknown"
        ledger.finish(identity,outcome,wall())
        result.update(decision=outcome,selected_conditions_observed=selected)
    except (trust.Blocked,OSError,ValueError,TypeError,KeyError,OverflowError,
            subprocess.TimeoutExpired):
        if identity is not None:
            result["decision"]="unknown"
            try:
                ledger.finish(identity,"unknown" if result["simulation_called"] else
                              "not_dispatched",wall())
            except (trust.Blocked,OSError,ValueError,TypeError):
                pass
        # A failed reserve may have left a partial record. Never imply retry.
        result["manual_review_required"]=True
    return result


def native_apply():
    """Unconditionally unavailable; no callback or dispatch argument."""
    strategy.require_release()
