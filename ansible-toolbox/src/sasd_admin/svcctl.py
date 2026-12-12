"""Read-only systemd service diagnostics; observed state is not application health."""
import sys

from .cli_common import run_cli
from .remote import (RemoteError, SERVICE_PROPERTIES, SERVICE_UNIT_OPERATIONS,
                     ansible_probe, service_operation_spec)

DESCRIPTIONS = {
    "list": "List loaded systemd service units (including inactive)",
    "status": "Read exact service state and last execution result",
    "failed": "List all failed systemd units",
    "enabled": "List persistently or runtime-enabled service unit files",
    "timers": "List known systemd timers",
    "dependencies": "List dependencies of one exact service unit",
    "sockets": "List known systemd socket units",
    "resources": "Read service accounting and resource counters",
    "restart-count": "Read systemd automatic restart counter",
    "verify": "Verify that one exact service is loaded and active (state only)",
}

NUMERIC_RESOURCES = ("MemoryCurrent", "MemoryPeak", "CPUUsageNSec",
                     "TasksCurrent", "TasksMax", "IOReadBytes", "IOWriteBytes")
UINT64_MAX = (1 << 64) - 1


def properties_from_stdout(command, stdout):
    """Parse only expected properties, refusing ambiguous or repeated output."""
    allowed = set(SERVICE_PROPERTIES["service." + command])
    properties = {}
    if not isinstance(stdout, str):
        raise RemoteError("Missing native systemd stdout.")
    for line in stdout.splitlines():
        if not line:
            continue
        key, separator, value = line.partition("=")
        if not separator or key not in allowed or key in properties:
            raise RemoteError("Unexpected or duplicate systemd property.")
        properties[key] = value
    return properties


def as_counter(value):
    """Missing, not-set, unlimited and sentinel values must never become zero."""
    if not isinstance(value, str) or not value.isascii() or not value.isdecimal() or len(value) > 20:
        return None
    number = int(value)
    return number if number < UINT64_MAX else None


def transform(command, result):
    data = result.get("data", {})
    if not isinstance(data, dict):
        raise RemoteError("Malformed service probe result.")
    if result["exit_code"] != 0:
        if data.get("rc") == 124:
            result.update(status="error", exit_code=6, error="Remote systemd query timed out.")
        # No successful state or verification claim after native query failure.
        return
    if not isinstance(data.get("stdout"), str):
        raise RemoteError("Missing native systemd stdout.")
    if "service." + command not in SERVICE_PROPERTIES:
        result["note"] = "Native systemctl listing; not a verdict on application health."
        return
    properties = properties_from_stdout(command, data["stdout"])
    for key in ("Id", "LoadState", "ActiveState", "SubState"):
        if not properties.get(key):
            raise RemoteError("Incomplete systemd service state.")
    data["properties"] = properties
    data["unit_found"] = properties["LoadState"] != "not-found"
    data["active"] = properties["ActiveState"] == "active"
    data["failed"] = properties["ActiveState"] == "failed"
    if command == "resources":
        data["counters"] = {key: as_counter(properties.get(key)) for key in NUMERIC_RESOURCES}
        result["note"] = ("Counters depend on systemd/kernel/accounting support. Null means "
                          "unavailable, unbounded or unsupported; not zero. CPU counter is cumulative nanoseconds.")
    elif command == "restart-count":
        data["automatic_restarts"] = as_counter(properties.get("NRestarts"))
        result["note"] = "NRestarts is systemd's automatic restart counter, not a lifetime count of all starts."
        if data["automatic_restarts"] is None:
            result.update(status="failed", exit_code=7, error="Automatic restart counter unavailable.")
    elif command == "verify":
        passed = properties["LoadState"] == "loaded" and data["active"]
        data["verification_passed"] = passed
        result["note"] = "Systemd loaded/active state only; no application, port or protocol verification."
        if not passed:
            result.update(status="verification_failed", exit_code=7,
                          error="Service does not meet the loaded-and-active condition.")
    else:
        result["note"] = "Observed manager state; an inactive oneshot or disabled unit can be intentional."


def main(argv=None, *, describe=False):
    def configure(command, parser):
        if "service." + command in SERVICE_UNIT_OPERATIONS:
            parser.add_argument("--unit", required=True, metavar="NAME.service")
    def probe(target, command, timeout, args):
        operation = "service." + command
        if operation in SERVICE_UNIT_OPERATIONS:
            # Validate before dispatch, including when a backend is mocked.
            service_operation_spec(operation, args.unit)
            outcome = ansible_probe(target, operation, timeout, unit=args.unit)
            return {**outcome, "unit": args.unit}
        return ansible_probe(target, operation, timeout)
    return run_cli("svcctl", "service", DESCRIPTIONS, probe, argv, transform, configure, describe=describe)


if __name__ == "__main__":
    sys.exit(main())

