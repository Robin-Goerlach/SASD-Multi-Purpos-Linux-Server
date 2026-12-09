"""Read-only Apache, Nginx and PHP diagnostics via Ansible ad-hoc."""
import json
import re
import sys
from . import svcctl, logctl
from .cli_common import run_cli
from .inventory import require
from .remote import RemoteError, WEB_UNIT, ansible_probe, web_operation_spec
from .web_probes import WEB_BINARIES

DESCRIPTIONS = {
    "provider": "Detect known installed client/server binaries on target PATH",
    "status": "Observe an exact Apache or Nginx service state",
    "version": "Read selected web server executable version",
    "workers": "Count visible matching process names, including master processes",
    "php-status": "Observe an exact PHP-FPM systemd service state",
    "php-version": "Read selected PHP executable version without php.ini",
    "errors": "Read current-boot visible warnings/errors of a supported service",
}
WEB = ("apache2", "httpd", "nginx")
PHP = tuple(binary for binary in WEB_BINARIES if binary.startswith("php"))

def need(condition):
    if not condition:
        raise RemoteError("Malformed web report; raw output withheld.")

def transform(command, result):
    native = result.get("data", {})
    need(isinstance(native, dict))
    if result["exit_code"] != 0:
        rc = native.get("rc")
        result["data"] = {"rc": rc}
        if rc == 124:
            result.update(status="error", exit_code=6)
        result["error"] = "Web query failed; check installed tools and permissions."
        return
    try:
        report = json.loads(native.get("stdout", ""))
    except (ValueError, TypeError, RecursionError) as exc:
        raise RemoteError("Invalid web report.") from exc
    need(isinstance(report, dict))
    if command == "provider":
        need(set(report) == {"installed"} and isinstance(report["installed"], dict)
             and set(report["installed"]) == set(WEB_BINARIES)
             and all(type(value) is bool for value in report["installed"].values()))
        result["data"] = {"installed_binaries": report["installed"], "service_verified": False}
    elif command == "workers":
        need(set(report) == {"counts"} and isinstance(report["counts"], dict))
        need(all(re.fullmatch(r"apache2|httpd|nginx|php-fpm(?:[0-9]+\.[0-9]+)?", key)
                 and type(value) is int and 0 < value < (1 << 32)
                 for key, value in report["counts"].items()))
        result["data"] = {"visible_process_counts": report["counts"], "worker_count_verified": False}
    elif report == {"unavailable": True} and report["unavailable"] is True:
        result.update(status="not_supported", exit_code=5, data={},
                      error="Selected executable not found.")
    else:
        need(set(report) == {"version"} and isinstance(report["version"], str)
             and re.fullmatch(r"[0-9][A-Za-z0-9.+~_-]{0,80}", report["version"]))
        result["data"] = {"version": report["version"], "running_version_verified": False}
    result["note"] = "Observed executable or visible process metadata only; no application health verdict."

def execute(target, command, timeout, unit=None, binary=None):
    if command in {"status", "php-status", "errors"}:
        require(isinstance(unit, str) and WEB_UNIT.fullmatch(unit),
                "Exact supported web/PHP service unit required.")
        if command == "status":
            require(unit in {"apache2.service", "httpd.service", "nginx.service"}, "Select a web server unit.")
        if command == "php-status":
            require(unit.startswith("php"), "Select a PHP-FPM service unit.")
        if command == "errors":
            result = ansible_probe(target, "web.errors", timeout, unit=unit)
            logctl.transform("errors", result)
        else:
            result = ansible_probe(target, "service.status", timeout, unit=unit)
            svcctl.transform("status", result)
        result["unit"] = unit
        return result
    operation = "web.version" if command in {"version", "php-version"} else "web." + command
    if command == "version":
        require(binary in WEB, "Select a supported web server binary.")
    elif command == "php-version":
        require(binary in PHP, "Select a supported PHP binary.")
    web_operation_spec(operation, binary)
    result = ansible_probe(target, operation, timeout, web_binary=binary)
    transform(command, result)
    if binary:
        result["binary"] = binary
    return result

def main(argv=None, *, describe=False):
    def configure(command, parser):
        if command in {"status", "php-status", "errors"}:
            parser.add_argument("--unit", required=True)
        if command == "version":
            parser.add_argument("--binary", choices=WEB, required=True)
        if command == "php-version":
            parser.add_argument("--binary", choices=PHP, default="php")
    def probe(target, command, timeout, args):
        return execute(target, command, timeout, getattr(args, "unit", None),
                       getattr(args, "binary", None))
    return run_cli("webctl", "web", DESCRIPTIONS, probe, argv, configure=configure, describe=describe)

if __name__ == "__main__":
    sys.exit(main())
