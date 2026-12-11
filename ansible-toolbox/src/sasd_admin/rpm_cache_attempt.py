"""Internal RPM one-shot accounting shared across DNF and Zypper.

A single host-local budget for this RPM scenario, not a global native
package-manager lock. No public reset, provisioning or execution path.
"""
from contextlib import contextmanager
import os
import re
import uuid
from . import apt_target as trust, service_target as shared
from .one_shot_ledger import OneShotLedger, RESERVATION, COMPLETION

STATE_DIRECTORY="/var/lib/sasd-maintenance/rpm-cache"
PROVIDERS={"dnf","zypper"}
SHA=re.compile(r"[0-9a-f]{64}\Z")
OUTCOMES={"selected_conditions_observed","unknown","not_dispatched"}
require=trust.require


def validate_reservation(row):
    require(isinstance(row,dict) and set(row)=={
        "schema_version","provider","id","policy_sha256","wall_ns","boot_id","boot_ns"}
        and type(row["schema_version"]) is int and row["schema_version"]==1
        and isinstance(row["provider"],str) and row["provider"] in PROVIDERS
        and isinstance(row["id"],str) and shared.TOKEN.fullmatch(row["id"])
        and isinstance(row["policy_sha256"],str) and SHA.fullmatch(row["policy_sha256"]),
        "invalid_rpm_reservation")
    shared.validate_clock(shared.Clock(row["wall_ns"],row["boot_id"],row["boot_ns"]))
    return row


class Ledger(OneShotLedger):
    def reserve(self,provider,digest,clock):
        require(self.inspect()["eligible"],"manual_review_required")
        shared.validate_clock(clock)
        row=validate_reservation({"schema_version":1,"provider":provider,
              "id":uuid.uuid4().hex,"policy_sha256":digest,"wall_ns":clock.wall_ns,
              "boot_id":clock.boot_id,"boot_ns":clock.boot_ns})
        self._write_once(RESERVATION,row)
        return row["id"]

    def finish(self,provider,identity,outcome,clock):
        shared.validate_clock(clock)
        require(isinstance(identity,str) and shared.TOKEN.fullmatch(identity)
                and isinstance(outcome,str) and outcome in OUTCOMES,
                "invalid_rpm_completion")
        row=validate_reservation(self._read_reservation_data())
        require(row["provider"]==provider and row["id"]==identity
                and row["boot_id"]==clock.boot_id and not self.exists(COMPLETION),
                "attempt_reservation_mismatch")
        shared.elapsed_ns(row,clock)
        self._write_once(COMPLETION,{"schema_version":1,"provider":provider,
            "id":identity,"outcome":outcome,"wall_ns":clock.wall_ns,
            "boot_id":clock.boot_id,"boot_ns":clock.boot_ns})


@contextmanager
def _locked(directory):
    with shared.host_lock(directory) as guard:
        ledger=Ledger(directory,guard)
        try:
            yield ledger
        finally:
            ledger._active=False


@contextmanager
def locked():
    require(os.getuid()==0 and os.geteuid()==0,"root_required")
    with trust.directory_fd(STATE_DIRECTORY) as directory:
        with _locked(directory) as ledger:
            yield ledger
