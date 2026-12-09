#!/usr/bin/env python3
"""Collect a read-only, secret-free host inventory for Codex planning."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import subprocess
import sys
import tempfile


SERVICES = (
    "NetworkManager.service",
    "systemd-networkd.service",
    "dhcpcd.service",
    "ssh.service",
    "ssh.socket",
    "hostapd.service",
    "dnsmasq.service",
    "nftables.service",
    "ufw.service",
    "firewalld.service",
    "pihole-FTL.service",
    "sasd-ap.target",
    "sasd-hostapd.service",
    "sasd-dhcp.service",
    "sasd-sshd.service",
    "sasd-wlan-address.service",
    "sasd-ap-firewall.service",
)
COMMANDS = (
    "git", "python3", "ip", "iw", "rfkill", "ss", "sysctl", "systemctl",
    "nft", "nmcli", "networkctl", "hostapd", "dnsmasq", "sshd", "pihole",
    "pihole-FTL", "systemd-analyze", "aa-status", "auditctl", "aide",
    "debsums", "debsecan", "needrestart", "check-support-status", "lynis",
    "rkhunter", "chkrootkit", "clamscan", "restic", "rsyslogd",
)
PACKAGES = (
    "hostapd", "dnsmasq-base", "nftables", "openssh-server",
    "unattended-upgrades", "network-manager", "iw", "rfkill",
    "apparmor", "apparmor-utils", "auditd", "aide", "debsums", "debsecan",
    "debian-security-support", "needrestart", "lynis", "rkhunter",
    "chkrootkit", "clamav", "clamav-freshclam", "systemd-journal-remote",
    "rsyslog", "rsyslog-gnutls", "rsyslog-relp", "restic",
)


def run(args, errors, *, timeout=8, record_failure=True):
    executable = shutil.which(args[0])
    if not executable:
        return None
    try:
        result = subprocess.run(
            [executable, *args[1:]], check=False, capture_output=True, text=True,
            timeout=timeout, env={**os.environ, "LC_ALL": "C"},
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        errors.append({"command": args[0], "error": str(error)})
        return None
    if result.returncode != 0 and record_failure:
        message = result.stderr.strip().splitlines()
        errors.append({
            "command": " ".join(args),
            "exit_code": result.returncode,
            "error": message[-1] if message else "command failed",
        })
    return result.stdout.strip()


def run_json(args, errors):
    value = run(args, errors)
    if not value:
        return []
    try:
        return json.loads(value)
    except json.JSONDecodeError as error:
        errors.append({"command": " ".join(args), "error": f"invalid JSON: {error}"})
        return []


def read_text(paths):
    for path in paths:
        try:
            value = Path(path).read_bytes().replace(b"\0", b"").decode(errors="replace").strip()
            if value:
                return value
        except OSError:
            pass
    return None


def collect_interfaces(errors):
    result = []
    for link in run_json(["ip", "-j", "address", "show"], errors):
        addresses = []
        for address in link.get("addr_info", []):
            addresses.append({
                key: address[key]
                for key in ("family", "local", "prefixlen", "scope", "dynamic",
                            "deprecated", "tentative")
                if key in address
            })
        result.append({
            "ifname": link.get("ifname"),
            "link_type": link.get("link_type"),
            "mtu": link.get("mtu"),
            "operstate": link.get("operstate"),
            "master": link.get("master"),
            "addresses": addresses,
        })
    return result


def collect_routes(family, errors):
    routes = run_json(["ip", "-j", family, "route", "show", "table", "all"], errors)
    keys = ("dst", "gateway", "dev", "prefsrc", "src", "metric", "protocol", "scope", "type")
    return [{key: route[key] for key in keys if key in route} for route in routes]


def parse_iw_dev(value):
    devices = []
    phy = None
    current = None
    for line in (value or "").splitlines():
        stripped = line.strip()
        match = re.fullmatch(r"phy#(\d+)", stripped)
        if match:
            phy = f"phy{match.group(1)}"
            continue
        match = re.fullmatch(r"Interface (\S+)", stripped)
        if match:
            current = {"interface": match.group(1), "phy": phy}
            devices.append(current)
            continue
        if current and stripped.startswith("type "):
            current["type"] = stripped.removeprefix("type ")
        if current and stripped.startswith("channel "):
            current["channel"] = stripped.removeprefix("channel ")
    return devices


def collect_wireless(errors):
    devices = parse_iw_dev(run(["iw", "dev"], errors))
    phys = {}
    for phy in sorted({device["phy"] for device in devices if device.get("phy")}):
        info = run(["iw", "phy", phy, "info"], errors) or ""
        modes = []
        in_modes = False
        channels = []
        for line in info.splitlines():
            stripped = line.strip()
            if stripped == "Supported interface modes:":
                in_modes = True
                continue
            if in_modes and stripped.startswith("*"):
                modes.append(stripped.removeprefix("*").strip())
                continue
            if in_modes and stripped and not stripped.startswith("*"):
                in_modes = False
            channel = re.match(r"\* \d+ MHz \[(\d+)\](.*)", stripped)
            if channel and "disabled" not in channel.group(2):
                channels.append(int(channel.group(1)))
        phys[phy] = {
            "supported_interface_modes": modes,
            "enabled_channels": sorted(set(channels)),
            "ap_supported": "AP" in modes,
        }
    return {"devices": devices, "phys": phys}


def collect_services(errors):
    if not shutil.which("systemctl"):
        return {}
    services = {}
    for unit in SERVICES:
        load = run(
            ["systemctl", "show", "--property=LoadState", "--value", unit],
            errors,
            record_failure=False,
        )
        if load in (None, "", "not-found"):
            continue
        services[unit] = {
            "load": load,
            "active": run(
                ["systemctl", "is-active", unit], errors, record_failure=False,
            ),
            "enabled": run(
                ["systemctl", "is-enabled", unit], errors, record_failure=False,
            ),
        }
    return services


def collect_sockets(errors):
    value = run(["ss", "-H", "-lntu"], errors) or ""
    sockets = []
    for line in value.splitlines():
        fields = line.split()
        if len(fields) >= 5:
            sockets.append({"protocol": fields[0], "local": fields[4]})
    return sockets


def collect_packages(errors):
    if not shutil.which("dpkg-query"):
        return {}
    value = run([
        "dpkg-query", "-W", "-f=${binary:Package}\t${Version}\n", *PACKAGES,
    ], errors, record_failure=False) or ""
    packages = {}
    for line in value.splitlines():
        if "\t" in line:
            name, version = line.split("\t", 1)
            packages[name] = version
    return packages


def collect_repository(errors):
    if not shutil.which("git"):
        return None
    root = run(["git", "rev-parse", "--show-toplevel"], errors)
    if not root:
        return None
    status = run(["git", "status", "--porcelain"], errors)
    return {
        "root": root,
        "head": run(["git", "rev-parse", "HEAD"], errors),
        "branch": run(["git", "branch", "--show-current"], errors),
        "clean": status == "",
    }


def collect():
    errors = []
    try:
        os_release = platform.freedesktop_os_release()
    except OSError as error:
        os_release = {}
        errors.append({"file": "/etc/os-release", "error": str(error)})
    hostname = socket.gethostname()
    pid1 = read_text(("/proc/1/comm",))
    model = read_text((
        "/proc/device-tree/model",
        "/sys/devices/virtual/dmi/id/product_name",
    ))
    forwarding = {
        key: run(["sysctl", "-n", key], errors)
        for key in ("net.ipv4.ip_forward", "net.ipv6.conf.all.forwarding")
    }
    facts = {
        "schema_version": 1,
        "collected_at_utc": datetime.now(timezone.utc).isoformat(),
        "privacy": "No environment variables, credentials, keys, Wi-Fi passphrases or MAC addresses collected.",
        "host": {
            "hostname": hostname,
            "fqdn": socket.getfqdn(),
            "model": model,
            "machine": platform.machine(),
            "kernel": platform.release(),
            "pid1": pid1,
            "effective_uid": os.geteuid(),
            "os_release": {
                key: os_release.get(key)
                for key in ("ID", "VERSION_ID", "VERSION_CODENAME", "PRETTY_NAME")
            },
        },
        "commands": {command: shutil.which(command) is not None for command in COMMANDS},
        "packages": collect_packages(errors),
        "network": {
            "interfaces": collect_interfaces(errors),
            "routes_ipv4": collect_routes("-4", errors),
            "routes_ipv6": collect_routes("-6", errors),
            "wireless": collect_wireless(errors),
            "rfkill": run_json(["rfkill", "--json"], errors),
            "listening_sockets": collect_sockets(errors),
            "forwarding": forwarding,
            "nft_tables": (run(["nft", "list", "tables"], errors) or "").splitlines(),
        },
        "services": collect_services(errors),
        "repository": collect_repository(errors),
        "errors": errors,
    }
    facts["classification"] = {
        "systemd_host": pid1 == "systemd",
        "debian_family": os_release.get("ID") in ("debian", "raspbian"),
        "raspberry_pi": bool(model and "raspberry pi" in model.lower()),
        "expected_hostname": hostname in ("inf01", "inf01.kle.rnd.sasd.de"),
        "ap_capable_radio_found": any(
            phy["ap_supported"] for phy in facts["network"]["wireless"]["phys"].values()
        ),
    }
    return facts


def require(condition, message):
    if not condition:
        raise ValueError(message)


def write_json(data, path, force):
    serialized = json.dumps(data, indent=2, sort_keys=True) + "\n"
    if path is None:
        print(serialized, end="")
        return
    require(force or not path.exists(), f"Ausgabedatei existiert bereits: {path}")
    require(not path.is_symlink(), "Ausgabedatei darf kein symbolischer Link sein.")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=path.parent,
                prefix=f".{path.name}.", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(serialized)
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        if temporary and temporary.exists():
            temporary.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="JSON-Datei, empfohlen: local/host-facts.json")
    parser.add_argument("--force", action="store_true", help="Vorhandene Ausgabedatei atomar ersetzen")
    args = parser.parse_args()
    write_json(collect(), args.output, args.force)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"Fehler: {error}", file=sys.stderr)
        sys.exit(1)
