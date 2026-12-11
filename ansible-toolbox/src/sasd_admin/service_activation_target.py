"""Independent target intent and explicit administrative hold review.

No service operation or policy writer. Missing/expired evidence blocks.
An elapsed hold is never an implicit release. H14 is not yet a consumer
of this policy; no native apply is released for either scenario.
"""
from datetime import datetime,timedelta,timezone
import hashlib
import os
from . import apt_target as trust, service_target as shared

UNIT="sasd-recovery-lab.service"
POLICY="/etc/sasd-maintenance/service-activation.json"
HOLD="/etc/sasd-maintenance/service-activation-hold.json"
DESIRED={"running","stopped","on-demand"}
MODES={"clear","maintenance","intentional-stop","security-isolation","manual-recovery"}
DISPOSITIONS={"reviewed-restart-permitted","do-not-start","unknown"}
require=trust.require


def utc(now):
    require(isinstance(now,datetime) and now.tzinfo is not None
            and now.utcoffset()==timedelta(0),"invalid_clock")


def window(row,now):
    utc(now)
    start,end=trust.timestamp(row["not_before_utc"]),trust.timestamp(row["expires_at_utc"])
    require(timedelta(0)<end-start<=timedelta(days=30),"invalid_activation_window")
    return start<=now<end


def parse_policy(raw,now):
    document=shared.parse_json(raw,"invalid_activation_policy")
    require(isinstance(document,dict) and set(document)=={"schema_version","grant"}
            and type(document["schema_version"]) is int and document["schema_version"]==1,
            "invalid_activation_policy")
    grant=document["grant"]
    require(isinstance(grant,dict) and set(grant)=={
        "account","uid","unit","action","desired_state","approval_ref",
        "not_before_utc","expires_at_utc","stop_disposition"},"invalid_activation_grant")
    require(isinstance(grant["account"],str) and trust.NAME.fullmatch(grant["account"])
            and grant["account"] not in {"root","_apt"} and trust.integer(grant["uid"],1,2**32-2)
            and grant["unit"]==UNIT and grant["action"]=="review-activation"
            and isinstance(grant["desired_state"],str) and grant["desired_state"] in DESIRED
            and isinstance(grant["stop_disposition"],str) and grant["stop_disposition"] in DISPOSITIONS
            and isinstance(grant["approval_ref"],str) and shared.REFERENCE.fullmatch(grant["approval_ref"]),
            "invalid_activation_grant")
    require(window(grant,now),"target_grant_not_current")
    return grant


def parse_hold(raw,now):
    """Mandatory positive clear record, even when no hold was ever set.

    Future/expired holds remain blocked. An expired clear also blocks.
    References stay private; only mode and current-window bool exported.
    """
    row=shared.parse_json(raw,"invalid_activation_hold")
    require(isinstance(row,dict) and set(row)=={
        "schema_version","unit","mode","review_ref","not_before_utc","expires_at_utc"}
        and type(row["schema_version"]) is int and row["schema_version"]==1
        and row["unit"]==UNIT and isinstance(row["mode"],str) and row["mode"] in MODES
        and isinstance(row["review_ref"],str) and shared.REFERENCE.fullmatch(row["review_ref"]),
        "invalid_activation_hold")
    return row,window(row,now)


def snapshot(caller,now):
    policy=trust.read_trusted(POLICY,shared.MAX_BYTES,0o600)
    hold=trust.read_trusted(HOLD,shared.MAX_BYTES,0o600)
    grant=parse_policy(policy,now)
    record,current=parse_hold(hold,now)
    accounts=trust.local_accounts(trust.read_trusted("/etc/passwd",256*1024))
    require(isinstance(caller,tuple) and len(caller)==2 and type(caller[1]) is int
            and caller==(grant["account"],grant["uid"])
            and accounts.get(caller[0])==caller[1],"activation_account_mismatch")
    # Positive clear must belong to this exact intent review.
    matched=record["review_ref"]==grant["approval_ref"]
    return (grant,record,current,matched,hashlib.sha256(policy).hexdigest(),
            hashlib.sha256(hold).hexdigest())


def check(caller,*,now=lambda:datetime.now(timezone.utc)):
    first=snapshot(caller,now())
    require(snapshot(caller,now())==first,"activation_policy_or_hold_changed")
    grant,record,current,matched,policy_digest,hold_digest=first
    eligible=(grant["desired_state"]=="running"
              and grant["stop_disposition"]=="reviewed-restart-permitted"
              and record["mode"]=="clear" and current and matched)
    return {"unit":UNIT,"action":grant["action"],"desired_state":grant["desired_state"],
            "stop_disposition":grant["stop_disposition"],"hold_mode":record["mode"],
            "hold_window_current":current,"hold_review_matches":matched,
            "target_policy_sha256":policy_digest,"hold_sha256":hold_digest,
            "target_policy_current":True,"intent_review_eligible":eligible,
            "decision":"intent_review_candidate_only" if eligible else "administrative_block",
            "manager_state_verified":False,"dependencies_verified":False,
            "shared_service_lock_verified":False,"administrator_intent_verified":False}
