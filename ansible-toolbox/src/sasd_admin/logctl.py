"""Single-host log queries; never clear, rotate, vacuum or modify logs."""
import json
import sys

from .cli_common import run_cli
from .remote import JOURNAL_LIMIT, RemoteError, ansible_probe, log_operation_spec

DESCRIPTIONS = {
    "usage": "Visible first-level /var/log disk usage (may generate I/O)",
    "journal-usage": "Visible journal disk usage",
    "errors": "Last 100 visible error-or-higher entries from current boot",
    "warnings": "Last 100 visible warning-priority entries from current boot",
    "unit": "Last 100 visible entries for one exact service in current boot",
    "kernel": "Last 100 visible kernel entries from current boot",
    "boot": "Last 100 visible entries for one selected boot",
    "boots": "List visible retained boots",
    "rotation-status": "Logrotate systemd timer listing, not rotation success",
    "journal-status": "Systemd journal service state",
    "forwarding-status": "Known local logging-related unit states, not delivery verification",
    "integrity": "Explicit journal consistency check; can generate significant I/O",
}
MESSAGE_COMMANDS = {"errors", "warnings", "unit", "kernel", "boot"}
NOTE = ("Only entries visible to the remote account are considered. "
        "Empty output is not proof of no incidents, full access or retention.")


def transform(command, result):
    data = result.get("data", {})
    if not isinstance(data, dict):
        raise RemoteError("Malformed log query result.")
    if result["exit_code"] != 0:
        if data.get("rc") == 124:
            result.update(status="error", exit_code=6,
                          error="Remote log query timed out; report incomplete.")
        result["note"] = "No complete report; check prerequisites and existing read permissions."
        return
    stdout = data.get("stdout")
    stderr = data.get("stderr", "")
    if not isinstance(stdout, str) or not isinstance(stderr, str):
        raise RemoteError("Missing or invalid native log output.")
    if command in MESSAGE_COMMANDS:
        entries = []
        try:
            # journalctl JSON is one JSON object per line. Binary/multiple
            # field values may be arrays; preserve them rather than coercing.
            for line in stdout.split("\n"):
                if not line.strip():
                    continue
                entry = json.loads(line)
                if not isinstance(entry, dict) or not isinstance(entry.get("__CURSOR"), str):
                    raise ValueError("Invalid journal entry")
                entries.append(entry)
                if len(entries) > JOURNAL_LIMIT:
                    raise ValueError("Exceeded journal entry limit")
        except (ValueError, TypeError, RecursionError) as exc:
            raise RemoteError("Invalid native journal JSON; no complete report.") from exc
        data["entries"] = entries
        data["entry_count"] = len(entries)
        data["limit"] = JOURNAL_LIMIT
        data["limit_reached"] = len(entries) == JOURNAL_LIMIT
        data["visibility"] = "unverified"
        data["native_diagnostics_present"] = bool(stderr.strip())
        data.pop("stdout", None)
        result["note"] = NOTE
    elif command == "journal-status":
        from .svcctl import properties_from_stdout
        properties = properties_from_stdout("verify", stdout)
        if any(not properties.get(key) for key in ("Id", "LoadState", "ActiveState", "SubState")):
            raise RemoteError("Incomplete journald service state.")
        data["properties"] = properties
        result["note"] = "Manager state only, not journal persistence, access or delivery assurance."
    elif command == "integrity":
        data["check_completed"] = True
        data["authenticity_verified"] = False
        data["coverage"] = "unverified"
        result["note"] = ("Native consistency check of accessible files completed; "
                          "no authenticity or coverage proof. Inspect native output and diagnostics.")
    elif command == "rotation-status":
        result["note"] = "Timer scheduling only; no proof logrotate ran successfully or covers all logs."
    elif command == "forwarding-status":
        result["note"] = ("Known local loaded service units only; no configuration, "
                          "destination, transport or receipt verification.")
    else:
        result["note"] = NOTE + " Native output is retained; usage totals are visibility-limited."


def main(argv=None, *, describe=False):
    def configure(command, parser):
        if command == "unit":
            parser.add_argument("--unit", required=True, metavar="NAME.service")
        if command == "boot":
            parser.add_argument("--boot-index", type=int, default=0, metavar="-20..0")
    def probe(target, command, timeout, args):
        operation = "log." + command
        unit = getattr(args, "unit", None)
        boot_index = getattr(args, "boot_index", None)
        log_operation_spec(operation, unit, boot_index)
        kwargs = {}
        if unit is not None:
            kwargs["unit"] = unit
        if boot_index is not None:
            kwargs["boot_index"] = boot_index
        result = ansible_probe(target, operation, timeout, **kwargs)
        return {**result, **kwargs}
    return run_cli("logctl", "log", DESCRIPTIONS, probe, argv, transform, configure, describe=describe)


if __name__ == "__main__":
    sys.exit(main())
