"""Read-only disk and filesystem probes; no cleanup or device modification."""
import json
import sys

from .cli_common import run_cli
from .remote import RemoteError, ansible_probe

DESCRIPTIONS = {
    "usage": "Local filesystem capacity in bytes (GNU df)",
    "inodes": "Local filesystem inode usage (GNU df)",
    "devices": "List block devices in structured form (lsblk)",
    "mounts": "List mounted filesystems in structured form (findmnt)",
    "top": "Scan first-level root directory usage, staying on root filesystem",
    "tmp-usage": "Capacity of filesystems containing /, /tmp and /var/tmp",
    "open-deleted": "Report visible deleted open files (lsof, limited by privileges)",
    "readonly": "List mounts whose options explicitly include ro",
}


def transform(command, result):
    """Decode native JSON only on successful probes; never parse df by whitespace."""
    data = result.get("data", {})
    if not isinstance(data, dict):
        raise RemoteError("Malformed disk probe result.")
    if result["exit_code"] != 0:
        if data.get("rc") == 124:
            result.update(status="error", exit_code=6,
                          error="Remote command timed out; result may be incomplete.")
        elif command == "open-deleted" and data.get("rc") == 1:
            result["note"] = "lsof returned 1; no visible match or an error. Not proof of absence."
        return
    if command not in {"devices", "mounts", "readonly"}:
        if command in {"top", "open-deleted"}:
            result["note"] = "Visibility limited by the remote account; absence is not proof."
        return
    key = "blockdevices" if command == "devices" else "filesystems"
    try:
        native = json.loads(data["stdout"])
        records = native[key]
        if not isinstance(records, list) or not all(isinstance(item, dict) for item in records):
            raise ValueError("Invalid collection")
        if command == "readonly":
            for item in records:
                if not isinstance(item.get("options"), str):
                    raise ValueError("Missing mount options")
            records = [item for item in records if "ro" in item["options"].split(",")]
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        raise RemoteError("Invalid native disk JSON; cannot interpret result.") from exc
    data[key] = records
    # Retain original stdout for devices/mounts; readonly output must not
    # present the unfiltered mount list as if it were the selected subset.
    if command == "readonly":
        data.pop("stdout", None)
        result["note"] = "Read-only mounts can be intentional; this is not a health verdict."


def main(argv=None):
    def probe(target, command, timeout):
        return ansible_probe(target, "disk." + command, timeout)
    return run_cli("diskctl", "disk", DESCRIPTIONS, probe, argv, transform)


if __name__ == "__main__":
    sys.exit(main())

