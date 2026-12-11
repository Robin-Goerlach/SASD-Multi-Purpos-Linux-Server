"""Internal shared write-once attempt storage; no native operations.

Only fixed scenario wrappers may open ledgers. Reuse the established
H14 directory, flock and file-trust primitives. A partial record is
preserved; any reservation or completion name blocks another attempt.
"""
import json
import os
from . import apt_target as trust, service_target as shared

RESERVATION="reservation.json"
COMPLETION="completion.json"
require=trust.require


class OneShotLedger:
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

    def _read_reservation_data(self):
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
        return shared.parse_json(raw,"invalid_attempt_reservation")

