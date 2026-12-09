"""Read-only certificate metadata and independently verified TLS endpoint checks."""
from datetime import datetime, timezone
import ipaddress
import json
from pathlib import Path
import re
import ssl
import sys
import time

from .cli_common import run_cli
from .inventory import require
from .remote import (DNS_LABEL, RemoteError, ansible_probe,
                     certificate_operation_spec, run_process)

DESCRIPTIONS = {
    "inspect": "Read public X.509 metadata from one supported target certificate file",
    "expiry": "Observe certificate validity dates and remaining lifetime",
    "verify-expiry": "Assert current validity and minimum remaining lifetime, not trust",
    "tls": "Verify live TLS endpoint chain and identity from the controller",
}


def validity(before, after, now=None):
    try:
        start = ssl.cert_time_to_seconds(before)
        end = ssl.cert_time_to_seconds(after)
        if end <= start:
            raise ValueError("Invalid validity interval")
        start_utc = datetime.fromtimestamp(start, timezone.utc).isoformat()
        end_utc = datetime.fromtimestamp(end, timezone.utc).isoformat()
    except (ValueError, TypeError, OverflowError, OSError) as exc:
        raise RemoteError("Malformed X.509 validity dates.") from exc
    now = time.time() if now is None else now
    return {"not_before_utc": start_utc, "not_after_utc": end_utc,
            "seconds_remaining": int(end - now),
            "valid_now": start <= now < end,
            "validity_state": "not_yet_valid" if now < start else
                              "expired" if now >= end else "currently_valid",
            "clock_source": "controller"}


def parse_x509(stdout):
    if not isinstance(stdout, str):
        raise RemoteError("Missing certificate metadata.")
    result = {}
    for line in stdout.splitlines():
        key, sep, value = line.partition("=")
        key = key.strip()
        if key.lower() == "sha256 fingerprint":
            key = "sha256"
            value = value.strip().replace(":", "").lower()
            if not re.fullmatch(r"[a-f0-9]{64}", value):
                raise RemoteError("Invalid SHA-256 certificate fingerprint.")
        if not sep or key not in {"notBefore", "notAfter", "subject", "issuer", "sha256"} or key in result:
            raise RemoteError("Unexpected or duplicate certificate metadata.")
        result[key] = value.strip()
    if set(result) != {"notBefore", "notAfter", "subject", "issuer", "sha256"}:
        raise RemoteError("Incomplete certificate metadata.")
    return result


def endpoint_identity(name):
    try:
        address = ipaddress.ip_address(name)
        require("%" not in name, "Scoped IPv6 identity unsupported.")
        return str(address)
    except ValueError:
        require(isinstance(name, str) and 1 <= len(name) <= 253 and
                all(DNS_LABEL.fullmatch(label) for label in name.split(".")),
                "TLS identity must be an exact DNS name or IP address.")
        return name


def tls_check(target, port, name, timeout):
    require(type(port) is int and 1 <= port <= 65535, "Invalid TLS port.")
    name = endpoint_identity(name if name is not None else target["address"])
    script = Path(__file__).with_name("tls_probe.py")
    run = run_process([sys.executable, "-I", str(script), target["address"],
                       str(port), name], timeout)
    try:
        outcome = json.loads(run["stdout"])
        if (not isinstance(outcome, dict) or type(outcome.get("exit_code")) is not int
                or outcome["exit_code"] != run["rc"] or run["rc"] not in {0, 4, 6, 7}
                or outcome.get("status") not in {"ok", "failed", "error", "verification_failed"}):
            raise ValueError("Invalid TLS outcome")
    except (ValueError, TypeError) as exc:
        raise RemoteError("Invalid controller TLS result.") from exc
    return {**outcome, "endpoint": {"address": target["address"], "port": port, "name": name},
            "duration_ms": run["duration_ms"], "backend_rc": run["rc"]}


def transform(command, result):
    data = result.get("data", {})
    if not isinstance(data, dict):
        raise RemoteError("Malformed certificate result.")
    if result["exit_code"] != 0:
        if data.get("rc") == 124:
            result.update(status="error", exit_code=6, error="Remote certificate query timed out.")
        return
    if command == "tls":
        if data.get("trust_verified") is not True or data.get("name_verified") is not True:
            raise RemoteError("TLS trust or identity verification not established.")
        data.update(validity(data.get("not_before"), data.get("not_after")))
        result["note"] = "Verified controller-side handshake; no HTTP, revocation or application-health test."
        return
    metadata = parse_x509(data.get("stdout"))
    data["certificate"] = metadata
    data.update(validity(metadata["notBefore"], metadata["notAfter"]))
    data["trust_verified"] = False
    data.pop("stdout", None)
    if command == "verify-expiry":
        passed = data["valid_now"] and data["seconds_remaining"] >= result["minimum_days"] * 86400
        data["verification_passed"] = passed
        if not passed:
            result.update(status="verification_failed", exit_code=7,
                          error="Certificate validity or minimum remaining lifetime requirement not met.")
    result["note"] = "First certificate in selected file; controller clock; no chain, name or live deployment verification."


def main(argv=None, *, describe=False):
    def configure(command, parser):
        if command == "tls":
            parser.add_argument("--port", type=int, default=443)
            parser.add_argument("--name", metavar="TLS-IDENTITY")
        else:
            parser.add_argument("--file", required=True, metavar="CERTIFICATE")
            if command == "verify-expiry":
                parser.add_argument("--minimum-days", type=int, default=30)
    def probe(target, command, timeout, args):
        if command == "tls":
            return tls_check(target, args.port, args.name, timeout)
        certificate_operation_spec("certificate.inspect", args.file)
        minimum = getattr(args, "minimum_days", None)
        require(minimum is None or 0 <= minimum <= 3650, "Minimum days must be 0..3650.")
        outcome = ansible_probe(target, "certificate.inspect", timeout, certificate_path=args.file)
        return {**outcome, "certificate_path": args.file, **(
            {"minimum_days": minimum} if minimum is not None else {})}
    return run_cli("certctl", "certificate", DESCRIPTIONS, probe, argv, transform, configure, describe=describe)


if __name__ == "__main__":
    sys.exit(main())

