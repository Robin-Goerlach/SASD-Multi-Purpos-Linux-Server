"""H14 target-side allowlist, exclusive lock and durable attempt accounting.

Internal development core only. No CLI, installation, sudo rule, service
command or automatic retry. A future reviewed helper must hold the lock
from fresh policy/state checks through reservation and native dispatch.
Never run a user-writable checkout as root.
"""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import errno
import fcntl
import hashlib
import json
import os
import re
import stat
import time
import uuid
from typing import NamedTuple

from . import apt_target as trust
from .service_model import SUPPORTED_UNITS

POLICY = "/etc/sasd-maintenance/service-recovery.json"
STATE_DIRECTORY = "/var/lib/sasd-maintenance/service-recovery"
LOCK = ".recovery.lock"
MAX_BYTES = 16384
MAX_ATTEMPTS = 3
MIN_COOLDOWN = 300
MAX_COOLDOWN = 86400
NS = 10**9
MAX_NS = 2**63 - 1
APPLY_ENABLED = False
TOKEN = re.compile(r"[a-f0-9]{32}\Z")
BOOT_ID = re.compile(r"[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}\Z")
REFERENCE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}\Z")
OUTCOMES = {"reserved", "verified", "failed", "unknown"}
require = trust.require


def exact_unit(unit):
    require(isinstance(unit, str) and unit in SUPPORTED_UNITS, "unsupported_service_unit")
    return unit


def parse_json(raw, reason):
    require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_BYTES, reason)
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=trust.unique)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise trust.Blocked(reason) from exc


def validate_grant(grant, now):
    require(isinstance(grant, dict) and set(grant) == {
        "account", "uid", "unit", "action", "approval_ref", "not_before_utc",
        "expires_at_utc", "max_attempts", "cooldown_seconds"}, "invalid_service_grant")
    require(isinstance(now, datetime) and now.tzinfo is not None
            and now.utcoffset() == timedelta(0), "invalid_clock")
    require(isinstance(grant["account"], str) and trust.NAME.fullmatch(grant["account"])
            and grant["account"] not in {"root", "_apt"}
            and trust.integer(grant["uid"], 1, 2**32-2), "invalid_target_account")
    exact_unit(grant["unit"])
    require(grant["action"] == "start-failed", "unsupported_service_action")
    require(isinstance(grant["approval_ref"], str) and REFERENCE.fullmatch(grant["approval_ref"]),
            "invalid_approval_reference")
    start = trust.timestamp(grant["not_before_utc"])
    end = trust.timestamp(grant["expires_at_utc"])
    require(timedelta(0) < end-start <= timedelta(days=30) and start <= now < end,
            "target_grant_not_current")
    require(trust.integer(grant["max_attempts"], 1, MAX_ATTEMPTS)
            and trust.integer(grant["cooldown_seconds"], MIN_COOLDOWN, MAX_COOLDOWN),
            "invalid_attempt_limits")
    return grant


def parse_policy(raw, now):
    document = parse_json(raw, "invalid_service_policy")
    require(isinstance(document, dict) and set(document) == {"schema_version", "grant"}
            and type(document["schema_version"]) is int and document["schema_version"] == 1,
            "invalid_service_policy_schema")
    require(document["grant"] is not None, "no_target_grant")
    return validate_grant(document["grant"], now)


def load_local_grant(caller, now):
    """Match root-owned local policy, actual local account and controller intent.

    Caller is the identity established by the future exact delegated helper,
    never a caller-controlled CLI argument. No environment override or policy
    writer. Returned digest is evidence for revalidation, not authorization.
    """
    raw = trust.read_trusted(POLICY, MAX_BYTES, 0o600)
    grant = parse_policy(raw, now)
    require(isinstance(caller, tuple) and len(caller) == 2 and type(caller[1]) is int
            and caller == (grant["account"], grant["uid"]), "delegated_account_mismatch")
    accounts = trust.local_accounts(trust.read_trusted("/etc/passwd", 256*1024))
    require(accounts.get(grant["account"]) == grant["uid"], "target_account_mismatch")
    return grant, hashlib.sha256(raw).hexdigest()


def load_grant(caller, constraints, now):
    grant, digest = load_local_grant(caller, now)
    require(isinstance(constraints, dict)
            and constraints == {"unit": grant["unit"], "action": grant["action"]},
            "controller_target_policy_mismatch")
    return grant, digest


def revalidate_grant(snapshot, caller, constraints, now):
    fresh = load_grant(caller, constraints, now)
    require(fresh == snapshot, "target_policy_changed")
    return fresh[0]


class Clock(NamedTuple):
    wall_ns: int
    boot_id: str
    boot_ns: int


def validate_clock(clock):
    require(isinstance(clock, Clock) and trust.integer(clock.wall_ns, 1, MAX_NS)
            and isinstance(clock.boot_id, str) and BOOT_ID.fullmatch(clock.boot_id)
            and clock.boot_id != "00000000-0000-0000-0000-000000000000"
            and trust.integer(clock.boot_ns, 0, MAX_NS), "invalid_clock")
    return clock


def read_clock():
    """Linux boot identity plus wall and boot-time clocks (including suspend)."""
    with open("/proc/sys/kernel/random/boot_id", "rb") as stream:
        raw = stream.read(38)
    require(len(raw) == 37 and raw.endswith(b"\n"), "invalid_boot_identity")
    return validate_clock(Clock(time.time_ns(), raw[:-1].decode("ascii"),
                                time.clock_gettime_ns(time.CLOCK_BOOTTIME)))


def wall_datetime(clock):
    validate_clock(clock)
    seconds, nanos = divmod(clock.wall_ns, NS)
    return datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(
        seconds=seconds, microseconds=nanos//1000)


def initial_state(unit):
    """Template for explicit console provisioning only; never auto-created."""
    return {"schema_version": 1, "unit": exact_unit(unit), "count": 0, "last": None}


def validate_state(state, unit):
    exact_unit(unit)
    require(isinstance(state, dict) and set(state) == {"schema_version", "unit", "count", "last"}
            and type(state["schema_version"]) is int and state["schema_version"] == 1
            and state["unit"] == unit and trust.integer(state["count"], 0, MAX_ATTEMPTS),
            "invalid_attempt_state")
    last = state["last"]
    if state["count"] == 0:
        require(last is None, "invalid_empty_attempt_state")
    else:
        require(isinstance(last, dict) and set(last) == {
            "id", "wall_ns", "boot_id", "boot_ns", "outcome"}
            and isinstance(last["id"], str) and TOKEN.fullmatch(last["id"])
            and isinstance(last["outcome"], str) and last["outcome"] in OUTCOMES,
            "invalid_last_attempt")
        validate_clock(Clock(last["wall_ns"], last["boot_id"], last["boot_ns"]))
    return state


def elapsed_ns(last, clock):
    """Require both wall and elapsed evidence, including after a reboot.

    Across boots require at least a full cooldown of current boot uptime.
    A wall clock jump forward cannot by itself open the retry window.
    """
    require(clock.wall_ns >= last["wall_ns"], "wall_clock_moved_backwards")
    wall = clock.wall_ns - last["wall_ns"]
    if clock.boot_id == last["boot_id"]:
        require(clock.boot_ns >= last["boot_ns"], "boot_clock_moved_backwards")
        return min(wall, clock.boot_ns - last["boot_ns"])
    return min(wall, clock.boot_ns)


def eligibility(state, grant, clock):
    """A read-only budget decision, not a service health or permission verdict."""
    validate_grant(grant, wall_datetime(clock))
    validate_state(state, grant["unit"])
    remaining = max(0, grant["max_attempts"] - state["count"])
    result = {"attempts_used": state["count"], "attempts_remaining": remaining,
              "cooldown_seconds": grant["cooldown_seconds"], "wait_seconds": None,
              "eligible": False, "reason": "attempt_budget_exhausted"}
    last = state["last"]
    if last is not None and last["outcome"] != "verified":
        result["reason"] = "previous_attempt_requires_manual_review"
        return result
    if not remaining:
        return result
    if last is not None:
        elapsed = elapsed_ns(last, clock)
        wait = max(0, grant["cooldown_seconds"]*NS - elapsed)
        result["wait_seconds"] = (wait + NS - 1)//NS
        if wait:
            result["reason"] = "cooldown_active"
            return result
    result.update(eligible=True, reason="budget_available", wait_seconds=0)
    return result


def safe_file(info, dev):
    return (stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and info.st_dev == dev and trust.trusted(info, 0o600))


@contextmanager
def host_lock(directory):
    """One stable nonblocking flock inode shared across every service unit."""
    info = os.fstat(directory)
    require(stat.S_ISDIR(info.st_mode) and trust.trusted(info, 0o700),
            "unsafe_attempt_directory")
    dev = info.st_dev
    fd = os.open(LOCK, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    try:
        locked = os.fstat(fd)
        require(safe_file(locked, dev) and locked.st_size == 0, "unsafe_attempt_lock")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno in {errno.EACCES, errno.EAGAIN}:
                raise trust.Blocked("service_recovery_busy") from exc
            raise

        def guard():
            current = os.stat(LOCK, dir_fd=directory, follow_symlinks=False)
            require(safe_file(current, dev)
                    and trust.fingerprint(current) == trust.fingerprint(locked),
                    "attempt_lock_changed")
        guard()
        yield guard
    finally:
        os.close(fd)


class AttemptLedger:
    """Internal lock-bound ledger; no caller-facing mutation interface."""

    def __init__(self, directory, unit, guard):
        self._directory = directory
        self._unit = exact_unit(unit)
        self._name = unit + ".json"
        self._guard = guard
        self._active = True
        self._dev = os.fstat(directory).st_dev

    def _check(self):
        require(self._active, "attempt_lock_not_held")
        self._guard()

    def _read(self):
        self._check()
        fd = os.open(self._name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                     dir_fd=self._directory)
        with os.fdopen(fd, "rb") as stream:
            before = os.fstat(stream.fileno())
            require(safe_file(before, self._dev), "unsafe_attempt_state_file")
            raw = stream.read(MAX_BYTES+1)
            require(len(raw) <= MAX_BYTES and len(raw) == before.st_size
                    and trust.fingerprint(before) == trust.fingerprint(os.fstat(stream.fileno())),
                    "attempt_state_changed_or_oversized")
        return validate_state(parse_json(raw, "invalid_attempt_state_json"), self._unit), trust.fingerprint(before)

    def inspect(self, grant, clock):
        state, _ = self._read()
        return eligibility(state, grant, clock)

    def _store(self, state, previous):
        """Write/fsync/rename/fsync under lock. Never create a missing ledger.

        Any error, including uncertain directory fsync, prevents the caller
        from dispatching. A committed reserved state remains a spent attempt.
        """
        self._check()
        validate_state(state, self._unit)
        raw = (json.dumps(state, sort_keys=True, ensure_ascii=True,
                          allow_nan=False, separators=(",", ":")) + "\n").encode("ascii")
        tmp = ".pending-" + uuid.uuid4().hex
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=self._directory)
        try:
            with os.fdopen(fd, "wb") as stream:
                os.fchmod(stream.fileno(), 0o600)
                require(safe_file(os.fstat(stream.fileno()), self._dev), "unsafe_attempt_temporary")
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            self._check()
            current = os.stat(self._name, dir_fd=self._directory, follow_symlinks=False)
            require(safe_file(current, self._dev) and trust.fingerprint(current) == previous,
                    "attempt_state_changed")
            os.replace(tmp, self._name, src_dir_fd=self._directory, dst_dir_fd=self._directory)
            os.fsync(self._directory)
            self._check()
        finally:
            # Remove only our unpublished temporary file, never the ledger.
            try:
                os.unlink(tmp, dir_fd=self._directory)
            except FileNotFoundError:
                pass

    def reserve(self, grant, clock):
        """Spend one attempt durably BEFORE any future native dispatch."""
        state, previous = self._read()
        decision = eligibility(state, grant, clock)
        require(decision["eligible"], decision["reason"])
        identity = uuid.uuid4().hex
        state["count"] += 1
        state["last"] = {"id": identity, "wall_ns": clock.wall_ns,
                         "boot_id": clock.boot_id, "boot_ns": clock.boot_ns,
                         "outcome": "reserved"}
        self._store(state, previous)
        return identity

    def finish(self, identity, outcome, clock):
        """Internal completion recording; only the future verified workflow calls it.

        No refund, reset or caller-facing command. Only the exact outstanding
        reservation can be finalized. Failed/unknown remain blocked even if
        their cooldown expires. An interrupted reservation remains reserved.
        """
        validate_clock(clock)
        require(isinstance(identity, str) and TOKEN.fullmatch(identity)
                and isinstance(outcome, str) and outcome in {"verified", "failed", "unknown"},
                "invalid_attempt_completion")
        state, previous = self._read()
        last = state["last"]
        require(last is not None and last["id"] == identity and last["outcome"] == "reserved",
                "attempt_reservation_mismatch")
        require(last["boot_id"] == clock.boot_id, "attempt_boot_changed")
        elapsed_ns(last, clock)
        last.update(wall_ns=clock.wall_ns, boot_ns=clock.boot_ns, outcome=outcome)
        self._store(state, previous)


@contextmanager
def _locked(directory, unit):
    exact_unit(unit)
    with host_lock(directory) as guard:
        ledger = AttemptLedger(directory, unit, guard)
        try:
            yield ledger
        finally:
            ledger._active = False


@contextmanager
def locked_ledger(unit):
    """Fixed root-owned directory only, no automatic provisioning."""
    require(os.getuid() == 0 and os.geteuid() == 0, "root_required")
    with trust.directory_fd(STATE_DIRECTORY) as directory:
        with _locked(directory, unit) as ledger:
            yield ledger
