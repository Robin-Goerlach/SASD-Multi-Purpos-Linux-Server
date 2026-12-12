"""Read-only native package diagnostics; distribution selection from os-release."""
import re
import shlex
import sys
import time

from .cli_common import run_cli
from .remote import (RemoteError, PACKAGE_MANAGER_IDS, PACKAGE_NAME, PACKAGE_QUERIES,
                     ansible_probe, package_operation_spec)

DESCRIPTIONS = {
    "manager": "Detect expected package provider from target os-release",
    "list": "List installed package records (not residual dpkg config)",
    "info": "Show installed database records matching one exact package name",
    "installed": "Check presence in installed package records",
    "updates": "Native cached update query; no automatic metadata refresh",
    "security-updates": "Cached security advisories/patches (DNF/Zypper only)",
    "cache-size": "Visible bytes allocated to standard package cache",
    "repositories": "Native repository summary without requested URLs (DNF/Zypper only)",
    "verify": "Verify one installed package using native database metadata",
    "broken": "Native package database/dependency audit (APT/DNF only)",
}
PACKAGE_COMMANDS = {"info", "installed", "verify"}


def parse_release(stdout):
    """Parse only ID and VERSION_ID; never source os-release or execute it."""
    if not isinstance(stdout, str):
        raise RemoteError("Missing os-release output.")
    values = {}
    for line in stdout.splitlines():
        key, sep, value = line.partition("=")
        if key not in {"ID", "VERSION_ID"}:
            continue
        if not sep or key in values:
            raise RemoteError("Ambiguous os-release field.")
        try:
            words = shlex.split(value, posix=True)
        except ValueError as exc:
            raise RemoteError("Invalid os-release field.") from exc
        if len(words) != 1 or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,100}", words[0]):
            raise RemoteError("Invalid os-release field value.")
        values[key] = words[0]
    if "ID" not in values:
        raise RemoteError("Missing operating system ID.")
    return {"os_id": values["ID"], "version_id": values.get("VERSION_ID"),
            "manager": PACKAGE_MANAGER_IDS.get(values["ID"])}


def package_records(manager, stdout):
    if not isinstance(stdout, str):
        raise RemoteError("Missing native package database output.")
    records = []
    for line in stdout.splitlines():
        if not line:
            continue
        fields = line.split("\t")
        if len(fields) != (4 if manager == "apt" else 3) or not all(fields):
            raise RemoteError("Malformed native package record.")
        name, arch, version = fields[:3]
        if not PACKAGE_NAME.fullmatch(name) or ":" in name or not re.fullmatch(r"[A-Za-z0-9_.-]+", arch):
            raise RemoteError("Malformed native package identity.")
        if manager == "apt" and fields[3] != "installed":
            continue
        records.append({"name": name, "architecture": arch, "version": version})
    return records


def matching(records, package):
    name, sep, arch = package.partition(":")
    return [record for record in records if record["name"] == name and
            (not sep or record["architecture"] == arch)]


def transform(command, result):
    if result["exit_code"] != 0:
        data = result.get("data", {})
        if isinstance(data, dict) and data.get("rc") == 124:
            result.update(status="error", exit_code=6, error="Remote package query timed out.")
        return
    if command == "manager":
        return
    data = result.get("data")
    if not isinstance(data, dict) or not isinstance(data.get("stdout"), str):
        raise RemoteError("Missing native package query result.")
    manager = result["manager"]
    stdout = data["stdout"]
    if command in {"list", "info", "installed"}:
        records = package_records(manager, stdout)
        if command != "list":
            records = matching(records, result["package_name"])
            data["installed"] = bool(records)
        data["packages"] = records
        data["count"] = len(records)
        data.pop("stdout", None)
        result["note"] = "Observed installed database only; not package health or availability."
    elif command == "cache-size":
        fields = stdout.strip().split("\t", 1)
        if len(fields) != 2 or not fields[0].isascii() or not fields[0].isdecimal():
            raise RemoteError("Invalid native cache usage.")
        data["allocated_bytes"] = int(fields[0])
        data["path"] = fields[1]
        result["note"] = "Standard cache path, not custom caches; permissions and filesystem allocation matter."
    elif command in {"updates", "security-updates"}:
        data["metadata_freshness"] = "unverified"
        result["note"] = ("Existing metadata only; missing/expired metadata, excluded repositories, "
                          "holds and distribution policies may change the result. Not a security clearance.")
    elif command == "verify":
        data["differences_reported"] = bool(stdout.strip())
        data["coverage"] = "unverified"
        result["note"] = "Native file metadata checks only; no trusted baseline or proof of authenticity."
    elif command == "broken":
        result["note"] = "Native audit output; completion does not prove package or dependency health."
    else:
        result["note"] = "Native repository summary; configuration and reachability are not verified."


def execute(target, command, timeout, package=None):
    started = time.monotonic()
    detection = ansible_probe(target, "package.manager", timeout)
    if detection["exit_code"] != 0:
        return detection
    release = parse_release(detection["data"].get("stdout"))
    manager = release["manager"]
    if manager is None:
        return {"status": "not_supported", "exit_code": 5, **release,
                "error": "Unsupported operating system; no package command executed."}
    if command == "manager":
        return {"status": "ok", "exit_code": 0, **release,
                "data": {"provider_expected": manager, "executable_verified": False},
                "note": "Detected distribution, not installed executable availability."}
    if command not in {"list", "info", "installed", "verify"} and command not in PACKAGE_QUERIES[manager]:
        return {"status": "not_supported", "exit_code": 5, **release,
                "error": "Operation not supported by selected package provider."}
    package_operation_spec("package." + command, manager, package)
    remaining = timeout - (time.monotonic() - started)
    if remaining < 1:
        raise RemoteError("Controller deadline exhausted during provider detection.", 6)
    outcome = ansible_probe(target, "package." + command, remaining,
                            manager=manager, package_name=package)
    # DNF check-update uses 100 for available updates. Require a completed
    # native module result, not unreachable/missing callback/timeout.
    if (manager == "dnf" and command == "updates" and
            outcome["status"] == "failed" and outcome["exit_code"] == 7 and
            outcome.get("backend_rc") == 2 and outcome.get("data", {}).get("rc") == 100):
        outcome.update(status="ok", exit_code=0)
        outcome["data"]["updates_available"] = True
    elif manager == "dnf" and command == "updates" and outcome["exit_code"] == 0:
        outcome["data"]["updates_available"] = False
    outcome.update(release)
    if package is not None:
        outcome["package_name"] = package
    outcome["duration_ms"] = round((time.monotonic() - started) * 1000)
    return outcome


def main(argv=None, *, describe=False):
    def configure(command, parser):
        if command in PACKAGE_COMMANDS:
            parser.add_argument("--package", required=True, metavar="NAME")
    def probe(target, command, timeout, args):
        package = getattr(args, "package", None)
        if package is not None and not PACKAGE_NAME.fullmatch(package):
            raise RemoteError("Exact package name required.", 3)
        return execute(target, command, timeout, package)
    return run_cli("pkgctl", "package", DESCRIPTIONS, probe, argv, transform, configure, describe=describe)


if __name__ == "__main__":
    sys.exit(main())
