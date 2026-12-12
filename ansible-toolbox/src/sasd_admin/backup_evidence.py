"""Versioned, deliberately minimal backup evidence; no backup credentials."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

MAX_BYTES = 262144
MAX_JOBS = 32
MAX_EVENTS = 50
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
SNAPSHOT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")
PROVIDERS = {"restic", "borg", "rsnapshot", "tar", "rsync", "other"}
KINDS = {"backup", "check", "restore"}
OUTCOMES = {"success", "failed", "partial"}
COVERAGE = {"metadata", "subset", "full", "unknown"}
ERRORS = {"none", "io", "capacity", "access", "network", "integrity", "unknown"}


class EvidenceError(ValueError):
    """Invalid or unsupported evidence; messages never contain input data."""


def need(condition, message):
    if not condition:
        raise EvidenceError(message)


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        need(key not in result, "Duplicate JSON field.")
        result[key] = value
    return result


def decode(raw):
    need(isinstance(raw, (bytes, str)), "Evidence must be JSON text.")
    try:
        if isinstance(raw, str):
            raw = raw.encode("utf-8")
        need(0 < len(raw) <= MAX_BYTES, "Invalid evidence size.")
        return json.loads(raw, object_pairs_hook=unique_pairs,
                          parse_constant=lambda value: need(False, "Invalid JSON constant."))
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise EvidenceError("Invalid evidence JSON.") from exc


def timestamp(value):
    need(isinstance(value, str) and len(value) <= 35, "Invalid UTC timestamp.")
    try:
        # Python 3.9 accepts +00:00; normalize Z explicitly.
        dt = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
        need(dt.utcoffset() is not None and dt.utcoffset().total_seconds() == 0,
             "Timestamp must have an explicit UTC offset.")
        return dt
    except (ValueError, OverflowError) as exc:
        raise EvidenceError("Invalid UTC timestamp.") from exc


def token(value, pattern=ID):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def member(value, values):
    return isinstance(value, str) and value in values


def validate(document):
    need(isinstance(document, dict) and set(document) == {"schema_version", "published_at_utc", "jobs"}
         and type(document["schema_version"]) is int and document["schema_version"] == 1,
         "Unsupported evidence schema.")
    published = timestamp(document["published_at_utc"])
    jobs = document["jobs"]
    need(isinstance(jobs, list) and 1 <= len(jobs) <= MAX_JOBS, "Invalid job collection.")
    seen = set()
    for job in jobs:
        need(isinstance(job, dict) and set(job) == {"id", "provider", "repository_id", "events", "capacity"},
             "Invalid job fields.")
        need(token(job["id"]) and job["id"] not in seen and token(job["repository_id"])
             and member(job["provider"], PROVIDERS), "Invalid or duplicate job identity.")
        seen.add(job["id"])
        events = job["events"]
        need(isinstance(events, list) and len(events) <= MAX_EVENTS, "Invalid event collection.")
        previous = None
        for event in events:
            need(isinstance(event, dict) and set(event) == {
                "kind", "outcome", "completed_at_utc", "snapshot_id", "coverage", "error_code"},
                 "Invalid event fields.")
            need(member(event["kind"], KINDS) and member(event["outcome"], OUTCOMES)
                 and member(event["coverage"], COVERAGE) and member(event["error_code"], ERRORS),
                 "Invalid event category.")
            dt = timestamp(event["completed_at_utc"])
            need(dt <= published and (previous is None or dt >= previous),
                 "Events must be chronological and no later than publication.")
            previous = dt
            snapshot = event["snapshot_id"]
            need(snapshot is None or token(snapshot, SNAPSHOT), "Invalid snapshot identifier.")
            if event["outcome"] == "success":
                need(event["error_code"] == "none", "Successful event cannot report an error.")
                if event["kind"] in {"backup", "restore"}:
                    need(snapshot is not None, "Successful backup/restore requires a snapshot identifier.")
            else:
                need(event["error_code"] != "none", "Unsuccessful event requires an error category.")
            if event["kind"] == "backup":
                need(event["coverage"] == "unknown", "Backup coverage must not be inferred.")
        capacity = job["capacity"]
        if capacity is not None:
            need(isinstance(capacity, dict) and set(capacity) == {
                "observed_at_utc", "total_bytes", "available_bytes"}, "Invalid capacity fields.")
            need(timestamp(capacity["observed_at_utc"]) <= published, "Capacity observed after publication.")
            total, available = capacity["total_bytes"], capacity["available_bytes"]
            need(type(total) is int and type(available) is int and
                 0 <= available <= total <= (1 << 64)-1, "Invalid capacity values.")
    return document


def load(raw):
    return validate(decode(raw))


def restic_event(report):
    """Adapt only the legacy successful backup report, never expose raw output.

    The legacy writer truncates stdout. Require one intact summary containing
    a snapshot ID. A report without such a summary cannot establish success.
    """
    need(isinstance(report, dict) and set(report) == {"action", "completed_at_utc", "output"}
         and report["action"] == "backup" and isinstance(report["output"], str),
         "Expected a legacy successful backup report.")
    timestamp(report["completed_at_utc"])
    summaries = []
    for line in report["output"].splitlines():
        try:
            row = json.loads(line, object_pairs_hook=unique_pairs)
        except (ValueError, RecursionError):
            continue
        if isinstance(row, dict) and row.get("message_type") == "summary":
            summaries.append(row)
    need(len(summaries) == 1, "A unique complete Restic summary is required.")
    snapshot = summaries[0].get("snapshot_id")
    need(isinstance(snapshot, str) and re.fullmatch(r"[a-fA-F0-9]{8,64}", snapshot),
         "Restic snapshot ID missing or invalid.")
    return {"kind": "backup", "outcome": "success",
            "completed_at_utc": report["completed_at_utc"], "snapshot_id": snapshot.lower(),
            "coverage": "unknown", "error_code": "none"}


def read_input(path):
    # Local explicitly chosen input; no remote reads or raw output.
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    return decode(raw)


def main(argv=None, *, describe=False):
    parser = argparse.ArgumentParser(prog="sasd-backup-evidence", description="Validate or convert backup evidence locally.")
    commands = parser.add_subparsers(dest="command", required=True)
    validation = commands.add_parser("validate")
    validation.add_argument("--file", required=True)
    conversion = commands.add_parser("from-restic")
    conversion.add_argument("--file", required=True)
    conversion.add_argument("--job", required=True)
    conversion.add_argument("--repository-id", required=True)
    if describe:
        return "backup-evidence", parser
    args = parser.parse_args(argv)
    try:
        source = read_input(args.file)
        if args.command == "validate":
            document = validate(source)
        else:
            need(token(args.job) and token(args.repository_id), "Invalid local job/repository identifier.")
            event = restic_event(source)
            document = validate({"schema_version": 1,
                "published_at_utc": datetime.now(timezone.utc).isoformat(),
                "jobs": [{"id": args.job, "provider": "restic", "repository_id": args.repository_id,
                          "events": [event], "capacity": None}]})
        print(json.dumps(document, indent=2, sort_keys=True))
        return 0
    except (EvidenceError, OSError):
        print("Invalid or inaccessible backup evidence; no report produced.", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
