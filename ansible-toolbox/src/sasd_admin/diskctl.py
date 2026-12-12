"""Read-only disk and filesystem probes; no cleanup or device modification."""
import json
import sys

from .cli_common import run_cli
from .remote import RemoteError, ansible_probe

DESCRIPTIONS = {
    "usage": "Local filesystem capacity in bytes (GNU df)",
    "inodes": "Local filesystem inode usage (GNU df)",
    "devices": "List block devices in structured form (lsblk)",
    "mounts": "List mounted targets, filesystem types and per-mount VFS flags",
    "top": "Scan first-level root directory usage, staying on root filesystem",
    "tmp-usage": "Capacity of filesystems containing /, /tmp and /var/tmp",
    "open-deleted": "Report visible deleted open files (lsof, limited by privileges)",
    "readonly": "List mounts whose per-mount VFS flags explicitly include ro",
    "health": "Read SMART health status of an explicitly selected disk",
    "nvme": "Read NVMe SMART log of an explicitly selected device",
}


def transform(command, result):
    """Decode native JSON only on successful probes; never parse df by whitespace."""
    data = result.get("data", {})
    if not isinstance(data, dict):
        raise RemoteError("Malformed disk probe result.")
    if command in {"health", "nvme"}:
        health_result(command, result, data)
        return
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
        if command in {"mounts", "readonly"}:
            normalized = []
            for item in records:
                if set(item) != {"target", "fstype", "vfs-options"} or not all(
                        isinstance(item[key], str) for key in item):
                    raise ValueError("Unexpected mount fields")
                flags = item["vfs-options"]
                if not flags or not all(flag and flag.isascii() and flag.isprintable()
                                        for flag in flags.split(",")):
                    raise ValueError("Missing or invalid VFS flags")
                normalized.append({"target": item["target"], "fstype": item["fstype"],
                                   "options": flags})
            records = normalized
            if command == "readonly":
                records = [item for item in records if "ro" in item["options"].split(",")]
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        raise RemoteError("Invalid native disk JSON; cannot interpret result.") from exc
    data[key] = records
    # For mount reports only emit the selected normalized fields.
    if command in {"mounts", "readonly"}:
        data.pop("stdout", None)
        result["note"] = ("Per-mount VFS flags only; source and filesystem-specific options omitted. "
                          "Absence of ro does not prove a writable filesystem.")


def health_result(command, result, data):
    """Preserve native status and distinguish probe completion from drive health."""
    if result["exit_code"] not in {0, 7}:
        return
    rc = data.get("rc")
    try:
        native = json.loads(data.get("stdout", ""))
        if not isinstance(native, dict):
            raise ValueError("not a JSON object")
    except (ValueError, TypeError, RecursionError):
        if rc == 124:
            result.update(status="error", exit_code=6,
                          error="Remote timeout or ambiguous native exit 124; no complete report.")
        elif result["exit_code"] == 0:
            raise RemoteError("No valid native drive health JSON.")
        return
    data["report"] = native
    if command == "health":
        metadata = native.get("smartctl")
        native_rc = metadata.get("exit_status") if isinstance(metadata, dict) else None
        if type(rc) is not int or type(native_rc) is not int or native_rc != rc or not 0 <= rc <= 255:
            if rc == 124:
                result.update(status="error", exit_code=6, error="Incomplete SMART report or timeout.")
                return
            raise RemoteError("SMART status does not match native command status.")
        data["smart_exit_bits"] = [bit for bit in range(8) if rc & (1 << bit)]
        # Bits 0-2 indicate command/device/SMART command errors. Health
        # evidence from partial reports is retained, never treated as success.
        health = native.get("smart_status")
        passed = health.get("passed") if isinstance(health, dict) else None
        data["health"] = ("failing" if passed is False or rc & 8 else
                          "warning" if rc & 240 else
                          "unknown" if rc & 7 or passed is not True else "reported_pass")
        if rc & 7 or (rc == 0 and passed is not True):
            result.update(status="failed", exit_code=7)
        # Native nonzero remains a nonzero toolbox result even for a
        # completed probe reporting a drive warning/failure.
        result["note"] = "SMART is not a prediction of all failures; drive may wake during probing."
    else:
        if rc == 124 and result["exit_code"] != 0:
            result.update(status="error", exit_code=6, error="Remote NVMe probe timed out.")
        warning = native.get("critical_warning")
        data["health"] = ("unknown" if result["exit_code"] != 0 or type(warning) is not int
                          else "warning" if warning else "no_critical_warning_reported")
        if result["exit_code"] == 0 and (type(warning) is not int or not 0 <= warning <= 255):
            result.update(status="failed", exit_code=7, error="Missing or invalid NVMe critical warning field.")
            data["health"] = "unknown"
        result["note"] = "NVMe log only; no self-test, no guarantee of device health."


def main(argv=None, *, describe=False):
    def configure(command, parser):
        if command in {"health", "nvme"}:
            parser.add_argument("--device", required=True, metavar="/dev/DEVICE")
    def probe(target, command, timeout, args):
        if command in {"health", "nvme"}:
            return ansible_probe(target, "disk." + command, timeout, args.device)
        return ansible_probe(target, "disk." + command, timeout)
    return run_cli("diskctl", "disk", DESCRIPTIONS, probe, argv, transform, configure, describe=describe)


if __name__ == "__main__":
    sys.exit(main())
