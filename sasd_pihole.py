#!/usr/bin/env python3
"""Integrate a native Pi-hole v6 installation with the SASD WLAN profile."""

import argparse
import fcntl
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import ssl
import stat
import subprocess
import sys
import time


STATE = Path("/etc/sasd-pihole")
PIHOLE_CONFIG = Path("/etc/pihole/pihole.toml")
AP_CONFIG = Path("/etc/sasd-ap")
DROPIN_DIR = Path("/etc/systemd/system/pihole-FTL.service.d")
DROPIN = DROPIN_DIR / "90-sasd-wlan.conf"
LOCK = Path("/run/sasd-pihole.lock")
FIELDS = {
    "ap_interface", "ap_address", "local_domain", "web_domain",
    "web_https_port", "upstream_dns", "local_records",
    "cname_records",
}
RECORD_FIELDS = {"address", "names"}
CNAME_FIELDS = {"alias", "target"}


def run(*args, capture=False, check=True):
    return subprocess.run(
        args, check=check, text=True, stdout=subprocess.PIPE if capture else None,
        env={**os.environ, "LC_ALL": "C"},
    )


def output(*args):
    return run(*args, capture=True).stdout.strip()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def valid_name(name, local_domain, *, fqdn=False):
    if not isinstance(name, str) or not name or len(name) > 253 or name != name.lower():
        return False
    labels = name.split(".")
    if fqdn and len(labels) < 2:
        return False
    if any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
           for label in labels):
        return False
    return "." not in name or name == local_domain or name.endswith(f".{local_domain}")


def validate_site(site):
    require(isinstance(site, dict) and site.keys() == FIELDS,
            "Die Pi-hole-Inventardatei muss genau die Felder des Beispiels enthalten.")
    require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,14}", site["ap_interface"]),
            "Ungültiger WLAN-Schnittstellenname.")
    ap = ipaddress.IPv4Interface(site["ap_address"])
    require(ap.ip.is_private and not ap.ip.is_loopback,
            "Die Pi-hole-Adresse muss eine private IPv4-Adresse sein.")
    local_domain = site["local_domain"]
    web_domain = site["web_domain"]
    require(valid_name(local_domain, local_domain, fqdn=True), "Ungültige lokale Domain.")
    require(valid_name(web_domain, local_domain, fqdn=True) and web_domain != local_domain,
            "Die Web-Domain muss innerhalb der lokalen Domain liegen.")
    require(type(site["web_https_port"]) is int and 1024 <= site["web_https_port"] <= 65535,
            "web_https_port muss eine Portnummer zwischen 1024 und 65535 sein.")

    upstreams = site["upstream_dns"]
    require(isinstance(upstreams, list) and 1 <= len(upstreams) <= 4,
            "Mindestens einen und höchstens vier Upstream-DNS-Server angeben.")
    for upstream in upstreams:
        address = ipaddress.ip_address(upstream)
        require(not address.is_unspecified and not address.is_loopback and address != ap.ip,
                "Upstream-DNS darf weder lokal noch die AP-Adresse sein.")

    records = site["local_records"]
    require(isinstance(records, list) and records, "Mindestens einen lokalen DNS-Eintrag angeben.")
    names = set()
    ap_names = set()
    for record in records:
        require(isinstance(record, dict) and record.keys() == RECORD_FIELDS,
                "Lokale DNS-Einträge benötigen address und names.")
        address = ipaddress.IPv4Address(record["address"])
        require(address.is_private and not address.is_loopback,
                "Lokale DNS-Einträge benötigen private IPv4-Adressen.")
        record_names = record["names"]
        require(isinstance(record_names, list) and record_names,
                "Jeder lokale DNS-Eintrag benötigt mindestens einen Namen.")
        for name in record_names:
            require(valid_name(name, local_domain), f"Ungültiger lokaler DNS-Name: {name}")
            require(name not in names, f"Doppelter lokaler DNS-Name: {name}")
            names.add(name)
        if address == ap.ip:
            ap_names.update(record_names)
    require(web_domain in ap_names,
            "Die Web-Domain muss in local_records auf die AP-Adresse zeigen.")

    aliases = set()
    cnames = site["cname_records"]
    require(isinstance(cnames, list), "cname_records muss eine Liste sein.")
    for record in cnames:
        require(isinstance(record, dict) and record.keys() == CNAME_FIELDS,
                "CNAME-Einträge benötigen alias und target.")
        alias = record["alias"]
        target = record["target"]
        require(valid_name(alias, local_domain, fqdn=True), f"Ungültiger CNAME-Alias: {alias}")
        require(valid_name(target, local_domain, fqdn=True) and target in names,
                f"CNAME-Ziel ist kein lokaler FQDN: {target}")
        require(alias not in names and alias not in aliases and alias != target,
                f"Doppelter oder zyklischer CNAME-Alias: {alias}")
        aliases.add(alias)
    return ap


def render_settings(site):
    ap = validate_site(site)
    ap_record = next(
        record for record in site["local_records"]
        if ipaddress.IPv4Address(record["address"]) == ap.ip
    )
    host_record = ",".join([*ap_record["names"], str(ap.ip)])
    hosts = [
        f'{record["address"]} {" ".join(record["names"])}'
        for record in site["local_records"]
        if ipaddress.IPv4Address(record["address"]) != ap.ip
    ]
    cnames = [f'{record["alias"]},{record["target"]}' for record in site["cname_records"]]
    return (
        ("dns.interface", site["ap_interface"]),
        ("dns.listeningMode", "BIND"),
        ("dns.upstreams", json.dumps(site["upstream_dns"])),
        ("dns.hostRecord", host_record),
        ("dns.hosts", json.dumps(hosts)),
        ("dns.cnameRecords", json.dumps(cnames)),
        ("dns.domain.name", site["local_domain"]),
        ("dns.domainNeeded", "true"),
        ("dns.expandHosts", "false"),
        ("dns.bogusPriv", "true"),
        ("dns.port", "53"),
        ("dhcp.active", "false"),
        ("webserver.domain", site["web_domain"]),
        ("webserver.acl", f"+127.0.0.1,+{ap.network}"),
        ("webserver.port", f'{ap.ip}:{site["web_https_port"]}s'),
    )


def render_dropin():
    return (
        "[Unit]\n"
        "BindsTo=sasd-wlan-address.service\n"
        "After=sasd-wlan-address.service\n"
    )


def fingerprint(site):
    return hashlib.sha256(json.dumps(site, sort_keys=True).encode()).hexdigest()


def active(unit):
    return run("systemctl", "is-active", "--quiet", unit, check=False).returncode == 0


def preflight(site):
    ap = validate_site(site)
    release = platform.freedesktop_os_release()
    require(release.get("ID") in ("debian", "raspbian"),
            "Diese Integration unterstützt Debian und Raspberry Pi OS.")
    require(Path("/proc/1/comm").read_text().strip() == "systemd", "systemd muss als PID 1 laufen.")
    require(shutil.which("pihole-FTL") and shutil.which("pihole"),
            "Pi-hole v6 zuerst mit dem offiziellen Installer installieren.")
    require(PIHOLE_CONFIG.is_file(), f"Pi-hole-Konfiguration fehlt: {PIHOLE_CONFIG}")
    version = subprocess.run(
        ["pihole", "version"], check=False, text=True, capture_output=True,
        env={**os.environ, "LC_ALL": "C"},
    )
    version_text = version.stdout + version.stderr
    require(version.returncode == 0 and re.search(r"\bv?6\.\d+", version_text),
            "Pi-hole Version 6 oder neuer erforderlich.")
    require(active("sasd-ap.target") and active("pihole-FTL.service"),
            "SASD-AP und pihole-FTL müssen aktiv sein.")
    addresses = json.loads(output("ip", "-j", "-4", "address", "show", "dev", site["ap_interface"]))
    require(any(item.get("local") == str(ap.ip)
                for link in addresses for item in link.get("addr_info", [])),
            "Die AP-Adresse ist nicht auf der WLAN-Schnittstelle aktiv.")
    dhcp = (AP_CONFIG / "dnsmasq.conf").read_text()
    firewall = (AP_CONFIG / "firewall.nft").read_text()
    require(f"dhcp-option=option:dns-server,{ap.ip}" in dhcp,
            "Zuerst das Pi-hole-fähige AP-Profil aktivieren.")
    require("udp dport 53 accept" in firewall and "tcp dport 53 accept" in firewall
            and f'tcp dport {site["web_https_port"]} accept' in firewall,
            "Die AP-Firewall enthält die erforderlichen Pi-hole-Freigaben nicht.")


def dns_query(server, name, expected):
    query_id = os.urandom(2)
    labels = b"".join(bytes([len(label)]) + label.encode("ascii") for label in name.split(".")) + b"\0"
    packet = query_id + b"\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00" + labels + b"\x00\x01\x00\x01"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(3)
        sock.sendto(packet, (server, 53))
        response = sock.recv(4096)
    require(response[:2] == query_id and response[3] & 0x0F == 0 and response[6:8] != b"\x00\x00",
            "Pi-hole beantwortet den lokalen DNS-Test nicht erfolgreich.")
    require(socket.inet_aton(expected) in response,
            "Die lokale DNS-Antwort enthält nicht die erwartete AP-Adresse.")


def verify(site):
    ap = validate_site(site)
    require(active("pihole-FTL.service"), "pihole-FTL ist nicht aktiv.")
    tcp = output("ss", "-H", "-ltn")
    udp = output("ss", "-H", "-lun")
    require(f"{ap.ip}:53" in tcp and f"{ap.ip}:53" in udp,
            "Pi-hole lauscht nicht per TCP und UDP auf der WLAN-Adresse.")
    require(f'{ap.ip}:{site["web_https_port"]}' in tcp,
            "Die Pi-hole-HTTPS-Oberfläche lauscht nicht auf der WLAN-Adresse.")
    dns_query(str(ap.ip), site["web_domain"], str(ap.ip))
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    with socket.create_connection((str(ap.ip), site["web_https_port"]), timeout=3) as raw:
        with context.wrap_socket(raw, server_hostname=site["web_domain"]) as secure:
            require(secure.getpeercert(binary_form=True), "Pi-hole liefert kein TLS-Zertifikat.")


def apply(site):
    marker = STATE / "managed.json"
    if marker.is_file():
        state = json.loads(marker.read_text())
        require(state.get("fingerprint") == fingerprint(site),
                "Pi-hole-Inventar wurde geändert. Zuerst kontrolliert zurückbauen.")
        require(DROPIN.read_text() == render_dropin(), "Der verwaltete systemd-Drop-in wurde geändert.")
        verify(site)
        print("Pi-hole ist mit diesem SASD-Inventar bereits aktiv.")
        return

    require(not STATE.exists() and not DROPIN.exists(), "SASD-Pi-hole-Pfade sind bereits belegt.")
    preflight(site)
    STATE.mkdir(mode=0o700)
    try:
        backup = STATE / "pihole.toml.before-sasd"
        metadata = PIHOLE_CONFIG.stat()
        shutil.copy2(PIHOLE_CONFIG, backup)
        marker.write_text(json.dumps({
            "config_metadata": {
                "gid": metadata.st_gid,
                "mode": stat.S_IMODE(metadata.st_mode),
                "uid": metadata.st_uid,
            },
            "fingerprint": fingerprint(site),
            "site": site,
        }, indent=2, sort_keys=True) + "\n")
        os.chmod(marker, 0o600)
        DROPIN_DIR.mkdir(parents=True, exist_ok=True)
        with DROPIN.open("x", encoding="utf-8") as stream:
            os.fchmod(stream.fileno(), 0o644)
            stream.write(render_dropin())
        run("systemctl", "daemon-reload")
        for key, value in render_settings(site):
            run("pihole-FTL", "--config", key, value)
        run("systemctl", "restart", "pihole-FTL.service")
        for _ in range(10):
            try:
                verify(site)
                break
            except (OSError, ValueError, subprocess.SubprocessError):
                time.sleep(1)
        else:
            verify(site)
    except (Exception, KeyboardInterrupt):
        print("Pi-hole-Konfiguration fehlgeschlagen. Rückbau wird versucht.", file=sys.stderr)
        try:
            restore(force=True)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            print(f"Rückbau an der Konsole prüfen: {error}", file=sys.stderr)
        raise
    print(f'Pi-hole aktiv: https://{site["web_domain"]}:{site["web_https_port"]}/admin/')


def restore(force=False):
    marker = STATE / "managed.json"
    if not marker.is_file():
        if force:
            DROPIN.unlink(missing_ok=True)
            run("systemctl", "daemon-reload")
            if STATE.is_dir():
                shutil.rmtree(STATE)
            return
        print("Keine verwaltete SASD-Pi-hole-Konfiguration gefunden.")
        return
    state = json.loads(marker.read_text())
    site = state["site"]
    ap = validate_site(site)
    dhcp = AP_CONFIG / "dnsmasq.conf"
    require(force or not dhcp.is_file()
            or f"dhcp-option=option:dns-server,{ap.ip}" not in dhcp.read_text(),
            "Zuerst das AP-Profil ohne Pi-hole-DNS aktivieren oder den AP zurückbauen.")
    backup = STATE / "pihole.toml.before-sasd"
    require(backup.is_file(), "Sicherung der ursprünglichen Pi-hole-Konfiguration fehlt.")
    run("systemctl", "stop", "pihole-FTL.service", check=False)
    temporary = PIHOLE_CONFIG.with_suffix(".toml.sasd-restore")
    shutil.copy2(backup, temporary)
    metadata = state["config_metadata"]
    os.chmod(temporary, metadata["mode"])
    os.chown(temporary, metadata["uid"], metadata["gid"])
    os.replace(temporary, PIHOLE_CONFIG)
    DROPIN.unlink(missing_ok=True)
    try:
        DROPIN_DIR.rmdir()
    except OSError:
        pass
    run("systemctl", "daemon-reload")
    run("systemctl", "start", "pihole-FTL.service")
    require(active("pihole-FTL.service"), "pihole-FTL startet mit der gesicherten Konfiguration nicht.")
    shutil.rmtree(STATE)
    print("SASD-Pi-hole-Konfiguration entfernt. Die Pi-hole-Installation bleibt erhalten.")


def status():
    return run("systemctl", "--no-pager", "--full", "status", "pihole-FTL.service",
               check=False).returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("validate", "check", "apply", "verify", "status", "rollback"))
    parser.add_argument("--site", type=Path)
    parser.add_argument("--console", action="store_true", help="Lokale Rückfallkonsole ist verfügbar")
    args = parser.parse_args()
    require(args.action in ("validate", "status") or os.geteuid() == 0,
            "Für diese Aktion sind root-Rechte auf dem Ziel nötig.")
    if args.action == "status":
        sys.exit(status())
    if args.action in ("apply", "rollback"):
        require(args.console and not (os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_TTY")),
                "Aktivierung und Rückbau an der lokalen Konsole mit --console ausführen.")
    site = None
    if args.action != "rollback":
        require(args.site, "--site angeben.")
        site = json.loads(args.site.read_text(encoding="utf-8"))
        validate_site(site)
        if args.action == "validate":
            print("Pi-hole-Inventar ist plausibel.")
            return
    with LOCK.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action == "check":
            preflight(site)
            print("Pi-hole und das SASD-AP-Profil sind für die Integration geprüft.")
        elif args.action == "apply":
            apply(site)
        elif args.action == "verify":
            verify(site)
            print("Pi-hole-DNS und HTTPS sind auf der WLAN-Adresse betriebsbereit.")
        else:
            restore()


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, json.JSONDecodeError,
            ssl.SSLError, subprocess.SubprocessError) as error:
        print(f"Fehler: {error}", file=sys.stderr)
        sys.exit(1)
