"""Common internal service-operation boundary for the exact shared lab unit.

Use the existing H14 directory and flock inode, plus write-once records.
Never migrate or reset legacy H14 history. No native action, public
entry, administrator policy writer or change to frozen helper modules.
"""
from contextlib import contextmanager
import os
import re
import uuid
from . import apt_target as trust, service_target as shared
from . import service_activation_target as activation
from .one_shot_ledger import OneShotLedger, RESERVATION, COMPLETION

UNIT=activation.UNIT
SCENARIOS={"failed-recovery","inactive-activation"}
OUTCOMES={"selected_conditions_observed","unknown","not_dispatched"}
SHA=re.compile(r"[0-9a-f]{64}\Z")
require=trust.require


def exact(scenario):
    require(isinstance(scenario,str) and scenario in SCENARIOS,"unsupported_service_scenario")
    return scenario


def policy_snapshot(scenario,caller,stamp):
    """Both scenarios require current positive administrative intent.

    For H14 also require its own grant and the same administrative
    reference. The activation grant never substitutes for the H14 grant.
    No public interface accepts a caller identity or a policy digest.
    """
    exact(scenario)
    now=shared.wall_datetime(stamp)
    grant,hold,current,matched,digest,hold_digest=activation.snapshot(caller,now)
    require(grant["unit"]==UNIT and grant["desired_state"]=="running"
            and grant["stop_disposition"]=="reviewed-restart-permitted"
            and hold["mode"]=="clear" and current is True and matched is True,
            "administrative_service_block")
    recovery=None
    if scenario=="failed-recovery":
        recovery=shared.load_grant(caller,{"unit":UNIT,"action":"start-failed"},now)
        require(recovery[0]["approval_ref"]==grant["approval_ref"],
                "service_review_reference_mismatch")
    return ((grant,hold,digest,hold_digest),recovery)


def digests(snapshot):
    activation_policy,recovery=snapshot
    return {"activation_policy_sha256":activation_policy[2],"hold_sha256":activation_policy[3],
            "recovery_policy_sha256":None if recovery is None else recovery[1]}


def validate_reservation(row):
    require(isinstance(row,dict) and set(row)=={
        "schema_version","unit","scenario","id","activation_policy_sha256","hold_sha256",
        "recovery_policy_sha256","wall_ns","boot_id","boot_ns"}
        and type(row["schema_version"]) is int and row["schema_version"]==1
        and row["unit"]==UNIT and isinstance(row["id"],str) and shared.TOKEN.fullmatch(row["id"]),
        "invalid_service_operation_reservation")
    exact(row["scenario"])
    for key in ("activation_policy_sha256","hold_sha256"):
        require(isinstance(row[key],str) and SHA.fullmatch(row[key]),"invalid_service_policy_digest")
    value=row["recovery_policy_sha256"]
    require((row["scenario"]=="inactive-activation" and value is None)
            or (row["scenario"]=="failed-recovery" and isinstance(value,str) and SHA.fullmatch(value)),
            "invalid_service_policy_digest")
    shared.validate_clock(shared.Clock(row["wall_ns"],row["boot_id"],row["boot_ns"]))
    return row


class Ledger(OneShotLedger):
    """Lock-bound accounting, not an action authorization."""

    def __init__(self,directory,guard):
        super().__init__(directory,guard)
        self._legacy=shared.AttemptLedger(directory,UNIT,guard)

    def _legacy_snapshot(self):
        self._check()
        state,identity=self._legacy._read()
        info=os.stat(UNIT+".json",dir_fd=self._directory,follow_symlinks=False)
        require(shared.safe_file(info,self._dev) and trust.fingerprint(info)==identity,
                "legacy_service_state_changed")
        require(state["count"]==0 and state["last"] is None,"legacy_service_attempt_requires_review")
        self._check()
        return identity

    def _fresh(self,scenario,caller,clock):
        self._check()
        first=clock()
        policy=policy_snapshot(scenario,caller,first)
        legacy=self._legacy_snapshot()
        second=clock()
        shared.validate_clock(second)
        require(first.boot_id==second.boot_id,"service_operation_boot_changed")
        shared.elapsed_ns({"wall_ns":first.wall_ns,"boot_ns":first.boot_ns,
                           "boot_id":first.boot_id},second)
        require(policy_snapshot(scenario,caller,second)==policy
                and self._legacy_snapshot()==legacy,"service_operation_evidence_changed")
        self._check()
        return policy,legacy,second

    def review(self,scenario,caller,*,clock=shared.read_clock):
        exact(scenario)
        self._fresh(scenario,caller,clock)
        budget=super().inspect()
        return {**budget,"unit":UNIT,"scenario":scenario,"legacy_empty_observed":True,
                "administrative_clear_observed":True,"common_lock_held":True,
                "approval_granted":False,"apply_enabled":False,"verification_passed":None}

    def reserve(self,scenario,caller,*,clock=shared.read_clock):
        exact(scenario)
        require(super().inspect()["eligible"],"manual_review_required")
        policy,legacy,stamp=self._fresh(scenario,caller,clock)
        require(super().inspect()["eligible"],"manual_review_required")
        row=validate_reservation({"schema_version":1,"unit":UNIT,"scenario":scenario,
              "id":uuid.uuid4().hex,**digests(policy),"wall_ns":stamp.wall_ns,
              "boot_id":stamp.boot_id,"boot_ns":stamp.boot_ns})
        self._write_once(RESERVATION,row)
        # A failed post-write check leaves a spent or uncertain record.
        # It never returns a token for dispatch.
        self.revalidate(scenario,caller,row["id"],clock=clock)
        require(self._legacy_snapshot()==legacy,"legacy_service_state_changed")
        return row["id"]

    def _reservation(self):
        self._check()
        first=os.stat(RESERVATION,dir_fd=self._directory,follow_symlinks=False)
        require(shared.safe_file(first,self._dev),"unsafe_attempt_record")
        row=validate_reservation(self._read_reservation_data())
        last=os.stat(RESERVATION,dir_fd=self._directory,follow_symlinks=False)
        require(shared.safe_file(last,self._dev) and trust.fingerprint(first)==trust.fingerprint(last),
                "attempt_record_changed")
        self._check()
        return row

    def _match(self,scenario,identity,row,stamp):
        exact(scenario)
        shared.validate_clock(stamp)
        require(isinstance(identity,str) and shared.TOKEN.fullmatch(identity)
                and row["scenario"]==scenario and row["id"]==identity
                and row["boot_id"]==stamp.boot_id and not self.exists(COMPLETION),
                "service_operation_reservation_mismatch")
        shared.elapsed_ns(row,stamp)

    def revalidate(self,scenario,caller,identity,*,clock=shared.read_clock):
        """Check current policy/hold and spent reservation; not dispatch authority."""
        row=self._reservation()
        policy,_,stamp=self._fresh(scenario,caller,clock)
        self._match(scenario,identity,row,stamp)
        require(all(row[key]==value for key,value in digests(policy).items())
                and self._reservation()==row,"service_operation_policy_or_reservation_changed")
        return {"reservation_current":True,"common_lock_held":True,
                "approval_granted":False,"apply_enabled":False}

    def finish(self,scenario,identity,outcome,stamp):
        """Record a terminal observation even if hold or grant was revoked.

        No refund or retry. Completion is not permission or verification.
        """
        require(isinstance(outcome,str) and outcome in OUTCOMES,"invalid_service_operation_outcome")
        row=self._reservation()
        self._match(scenario,identity,row,stamp)
        self._write_once(COMPLETION,{"schema_version":1,"unit":UNIT,"scenario":scenario,
            "id":identity,"outcome":outcome,"wall_ns":stamp.wall_ns,
            "boot_id":stamp.boot_id,"boot_ns":stamp.boot_ns})


@contextmanager
def _locked(directory):
    with shared.host_lock(directory) as guard:
        ledger=Ledger(directory,guard)
        try:
            yield ledger
        finally:
            ledger._active=False
            ledger._legacy._active=False


@contextmanager
def locked():
    """Same fixed directory and inode as H14; never provision them."""
    require(os.getuid()==0 and os.geteuid()==0,"root_required")
    with trust.directory_fd(shared.STATE_DIRECTORY) as directory:
        with _locked(directory) as ledger:
            yield ledger


def native_apply():
    raise trust.Blocked("shared_service_operation_not_released")
