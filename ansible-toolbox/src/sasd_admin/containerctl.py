"""Read-only Docker and Podman diagnostics via native Ansible ad-hoc calls."""
import json
import re
import sys
from .cli_common import run_cli
from .container_probes import DETAILS, ENGINES
from .remote import RemoteError, ansible_probe, container_operation_spec

DESCRIPTIONS = {
    "provider": "Detect installed engine clients (not engine connectivity)",
    "list": "List full container IDs and names",
    "status": "Read selected container state and exit code",
    "health": "Read existing healthcheck status without running a healthcheck",
    "resources": "Read one native resource statistics sample",
    "images": "List visible image identifiers, repositories and tags",
    "storage": "Read engine storage summary; potentially I/O-intensive",
    "volumes": "List volume names and drivers",
    "networks": "List network names and drivers",
    "restart-count": "Read native restart count",
}
FIELDS = {
    "list": ("id", "names"), "images": ("id", "repository", "tag"),
    "volumes": ("name", "driver"), "networks": ("name", "driver"),
    "status": ("state", "running", "exit_code", "oom_killed"),
    "health": ("health",), "resources": ("cpu", "memory_usage", "memory_percent", "pids"),
    "restart-count": ("restart_count",),
}


def need(condition):
    if not condition:
        raise RemoteError("Malformed container report; raw engine output withheld.")


def printable(value):
    return isinstance(value, str) and len(value) <= 1024 and all(c.isprintable() for c in value)


def row_data(command, values):
    fields = FIELDS[command]
    need(isinstance(values, list) and len(values) == len(fields))
    row = dict(zip(fields, values))
    if command == "status":
        need(printable(row["state"]) and bool(row["state"]) and type(row["running"]) is bool
             and type(row["oom_killed"]) is bool and type(row["exit_code"]) is int
             and -(1<<31) <= row["exit_code"] < (1<<31))
    elif command == "restart-count":
        need(type(row["restart_count"]) is int and 0 <= row["restart_count"] < (1<<64))
    elif command == "health":
        need(row["health"] is None or printable(row["health"]))
        row["health"] = row["health"] or None
    elif command == "list":
        need(isinstance(row["id"], str) and re.fullmatch(r"[a-f0-9]{64}", row["id"]))
        names = row["names"]
        if isinstance(names, str):
            names = [names]
        need(isinstance(names, list) and len(names) <= 128 and all(printable(v) for v in names))
        row["names"] = names
    elif command == "resources":
        for key, value in row.items():
            need(printable(value) or (key == "pids" and type(value) is int and 0 <= value < (1<<64)))
            if value in ("--", "N/A", ""):
                row[key] = None
    else:
        need(all(printable(value) for value in row.values()))
    return row


def transform(command, result):
    native = result.get("data", {})
    need(isinstance(native, dict))
    if result["exit_code"] != 0:
        result["data"] = {"rc": native.get("rc")}
        if native.get("rc") == 124:
            result.update(status="error", exit_code=6)
        result["error"] = "Ansible container query failed."
        return
    try:
        report = json.loads(native.get("stdout", ""))
    except (ValueError, TypeError, RecursionError) as exc:
        raise RemoteError("Invalid container report.") from exc
    need(isinstance(report, dict))
    state = report.get("state")
    if state in ("failed", "timeout", "unavailable"):
        need(set(report) <= {"state", "native_rc"})
        rc = report.get("native_rc")
        need(rc is None or type(rc) is int)
        result["data"] = {"native_rc": rc}
        code = {"failed": 7, "timeout": 6, "unavailable": 5}[state]
        result.update(status="not_supported" if code == 5 else "failed",
                      exit_code=code, error="Engine query unavailable or unsuccessful; check existing access and version.")
        return
    need(state == "ok")
    if command == "provider":
        need(set(report) == {"state", "installed"} and isinstance(report["installed"], dict)
             and set(report["installed"]) == set(ENGINES)
             and all(type(value) is bool for value in report["installed"].values()))
        result["data"] = {"installed_clients": report["installed"], "connectivity_verified": False}
    elif command == "storage":
        need(set(report) == {"state", "summary"} and isinstance(report["summary"], str)
             and 0 < len(report["summary"]) <= 131072
             and all(c.isprintable() or c in "\n\t" for c in report["summary"]))
        result["data"] = {"summary": report["summary"]}
    else:
        need(set(report) == {"state", "rows"} and isinstance(report["rows"], list)
             and len(report["rows"]) <= 512 and (command not in DETAILS or len(report["rows"]) == 1))
        rows = [row_data(command, values) for values in report["rows"]]
        result["data"] = {"records": rows}
        if command == "health" and rows[0]["health"] is None:
            result.update(status="not_supported", exit_code=5, error="No healthcheck status reported.")
        if command == "resources" and not any(v is not None for v in rows[0].values()):
            result.update(status="not_supported", exit_code=5, error="No resource statistics reported.")
    result["note"] = "Visible engine observations only; no application health or completeness guarantee."


def execute(target, command, timeout, engine=None, container_id=None):
    operation = "container." + command
    container_operation_spec(operation, engine, container_id)
    result = ansible_probe(target, operation, timeout, engine=engine, container_id=container_id)
    transform(command, result)
    if engine:
        result["engine"] = engine
    if container_id:
        result["container_id"] = container_id
    return result


def main(argv=None, *, describe=False):
    def configure(command, parser):
        if command != "provider":
            parser.add_argument("--engine", choices=ENGINES, required=True)
        if command in DETAILS:
            parser.add_argument("--container", required=True, metavar="FULL-ID")
    def probe(target, command, timeout, args):
        return execute(target, command, timeout, getattr(args, "engine", None),
                       getattr(args, "container", None))
    return run_cli("containerctl", "container", DESCRIPTIONS, probe, argv, configure=configure, describe=describe)


if __name__ == "__main__":
    sys.exit(main())
