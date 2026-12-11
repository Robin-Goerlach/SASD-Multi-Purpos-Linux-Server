"""Reviewed command descriptions, not an executable provider adapter.

No argv builder, dispatcher, caller-selected flags, or release switch.
Actual version-specific command scope and lock lifetime need VM evidence.
"""
from . import apt_target as trust

PROFILES={
    "dnf":("dnf4-package-cache","dnf clean packages"),
    "zypper":("zypper-package-cache","zypper clean"),
}
REVIEW_FIELDS=("native_version_reviewed","effective_root_configuration_reviewed",
               "repository_and_retention_reviewed","package_only_scope_reviewed",
               "native_lock_lifetime_reviewed","offline_recovery_reviewed",
               "administrator_intent_confirmed","independent_baseline_available")
RELEASE_GATES=("actual_provider_vm_acceptance","native_lock_and_dispatch_boundary",
               "trusted_privileged_packaging","durable_attempt_accounting",
               "independent_protected_state_acceptance")


def describe(provider):
    trust.require(provider in PROFILES,"unsupported_rpm_provider")
    profile,reference=PROFILES[provider]
    return {"provider":provider,"profile":profile,"documented_command_reference":reference,
            "package_only_intent":True,"remove_installed_packages":False,
            "remove_repository_metadata":False,"remove_solver_cache":False,
            "remove_rpm_database":False,"native_dispatch_available":False,
            "approval_granted":False,"apply_enabled":False}


def assess(provider,review):
    result=describe(provider)
    trust.require(isinstance(review,dict) and set(review)==set(REVIEW_FIELDS)
                  and all(type(value) is bool for value in review.values()),"invalid_internal_review")
    blockers=[name for name in REVIEW_FIELDS if not review[name]]
    return {**result,"decision":"blocked" if blockers else "review_candidate_only",
            "blockers":blockers,"remaining_release_gates":list(RELEASE_GATES),
            "verification_passed":None}


def require_release():
    raise trust.Blocked("rpm_cache_cleanup_not_released")
