#!/usr/bin/env python3
"""Read-only health and security-invariant checks for the SASD AP host."""

import argparse
from datetime import datetime, timezone
import ipaddress
import json
import os
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
import sys


REQUIRED_FIELDS = {
    "ap_interface", "uplink_interface", "ap_address", "admin_user",
    "admin_client_ipv4", "expected_tcp_ports", "expected_udp_ports",
    "certificate_file", "certificate_warning_days", "disk_warning_percent",
    "disk_critical_percent", "temperature_warning_celsius",
    "fail_closed_on_network_drift", "integrity_scan_paths",
    "clamav_scan_paths",
}
EXPECTED_UNITS = (
    "sasd-ap.target", "sasd-ap-firewall.service", "sasd-wlan-address.service",
    "sasd-hostapd.service", "sasd-dhcp.service", "sasd-sshd.service",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate_config(config):
    require(isinstance(config, dict) and config.keys() == REQUIRED_FIELDS,
            "Das Sicherheitsinventar muss genau die Felder des Beispiels enthalten.")
    for key in ("ap_interface", "uplink_interface", "admin_user", "certificate_file"):
        require(isinstance(config[key], str) and config[key], f"{key} muss gesetzt sein.")
    require(config["ap_interface"] != config["uplink_interface"],
            "AP- und Uplink-Schnittstelle müssen verschieden sein.")
    require(ipaddress.IPv4Address(config["ap_address"]).is_private,
            "ap_address muss eine private IPv4-Adresse sein.")
    client = config["admin_client_ipv4"]
    require(client is None or ipaddress.IPv4Address(client).is_private,
            "admin_client_ipv4 muss null oder eine private IPv4-Adresse sein.")
    for key in ("expected_tcp_ports", "expected_udp_ports"):
        ports = config[key]
        require(isinstance(ports, list) and len(ports) == len(set(ports))
                and all(type(port) is int and 1 <= port <= 65535 for port in ports),
                f"{key} enthält ungültige oder doppelte Ports.")
    for key in ("certificate_warning_days", "disk_warning_percent",
                "disk_critical_percent", "temperature_warning_celsius"):
        require(type(config[key]) is int and config[key] > 0, f"{key} muss positiv sein.")
    require(config["disk_warning_percent"] < config["disk_critical_percent"] < 100,
            "Die Speicherplatz-Schwellen sind nicht plausibel.")
    require(type(config["fail_closed_on_network_drift"]) is bool,
            "fail_closed_on_network_drift muss boolesch sein.")
    for key in ("integrity_scan_paths", "clamav_scan_paths"):
        require(isinstance(config[key], list) and all(
            isinstance(path, str) and path.startswith("/") for path in config[key]
        ), f"{key} darf nur absolute Pfade enthalten.")
    return config


def command(args, *, timeout=10):
    executable = shutil.which(args[0])
    if not executable:
        return None, f"Programm fehlt: {args[0]}"
    try:
        result = subprocess.run(
            [executable, *args[1:]], text=True, capture_output=True,
            timeout=timeout, check=False, env={**os.environ, "LC_ALL": "C"},
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return None, str(error)
    if result.returncode:
        return result.stdout.strip(), result.stderr.strip() or f"Exit {result.returncode}"
    return result.stdout.strip(), None


def issue(issues, severity, check, message, observed=None):
    entry = {"severity": severity, "check": check, "message": message}
    if observed is not None:
        entry["observed"] = observed
    issues.append(entry)


def listener_bindings(value):
    bindings = {}
    for line in (value or "").splitlines():
        fields = line.split()
        if len(fields) < 5:
            continue
        endpoint = fields[-2]
        try:
            address = endpoint.rsplit(":", 1)[0].strip("[]")
            if address in ("127.0.0.1", "::1"):
                continue
            port = int(endpoint.rsplit(":", 1)[1])
            bindings.setdefault(port, set()).add(address)
        except (IndexError, ValueError):
            pass
    return bindings


def listener_ports(value):
    return set(listener_bindings(value))


def certificate_days(path):
    decoded = ssl._ssl._test_decode_cert(str(path))  # stdlib parser, no key access
    expires = datetime.strptime(decoded["notAfter"], "%b %d %H:%M:%S %Y %Z").replace(
        tzinfo=timezone.utc
    )
    return (expires - datetime.now(timezone.utc)).total_seconds() // 86400


def collect(config):
    issues = []
    report = {
        "schema_version": 1,
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "hostname": socket.gethostname(),
        "issues": issues,
    }
    ipv4, error = command(["sysctl", "-n", "net.ipv4.ip_forward"])
    ipv6, error6 = command(["sysctl", "-n", "net.ipv6.conf.all.forwarding"])
    report["forwarding"] = {"ipv4": ipv4, "ipv6": ipv6}
    if error or error6 or ipv4 != "0" or ipv6 != "0":
        issue(issues, "critical", "forwarding", "IP-Forwarding ist aktiv oder nicht prüfbar.", report["forwarding"])

    tables, table_error = command(["nft", "list", "tables"])
    report["nft_tables"] = (tables or "").splitlines()
    if table_error or "table inet sasd_ap" not in report["nft_tables"]:
        issue(issues, "critical", "firewall", "Die SASD-Firewalltabelle fehlt.", table_error)

    links, link_error = command(["ip", "-j", "link", "show"])
    try:
        link_data = json.loads(links) if links else []
    except json.JSONDecodeError:
        link_data = []
    names = {item.get("ifname"): item for item in link_data}
    report["interfaces"] = sorted(name for name in names if name)
    for name in (config["ap_interface"], config["uplink_interface"]):
        if name not in names:
            issue(issues, "critical", "interface", f"Schnittstelle fehlt: {name}", link_error)
    ap_link = names.get(config["ap_interface"], {})
    if ap_link.get("master"):
        issue(issues, "critical", "bridge", "Die WLAN-Schnittstelle gehört unerwartet zu einem Master.", ap_link.get("master"))

    for protocol, option, expected in (
        ("tcp", "-ltn", set(config["expected_tcp_ports"])),
        ("udp", "-lun", set(config["expected_udp_ports"])),
    ):
        sockets, sockets_error = command(["ss", "-H", option])
        bindings = listener_bindings(sockets)
        observed = set(bindings)
        report[f"{protocol}_listener_ports"] = sorted(observed)
        report[f"{protocol}_listener_bindings"] = {
            str(port): sorted(addresses) for port, addresses in sorted(bindings.items())
        }
        missing = expected - observed
        if sockets_error or missing:
            issue(issues, "critical", f"{protocol}_listeners",
                  f"Erwartete {protocol.upper()}-Ports fehlen.", sorted(missing))
        unexpected = observed - expected
        if unexpected:
            issue(issues, "warning", f"{protocol}_listeners",
                  f"Zusätzliche {protocol.upper()}-Ports lauschen.", sorted(unexpected))
        restricted_ports = expected if protocol == "tcp" else expected - {67}
        for port in restricted_ports:
            addresses = bindings.get(port, set())
            outside = addresses - {config["ap_address"]}
            if outside:
                issue(issues, "critical", f"{protocol}_binding",
                      f"Port {port}/{protocol} lauscht außerhalb der WLAN-Adresse.",
                      sorted(outside))

    unit_states = {}
    expected_units = list(EXPECTED_UNITS)
    if 53 in config["expected_tcp_ports"] or 8443 in config["expected_tcp_ports"]:
        expected_units.append("pihole-FTL.service")
    for unit in expected_units:
        state, state_error = command(["systemctl", "is-active", unit])
        unit_states[unit] = state or "unknown"
        if state_error or state != "active":
            issue(issues, "critical", "service", f"Unit ist nicht aktiv: {unit}", state)
    report["units"] = unit_states

    usage = shutil.disk_usage("/")
    percent = round(100 * usage.used / usage.total, 1)
    report["root_disk_used_percent"] = percent
    if percent >= config["disk_critical_percent"]:
        issue(issues, "critical", "disk", "Root-Dateisystem fast voll.", percent)
    elif percent >= config["disk_warning_percent"]:
        issue(issues, "warning", "disk", "Root-Dateisystem wird voll.", percent)

    thermal = Path("/sys/class/thermal/thermal_zone0/temp")
    if thermal.is_file():
        temperature = int(thermal.read_text().strip()) / 1000
        report["temperature_celsius"] = temperature
        if temperature >= config["temperature_warning_celsius"]:
            issue(issues, "warning", "temperature", "Systemtemperatur ist hoch.", temperature)

    cert = Path(config["certificate_file"])
    if cert.is_file():
        try:
            days = certificate_days(cert)
            report["certificate_days_remaining"] = days
            if days < 0:
                issue(issues, "critical", "certificate", "TLS-Zertifikat ist abgelaufen.", days)
            elif days < config["certificate_warning_days"]:
                issue(issues, "warning", "certificate", "TLS-Zertifikat läuft bald ab.", days)
        except (OSError, ValueError, ssl.SSLError) as error:
            issue(issues, "warning", "certificate", "TLS-Zertifikat ist nicht prüfbar.", str(error))
    else:
        issue(issues, "warning", "certificate", "Konfigurierte TLS-Datei fehlt.", str(cert))

    report["status"] = "critical" if any(x["severity"] == "critical" for x in issues) else (
        "warning" if issues else "ok"
    )
    network_checks = {"forwarding", "firewall", "interface", "bridge"}
    report["fail_closed_recommended"] = bool(
        config["fail_closed_on_network_drift"]
        and any(item["severity"] == "critical" and item["check"] in network_checks for item in issues)
    )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    config = validate_config(json.loads(args.config.read_text()))
    report = collect(config)
    payload = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload)
        os.chmod(args.output, 0o600)
    else:
        print(payload, end="")
    sys.exit(2 if report["status"] == "critical" else 1 if report["status"] == "warning" else 0)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"Fehler: {error}", file=sys.stderr)
        sys.exit(2)
