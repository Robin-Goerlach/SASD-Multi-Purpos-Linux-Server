"""Read-only Linux MD RAID diagnostics via a single fixed Ansible probe."""
import json
import re
import sys
from .cli_common import run_cli
from .inventory import require
from .remote import RemoteError, ansible_probe

DESCRIPTIONS = {
    "list": "List visible Linux MD arrays and levels",
    "status": "Observe array state and member metadata",
    "members": "Read visible member states and slots",
    "degraded": "Report missing member counts, including unknown",
    "rebuild": "Observe current MD synchronization/recovery progress",
    "sync": "Observe synchronization action and mismatch counter",
    "errors": "Observe reported member read errors and mismatch sectors",
    "capacity": "Read exported block device capacity",
}
ARRAY_NAME = re.compile(r"md[A-Za-z0-9_.-]{0,63}\Z")
MEMBER_NAME = re.compile(r"[A-Za-z0-9_.!:-]{1,127}\Z")
COUNTERS = {"raid_disks", "degraded", "size_sectors_512",
            "sync_speed_kib_s", "mismatch_sectors"}
TEXT = {"level", "array_state", "sync_action", "sync_completed_raw"}

def need(condition):
    if not condition:
        raise RemoteError("Malformed MD RAID evidence; raw output withheld.")

def unsigned(value):
    return type(value) is int and 0 <= value < 1<<64

def optional_text(value):
    return value is None or (isinstance(value, str) and 0 < len(value) <= 256
                             and all(c.isprintable() for c in value))

def parse(raw):
    need(isinstance(raw, str) and len(raw) <= 524288)
    try:
        report = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise RemoteError("Invalid MD RAID report.") from exc
    need(isinstance(report, dict) and set(report) == {
        "arrays", "read_errors", "mdstat_visible", "array_names_consistent", "observed_epoch"})
    need(unsigned(report["read_errors"]) and unsigned(report["observed_epoch"])
         and report["observed_epoch"] > 0 and type(report["mdstat_visible"]) is bool
         and (report["array_names_consistent"] is None or type(report["array_names_consistent"]) is bool))
    need(report["mdstat_visible"] == (report["array_names_consistent"] is not None))
    rows = report["arrays"]
    need(isinstance(rows, list) and len(rows) <= 64)
    seen = set()
    members = 0
    for row in rows:
        need(isinstance(row, dict) and set(row) == COUNTERS | TEXT | {"array", "members"})
        name = row["array"]
        need(isinstance(name, str) and ARRAY_NAME.fullmatch(name) and name not in seen)
        seen.add(name)
        need(all(row[key] is None or unsigned(row[key]) for key in COUNTERS))
        need(all(optional_text(row[key]) for key in TEXT))
        need(isinstance(row["members"], list))
        members += len(row["members"])
        need(members <= 256)
        devices = set()
        for member in row["members"]:
            need(isinstance(member, dict) and set(member) == {"device", "state", "slot", "read_errors"})
            device = member["device"]
            need(isinstance(device, str) and MEMBER_NAME.fullmatch(device) and device not in devices)
            devices.add(device)
            need(optional_text(member["state"]) and optional_text(member["slot"])
                 and (member["read_errors"] is None or unsigned(member["read_errors"])))
    return report

def progress(raw):
    if raw is None or raw in {"none", "delayed"}:
        return None
    match = re.fullmatch(r"([0-9]{1,20})\s*/\s*([0-9]{1,20})", raw)
    if not match:
        raise RemoteError("Unrecognized MD synchronization progress.")
    done, total = map(int, match.groups())
    need(unsigned(done) and unsigned(total) and 0 <= done <= total and total > 0)
    return {"completed_sectors": done, "total_sectors": total,
            "percent": round(100 * done / total, 2)}

def view(command, report, array=None):
    rows = report["arrays"]
    if array is not None:
        rows = [row for row in rows if row["array"] == array]
        if not rows:
            raise RemoteError("Requested MD array not observed.", 5)
    result = {key: value for key, value in report.items() if key != "arrays"}
    records = []
    for row in rows:
        item = {"array": row["array"]}
        if command == "list":
            item.update(level=row["level"], array_state=row["array_state"])
        elif command == "status":
            item = dict(row)
        elif command == "members":
            item["members"] = row["members"]
        elif command == "degraded":
            count = row["degraded"]
            item.update(missing_members=count, degraded=(count > 0 if count is not None else None))
        elif command in {"rebuild", "sync"}:
            item.update(sync_action=row["sync_action"], sync_completed_raw=row["sync_completed_raw"],
                        progress=progress(row["sync_completed_raw"]),
                        sync_speed_kib_s=row["sync_speed_kib_s"])
            if command == "sync":
                item["mismatch_sectors"] = row["mismatch_sectors"]
        elif command == "errors":
            item.update(mismatch_sectors=row["mismatch_sectors"],
                        members=[{"device": member["device"], "read_errors": member["read_errors"],
                                  "state": member["state"]} for member in row["members"]])
        elif command == "capacity":
            sectors = row["size_sectors_512"]
            item.update(size_sectors_512=sectors, size_bytes=sectors*512 if sectors is not None else None)
        records.append(item)
    result["arrays"] = records
    result["health_verified"] = False
    return result

def execute(target, command, timeout, array=None):
    require(array is None or isinstance(array, str) and ARRAY_NAME.fullmatch(array),
            "Select an exact MD kernel name, e.g. md0; not a device path or pattern.")
    outcome = ansible_probe(target, "raid.observe", timeout)
    native = outcome.get("data", {})
    need(isinstance(native, dict))
    if outcome["exit_code"] != 0:
        rc = native.get("rc")
        outcome["data"] = {"rc": rc}
        if rc == 124:
            outcome.update(status="error", exit_code=6)
        outcome["error"] = "MD RAID probe failed; check kernel visibility and permissions."
        return outcome
    report = parse(native.get("stdout"))
    # Incomplete evidence must not become a healthy empty list.
    outcome["data"] = view(command, report, array)
    if report["read_errors"] or report["array_names_consistent"] is False:
        outcome.update(status="failed", exit_code=7, error="Incomplete or changing MD array observation.")
    elif not report["mdstat_visible"]:
        outcome.update(status="not_supported", exit_code=5, error="MD procfs evidence unavailable.")
    outcome["note"] = ("Visible Linux MD observations, not a transactional snapshot or health verdict. "
                       "Null values are unknown/not exposed; mismatch/read counters are not a SMART test.")
    if array is not None:
        outcome["array"] = array
    return outcome

def main(argv=None, *, describe=False):
    def configure(command, parser):
        if command != "list":
            parser.add_argument("--array", metavar="MD-NAME")
    def probe(target, command, timeout, args):
        return execute(target, command, timeout, getattr(args, "array", None))
    return run_cli("raidctl", "raid", DESCRIPTIONS, probe, argv, configure=configure, describe=describe)

if __name__ == "__main__":
    sys.exit(main())
