"""Internal H15 one-shot durable attempt boundary; not in any helper bundle.

Reuse H14's trusted directory, lock, bounded parser and clock primitives.
A reservation is never replaced, removed or reset by this module. Any
reservation name, including a partial record, consumes the lab budget.
No native dispatch, sudo rule, CLI or automatic provisioning.
"""
from contextlib import contextmanager
import json
import os
import re
import uuid
from . import apt_target as trust, service_target as shared
from . import log_reopen_probe as probe

STATE_DIRECTORY="/var/lib/sasd-maintenance/log-reopen"
RESERVATION="reservation.json"
COMPLETION="completion.json"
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


class Ledger:
    def __init__(self,directory,guard):
        self._directory=directory
        self._guard=guard
        self._active=True
        self._dev=os.fstat(directory).st_dev

    def _check(self):
        require(self._active,"attempt_lock_not_held")
        self._guard()

    def exists(self,name):
        self._check()
        try:
            os.stat(name,dir_fd=self._directory,follow_symlinks=False)
        except FileNotFoundError:
            return False
        return True

    def inspect(self):
        # Even unreadable, malformed or symlinked state blocks a new attempt.
        reserved=self.exists(RESERVATION)
        completed=self.exists(COMPLETION)
        return {"eligible":not reserved and not completed,
                "reservation_present":reserved,"completion_present":completed,
                "reason":"budget_available" if not reserved and not completed
                         else "manual_review_required"}

    def _write_once(self,name,row):
        self._check()
        raw=(json.dumps(row,sort_keys=True,ensure_ascii=True,allow_nan=False,
                        separators=(",",":"))+"\n").encode("ascii")
        require(len(raw)<=shared.MAX_BYTES,"attempt_record_oversized")
        fd=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,
                   0o600,dir_fd=self._directory)
        # A partial record is intentionally retained even on write/fsync error.
        with os.fdopen(fd,"wb") as stream:
            os.fchmod(stream.fileno(),0o600)
            require(shared.safe_file(os.fstat(stream.fileno()),self._dev),
                    "unsafe_attempt_record")
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
            before=os.fstat(stream.fileno())
            current=os.stat(name,dir_fd=self._directory,follow_symlinks=False)
            require(shared.safe_file(current,self._dev)
                    and trust.fingerprint(current)==trust.fingerprint(before),
                    "attempt_record_changed")
        os.fsync(self._directory)
        self._check()

    def _read_reservation(self):
        self._check()
        fd=os.open(RESERVATION,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,
                   dir_fd=self._directory)
        with os.fdopen(fd,"rb") as stream:
            before=os.fstat(stream.fileno())
            require(shared.safe_file(before,self._dev),"unsafe_attempt_record")
            raw=stream.read(shared.MAX_BYTES+1)
            require(len(raw)==before.st_size and len(raw)<=shared.MAX_BYTES
                    and trust.fingerprint(before)==trust.fingerprint(os.fstat(stream.fileno())),
                    "attempt_record_changed")
        return validate_reservation(shared.parse_json(raw,"invalid_log_reservation"))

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
