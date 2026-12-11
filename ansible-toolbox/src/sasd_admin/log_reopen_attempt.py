"""Internal H15 one-shot durable attempt boundary; not in any helper bundle.

Reuse H14's trusted directory, lock, bounded parser and clock primitives.
A reservation is never replaced, removed or reset by this module. Any
reservation name, including a partial record, consumes the lab budget.
No native dispatch, sudo rule, CLI or automatic provisioning.
"""
from contextlib import contextmanager
import os
import re
import uuid
from . import apt_target as trust, service_target as shared
from . import log_reopen_probe as probe
from .one_shot_ledger import OneShotLedger, RESERVATION, COMPLETION

STATE_DIRECTORY="/var/lib/sasd-maintenance/log-reopen"
SHA=re.compile(r"[0-9a-f]{64}\Z")
OUTCOMES={"selected_conditions_observed","unknown","not_dispatched"}
require=trust.require


def validate_reservation(row):
    require(isinstance(row,dict) and set(row)=={
        "schema_version","unit","id","policy_sha256","wall_ns","boot_id","boot_ns"}
        and type(row["schema_version"]) is int and row["schema_version"]==1
        and row["unit"]==probe.UNIT and isinstance(row["id"],str)
        and shared.TOKEN.fullmatch(row["id"]) and isinstance(row["policy_sha256"],str)
        and SHA.fullmatch(row["policy_sha256"]),"invalid_log_reservation")
    shared.validate_clock(shared.Clock(row["wall_ns"],row["boot_id"],row["boot_ns"]))
    return row


class Ledger(OneShotLedger):
    def _read_reservation(self):
        return validate_reservation(self._read_reservation_data())

    def reserve(self,digest,clock):
        require(self.inspect()["eligible"],"manual_review_required")
        shared.validate_clock(clock)
        row=validate_reservation({"schema_version":1,"unit":probe.UNIT,
              "id":uuid.uuid4().hex,"policy_sha256":digest,"wall_ns":clock.wall_ns,
              "boot_id":clock.boot_id,"boot_ns":clock.boot_ns})
        self._write_once(RESERVATION,row)
        return row["id"]

    def finish(self,identity,outcome,clock):
        shared.validate_clock(clock)
        require(isinstance(identity,str) and shared.TOKEN.fullmatch(identity)
                and isinstance(outcome,str) and outcome in OUTCOMES,
                "invalid_log_completion")
        row=self._read_reservation()
        require(row["id"]==identity and row["boot_id"]==clock.boot_id
                and not self.exists(COMPLETION),"attempt_reservation_mismatch")
        shared.elapsed_ns(row,clock)
        self._write_once(COMPLETION,{"schema_version":1,"unit":probe.UNIT,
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
