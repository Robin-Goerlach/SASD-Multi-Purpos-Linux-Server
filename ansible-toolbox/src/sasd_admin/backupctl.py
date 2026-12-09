"""Inspect published backup evidence without accessing backup repositories."""
from datetime import datetime, timezone
import sys

from . import backup_evidence as evidence
from .cli_common import run_cli
from .inventory import require
from .remote import RemoteError, ansible_probe

DESCRIPTIONS = {
    "status": "Summarize recorded backup, check and restore events",
    "age": "Age of latest recorded successful backup",
    "history": "Bounded recorded event history",
    "errors": "Recorded failed and partial events, without raw logs",
    "capacity": "Last reported repository capacity, if available",
    "repositories": "List opaque configured repository identifiers",
    "verify": "Inspect recorded integrity-check evidence (does not run a check)",
    "restore-status": "Inspect restore-test evidence and snapshot association",
    "verify-age": "Assert recorded successful backup and publication freshness",
}
NOTE = ("Published evidence only; not live repository access, complete history, "
        "authenticity or proof of current recoverability.")


def latest(events, kind, successful=False):
    return next((event for event in reversed(events) if event["kind"] == kind and
                 (not successful or event["outcome"] == "success")), None)


def elapsed(value, now):
    return int((now - evidence.timestamp(value)).total_seconds())


def view(command, document, job_id=None, max_hours=None, now=None):
    now = datetime.now(timezone.utc) if now is None else now
    publication = evidence.timestamp(document["published_at_utc"])
    if publication > now:
        raise RemoteError("Evidence publication is in the future; check clocks.")
    publication_age = int((now - publication).total_seconds())
    jobs = document["jobs"]
    if job_id is not None:
        jobs = [job for job in jobs if job["id"] == job_id]
        require(bool(jobs), "Unknown backup job in published evidence.")
    rows = []
    for job in jobs:
        events = job["events"]
        backup = latest(events, "backup")
        success = latest(events, "backup", True)
        check = latest(events, "check")
        restore = latest(events, "restore")
        age = elapsed(success["completed_at_utc"], now) if success else None
        row = {"job": job["id"], "provider": job["provider"],
               "repository_id": job["repository_id"]}
        if command in {"status", "age", "verify-age"}:
            row.update(last_backup=backup, last_successful_backup=success, age_seconds=age)
        if command == "history":
            row["events"] = events
        if command == "errors":
            row["events"] = [event for event in events if event["outcome"] != "success"]
        if command == "capacity":
            row["capacity"] = job["capacity"]
            row["observation_age_seconds"] = (elapsed(job["capacity"]["observed_at_utc"], now)
                                                if job["capacity"] else None)
        if command in {"verify", "status"}:
            row["last_check"] = check
            row["live_check_performed"] = False
        if command in {"restore-status", "status"}:
            row["last_restore_test"] = restore
            row["same_snapshot_reported"] = bool(
                success and restore and restore["outcome"] == "success" and
                restore["snapshot_id"] == success["snapshot_id"] and
                evidence.timestamp(restore["completed_at_utc"]) >=
                evidence.timestamp(success["completed_at_utc"])) if success and restore else None
            row["live_restore_performed"] = False
        if command == "verify-age":
            # Never report success with a failed/partial latest backup.
            threshold = max_hours * 3600
            row["verification_passed"] = bool(
                backup and backup["outcome"] == "success" and age is not None and
                0 <= age <= threshold and 0 <= publication_age <= threshold)
        rows.append(row)
    result = {"published_at_utc": document["published_at_utc"],
              "publication_age_seconds": publication_age, "jobs": rows,
              "history_complete": False, "authenticity_verified": False}
    if command == "verify-age":
        result["maximum_hours"] = max_hours
        result["verification_passed"] = all(row["verification_passed"] for row in rows)
    return result


def execute(target, command, timeout, job_id, max_hours):
    outcome = ansible_probe(target, "backup.evidence", timeout)
    native = outcome.get("data", {})
    # Do not expose native evidence bytes or backend messages. Only validated
    # schema fields may reach the caller, including on malformed input.
    rc = native.get("rc") if isinstance(native, dict) else None
    outcome["data"] = {"rc": rc}
    if outcome["exit_code"] != 0:
        if rc == 124:
            outcome.update(status="error", exit_code=6)
        outcome["error"] = "No complete backup evidence available; check publication and read permissions."
        return outcome
    try:
        document = evidence.load(native.get("stdout"))
    except (evidence.EvidenceError, AttributeError) as exc:
        raise RemoteError("Invalid or unsupported backup evidence; no report disclosed.") from exc
    outcome["data"].update(view(command, document, job_id, max_hours))
    outcome["note"] = NOTE
    if command == "verify-age" and not outcome["data"]["verification_passed"]:
        outcome.update(status="verification_failed", exit_code=7,
                       error="Recorded backup freshness or last-attempt requirement not met.")
    return outcome


def main(argv=None, *, describe=False):
    def configure(command, parser):
        parser.add_argument("--job", metavar="ID", help="Select one exact published job")
        if command == "verify-age":
            parser.add_argument("--max-hours", type=int, required=True)
    def probe(target, command, timeout, args):
        require(args.job is None or evidence.token(args.job), "Invalid backup job ID.")
        max_hours = getattr(args, "max_hours", None)
        require(max_hours is None or 1 <= max_hours <= 87600, "Maximum hours must be 1..87600.")
        return execute(target, command, timeout, args.job, max_hours)
    return run_cli("backupctl", "backup", DESCRIPTIONS, probe, argv, configure=configure, describe=describe)


if __name__ == "__main__":
    sys.exit(main())

