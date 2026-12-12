"""Fixed LVM metadata and live reporting via the existing Ansible executor."""
import json
import re
import sys
from decimal import Decimal
from .cli_common import run_cli
from .remote import LVM_FIELDS, RemoteError, ansible_probe

DESCRIPTIONS = {
    "pv": "Report visible physical-volume metadata",
    "vg": "Report visible volume-group metadata",
    "lv": "Report visible logical-volume metadata",
    "capacity": "Report allocated and unallocated VG bytes",
    "free": "Report unallocated VG bytes, not filesystem free space",
    "snapshots": "Report LVs with a recorded origin",
    "thin-pools": "Report thin-pool metadata, not live utilization",
    "usage": "Explicit live lvs report of data/metadata percentages",
}
BACKENDS = {"pv":"pv", "vg":"vg", "lv":"lv", "capacity":"vg", "free":"vg",
            "snapshots":"lv", "thin-pools":"lv", "usage":"usage"}
SIZES = {"pv_size", "pv_free", "vg_size", "vg_free", "lv_size"}
COUNTS = {"pv_count", "lv_count"}
PERCENTAGES = {"data_percent", "metadata_percent"}

def need(condition):
    if not condition:
        raise RemoteError("Malformed or ambiguous LVM report; raw output withheld.")

def unique(pairs):
    result = {}
    for key, value in pairs:
        need(key not in result)
        result[key] = value
    return result

def numeric(value):
    need(isinstance(value, str))
    value = value.strip()
    if not value:
        return None
    # In byte units accept integers and exact integral decimal formatting;
    # reject rounded/bounded markers rather than inventing exact values.
    need(re.fullmatch(r"[0-9]{1,20}(?:\.0{1,8})?", value) is not None)
    integer = int(Decimal(value))
    need(0 <= integer < 1<<64)
    return integer

def percentage(value):
    need(isinstance(value, str))
    value = value.strip()
    if not value:
        return None
    need(re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,8})?", value) is not None)
    decimal = Decimal(value)
    need(0 <= decimal <= 100)
    return float(decimal)

def text_field(value):
    need(isinstance(value, str) and len(value) <= 1024 and all(c.isprintable() for c in value))
    return value.strip() or None

def parse(raw, backend):
    need(isinstance(raw, str) and 0 < len(raw) <= 524288)
    try:
        report = json.loads(raw, object_pairs_hook=unique)
    except (ValueError, RecursionError) as exc:
        raise RemoteError("Invalid LVM JSON report.") from exc
    kind = "lv" if backend == "usage" else backend
    need(isinstance(report, dict) and set(report) == {"report"}
         and isinstance(report["report"], list) and len(report["report"]) == 1)
    section = report["report"][0]
    need(isinstance(section, dict) and set(section) == {kind})
    rows = section[kind]
    need(isinstance(rows, list) and len(rows) <= 2048)
    normalized = []
    identities = set()
    for row in rows:
        need(isinstance(row, dict) and set(row) == set(LVM_FIELDS[backend]))
        item = {}
        for key, value in row.items():
            if key in SIZES:
                item[key+"_bytes"] = numeric(value)
            elif key in COUNTS:
                item[key] = numeric(value)
            elif key in PERCENTAGES:
                item[key] = percentage(value)
            else:
                item[key] = text_field(value)
        identity = ((item["vg_name"], item["lv_name"]) if kind == "lv" else
                    (item["pv_name"],) if kind == "pv" else (item["vg_name"],))
        need(all(identity) and identity not in identities)
        identities.add(identity)
        if kind in {"pv", "vg"}:
            size, free = item[kind+"_size_bytes"], item[kind+"_free_bytes"]
            need(size is None or free is None or free <= size)
        if kind == "lv":
            attr = item["lv_attr"]
            need(attr is not None and len(attr) == 10 and re.fullmatch(r"[A-Za-z0-9-]{10}", attr))
            item["thin_pool"] = attr[0] == "t"
        normalized.append(item)
    return normalized

def view(command, rows):
    if command in {"capacity", "free"}:
        records = []
        for row in rows:
            size, free = row["vg_size_bytes"], row["vg_free_bytes"]
            records.append({"vg_name":row["vg_name"], "size_bytes":size, "free_bytes":free,
                            "allocated_bytes":size-free if size is not None and free is not None else None,
                            "allocated_percent":round(100*(size-free)/size,2)
                                if size and free is not None else None})
        return records
    if command == "snapshots":
        return [row for row in rows if row["origin"] is not None]
    if command == "thin-pools":
        return [row for row in rows if row["thin_pool"]]
    return rows

def execute(target, command, timeout):
    backend = BACKENDS[command]
    outcome = ansible_probe(target, "lvm."+backend, timeout)
    native = outcome.get("data", {})
    need(isinstance(native, dict))
    if outcome["exit_code"] != 0:
        rc = native.get("rc")
        outcome["data"] = {"rc":rc}
        if rc == 124:
            outcome.update(status="error",exit_code=6)
        outcome["error"] = "LVM report failed; verify installed tools and existing permissions."
        return outcome
    rows = parse(native.get("stdout"), backend)
    records = view(command, rows)
    # Native warnings can indicate partial/missing devices even on exit 0.
    # Preserve the structured records without echoing paths from stderr.
    warnings = native.get("stderr", "")
    need(isinstance(warnings,str))
    outcome["data"] = {"records":records, "metadata_only":backend!="usage",
                       "native_warnings_present":bool(warnings.strip()),
                       "health_verified":False}
    if warnings.strip():
        outcome.update(status="failed",exit_code=7,error="LVM reported warnings; evidence may be incomplete.")
    elif command == "usage" and not any(
            row["data_percent"] is not None or row["metadata_percent"] is not None for row in records):
        outcome.update(status="not_supported",exit_code=5,error="No live utilization counters available.")
    outcome["note"] = ("LVM report only, not filesystem capacity, full topology or recoverability. "
                       "Missing values remain null. Live percentages depend on active device-mapper targets.")
    return outcome

def main(argv=None, *, describe=False):
    return run_cli("lvmctl","lvm",DESCRIPTIONS,execute,argv, describe=describe)

if __name__ == "__main__":
    sys.exit(main())
