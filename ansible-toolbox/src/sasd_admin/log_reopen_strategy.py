"""Internal H15 strategy review, deliberately outside the check-only bundle.

A strategy is descriptive metadata, never a generic signal interface.
No dispatcher, sudo rule, CLI, external approval token or native apply.
"""
from . import apt_target as trust, log_reopen_probe as probe

APPLY_ENABLED=False
PROFILE="h15-disposable-fixture-v2"
REVIEW_FIELDS=("synthetic_fixture_confirmed","effective_configuration_reviewed",
               "service_identity_reviewed","retention_disposition_reviewed",
               "incident_cleared","administrator_intent_confirmed",
               "independent_baseline_available","attempt_boundary_reviewed")
OPEN_GATES=("actual_bookworm_acceptance","complete_reference_risk_review",
            "trusted_privileged_packaging","attempt_ledger_and_outer_deadline",
            "independent_postcheck","incident_and_evidence_retention_acceptance")


def describe(unit):
    trust.require(unit==probe.UNIT,"unsupported_reopen_strategy")
    return {"profile":PROFILE,"unit":probe.UNIT,"mechanism":"fixture-specific-SIGHUP",
            "target":"main-process-only","request_limit_per_instance":1,
            "creates_new_file_exclusively":True,"retains_old_on_preparation_failure":True,
            "restarts_service":False,"truncates_file":False,
            "may_release_unlinked_evidence":True,"native_dispatch_available":False,
            "approval_granted":False,"apply_enabled":False}


def assess(unit,observation,holders,review):
    """Pure internal planning classification; never authorizes or dispatches.

    Review flags are placeholders for future trusted local evidence, not
    externally supplied attestations. No public call accepts them.
    """
    strategy=describe(unit)
    trust.require(isinstance(review,dict) and set(review)==set(REVIEW_FIELDS)
                  and all(type(value) is bool for value in review.values()),
                  "invalid_internal_review")
    blockers=[name for name in REVIEW_FIELDS if review[name] is not True]
    trust.require(isinstance(observation,dict) and observation.get("unit")==probe.UNIT
                  and observation.get("observation_complete") is True
                  and type(observation.get("unique_unlinked_files")) is int
                  and type(observation.get("matching_descriptors")) is int,
                  "observation_unavailable")
    if observation["unique_unlinked_files"]!=1 or observation["matching_descriptors"]!=2:
        blockers.append("fixture_reference_shape_mismatch")
    trust.require(isinstance(holders,dict),"holder_evidence_unavailable")
    fields=("holder_process_count","main_fd_count","other_fd_count",
            "main_mapping_count","other_mapping_count")
    if (holders.get("scope")!="visible_process_leaders_fd_and_maps"
            or holders.get("scan_status")!="observed"
            or holders.get("snapshot_unchanged") is not True
            or any(type(holders.get(name)) is not int for name in fields)
            or tuple(holders.get(name) for name in fields)!=(1,2,0,0,0)):
        blockers.append("selected_reference_evidence_not_clear")
    return {**strategy,"decision":"blocked" if blockers else "review_candidate_only",
            "blockers":blockers,"remaining_release_gates":list(OPEN_GATES),
            "all_holders_verified":False,"verification_passed":None}


def require_release():
    trust.require(APPLY_ENABLED,"log_reopen_not_released")
    raise trust.Blocked("log_reopen_acceptance_not_established")
