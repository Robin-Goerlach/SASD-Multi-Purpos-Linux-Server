"""Explicit unreleased H14 lab boundary.

The gate is fail-closed by construction. Review evidence is not an
authorization to run start. No config, environment or CLI override.
"""
from . import apt_target as trust

APPLY_RELEASED=False
REMAINING=(
    "native_bookworm_acceptance",
    "effective_manager_profile_acceptance",
    "transitive_transaction_review",
    "incident_and_intent_review",
    "trusted_privileged_packaging",
    "outer_execution_deadline",
    "endpoint_observation_acceptance",
    "concurrent_actor_and_crash_acceptance",
)


def status():
    return {"apply_enabled":False,"approval_granted":False,
            "lab_accepted":False,"remaining_gates":list(REMAINING),
            "native_start_available":False}


def require_release():
    trust.require(APPLY_RELEASED,"apply_not_released")
    # Future release requires a reviewed replacement of this gate.
    # Editing one boolean is intentionally insufficient.
    raise trust.Blocked("lab_acceptance_not_established")
