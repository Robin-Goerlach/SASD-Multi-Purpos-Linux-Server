"""Project a previously exported SASD integrity report; never run scanners."""
import argparse
from datetime import datetime, timedelta
import json
import os
import stat
import sys

LIMIT = 256 * 1024
BASE = {"aide", "debsums", "debsecan", "check-support-status", "needrestart"}
OPTIONAL = {"rkhunter", "chkrootkit", "lynis"}


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def need(condition):
    if not condition:
        raise ValueError("Unsupported report evidence")


def project(raw):
    need(isinstance(raw, bytes) and len(raw) <= LIMIT)
    doc = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    need(isinstance(doc, dict) and set(doc) == {
        "schema_version", "checked_at_utc", "baseline_updated", "checks", "status"})
    need(type(doc["schema_version"]) is int and doc["schema_version"] == 1
         and doc["baseline_updated"] is False)
    stamp = doc["checked_at_utc"]
    need(isinstance(stamp, str) and len(stamp) <= 64)
    checked = datetime.fromisoformat(stamp)
    need(checked.utcoffset() == timedelta(0))
    need(isinstance(doc["checks"], list) and 5 <= len(doc["checks"]) <= 9)
    seen = set()
    checks = []
    for item in doc["checks"]:
        need(isinstance(item, dict))
        name, status = item.get("name"), item.get("status")
        need(isinstance(name, str) and name in BASE | OPTIONAL | {"clamav"}
             and name not in seen and isinstance(status, str))
        seen.add(name)
        row = {"name": name, "status": status}
        if status in {"ok", "finding"}:
            need(set(item) == {"name", "status", "exit_code", "summary"})
            rc = item["exit_code"]
            need(type(rc) is int and -255 <= rc <= 255
                 and (status != "ok" or rc == 0)
                 and isinstance(item["summary"], str) and len(item["summary"]) <= 4000)
            row["exit_code"] = rc
        elif status == "error":
            need(set(item) == {"name", "status", "reason"} and item["reason"] == "timeout")
            row["reason"] = "timeout"
        else:
            need(status == "not-installed" and set(item) == {"name", "status"})
        checks.append(row)
    need(BASE <= seen and (not (seen - BASE) or OPTIONAL <= seen))
    expected = "finding" if any(row["status"] in {"finding", "error"} for row in checks) else "ok"
    need(doc["status"] == expected)
    return {"schema_version": 1, "checked_at_utc": checked.isoformat(),
            "reported_status": expected, "reported_baseline_updated": False,
            "checks": checks, "all_listed_checks_returned": all(
                row["status"] in {"ok", "finding"} for row in checks),
            "source_authenticity_verified": False, "integrity_verified": False}


def identity(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid,
            info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def read_private(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        need(stat.S_ISREG(before.st_mode) and before.st_uid == os.geteuid()
             and stat.S_IMODE(before.st_mode) in {0o400, 0o600}
             and before.st_nlink == 1 and before.st_size <= LIMIT)
        raw = stream.read(LIMIT + 1)
        after = os.fstat(stream.fileno())
        need(identity(before) == identity(after) and len(raw) == before.st_size)
    return project(raw)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", help="Explicit trusted private local copy")
    args = parser.parse_args(argv)
    try:
        result = read_private(args.report)
    except (OSError, ValueError, RecursionError, OverflowError):
        print("Integrity report unavailable or invalid; no assessment.", file=sys.stderr)
        return 3
    print(json.dumps(result, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
