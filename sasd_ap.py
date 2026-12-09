#!/usr/bin/env python3
"""Configure the isolated WLAN on a dedicated Debian systemd host."""

import argparse
import fcntl
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import platform
import pwd
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time


CONFIG = Path("/etc/sasd-ap")
RUN = Path("/run")
UNITS = Path("/etc/systemd/system")
TARGET = "sasd-ap.target"
SERVICES = ("sasd-hostapd", "sasd-dhcp", "sasd-sshd", "sasd-wlan-address", "sasd-ap-firewall")
NM = Path("/etc/NetworkManager/conf.d/90-sasd-ap.conf")
APT = Path("/etc/apt/apt.conf.d/99-sasd-ap-updates")
REQUIRED_SITE_FIELDS = {
    "uplink_interface", "ap_interface", "country", "channel", "ssid",
    "ap_address", "dhcp_start", "dhcp_end", "admin_user", "ssh_jump_targets",
}
OPTIONAL_SITE_FIELDS = {"wlan_dns_server", "wlan_admin_https_port", "jump_user"}
REQUIRED = (
    "ip", "iw", "ss", "sysctl", "systemctl", "systemd-escape", "nft",
    "dnsmasq", "hostapd", "sshd", "unattended-upgrade",
)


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


def validate_site(site):
    require(isinstance(site, dict)
            and REQUIRED_SITE_FIELDS <= site.keys()
            and site.keys() <= REQUIRED_SITE_FIELDS | OPTIONAL_SITE_FIELDS,
            "Die Inventardatei enthält fehlende oder unbekannte Felder.")
    for key in REQUIRED_SITE_FIELDS - {"channel", "ssh_jump_targets"}:
        require(isinstance(site[key], str), f"{key} muss eine Zeichenkette sein.")
    for key in ("uplink_interface", "ap_interface"):
        require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,14}", site[key])
                and site[key] != "lo", f"Ungültiger Schnittstellenname für {key}.")
    require(site["uplink_interface"] != site["ap_interface"], "Zwei Schnittstellen erforderlich.")
    require(re.fullmatch(r"[A-Z]{2}", site["country"]) and site["country"] != "XX",
            "country muss dem tatsächlichen Betriebsland entsprechen, z. B. DE.")
    require(type(site["channel"]) is int and 1 <= site["channel"] <= 11,
            "Das Profil unterstützt die 2,4-GHz-Kanäle 1 bis 11.")
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,31}", site["ssid"])
            and site["ssid"] == site["ssid"].strip(), "SSID muss 1 bis 32 ASCII-Zeichen haben.")
    require(re.fullmatch(r"[a-z_][a-z0-9_-]{0,30}", site["admin_user"])
            and site["admin_user"] != "root", "Einen vorhandenen Nicht-root-Benutzer angeben.")

    ap = ipaddress.IPv4Interface(site["ap_address"])
    start = ipaddress.IPv4Address(site["dhcp_start"])
    end = ipaddress.IPv4Address(site["dhcp_end"])
    private_ranges = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    require(any(ap.network.subnet_of(ipaddress.IPv4Network(net)) for net in private_ranges),
            "Das AP-Subnetz muss im privaten IPv4-Bereich nach RFC 1918 liegen.")
    require(ap.network.network_address < ap.ip < ap.network.broadcast_address
            and ap.network.network_address < start <= end < ap.network.broadcast_address
            and not start <= ap.ip <= end, "DHCP-Bereich und AP-Adresse passen nicht zusammen.")
    targets = site["ssh_jump_targets"]
    require(isinstance(targets, list) and all(isinstance(item, str) for item in targets),
            "ssh_jump_targets muss eine Liste von IPv4-Adressen sein.")
    for target in targets:
        address = ipaddress.IPv4Address(target)
        require(address not in ap.network
                and any(address in ipaddress.IPv4Network(net) for net in private_ranges),
                "Sprungziele müssen private IPv4-Adressen außerhalb des AP-Netzes sein.")
    jump_user = site.get("jump_user")
    require(jump_user is None or (isinstance(jump_user, str)
            and re.fullmatch(r"[a-z_][a-z0-9_-]{0,30}", jump_user)
            and jump_user not in ("root", site["admin_user"])),
            "jump_user muss null oder ein separates Nicht-root-Konto sein.")
    require(bool(targets) == bool(jump_user),
            "Sprungziele und separates jump_user gemeinsam aktivieren oder deaktivieren.")
    dns_server = site.get("wlan_dns_server")
    web_port = site.get("wlan_admin_https_port")
    require(dns_server is None or isinstance(dns_server, str),
            "wlan_dns_server muss eine IPv4-Adresse oder null sein.")
    require(web_port is None or type(web_port) is int,
            "wlan_admin_https_port muss eine Portnummer oder null sein.")
    require((dns_server is None) == (web_port is None),
            "WLAN-DNS und HTTPS-Verwaltungsport gemeinsam aktivieren oder deaktivieren.")
    if dns_server is not None:
        require(ipaddress.IPv4Address(dns_server) == ap.ip,
                "Der lokale WLAN-DNS muss auf der AP-Adresse dieses Servers liegen.")
        require(1024 <= web_port <= 65535 and web_port not in (22,),
                "Der HTTPS-Verwaltungsport muss zwischen 1024 und 65535 liegen.")
    return ap


def read_passphrase(path):
    with path.open("rb") as stream:
        metadata = os.fstat(stream.fileno())
        require(stat.S_ISREG(metadata.st_mode) and metadata.st_uid in (0, os.getuid())
                and not metadata.st_mode & 0o077, "WLAN-Passwortdatei benötigt Modus 0600 oder 0400.")
        passphrase = stream.read(65).removesuffix(b"\n")
    require(20 <= len(passphrase) <= 63 and all(33 <= char <= 126 for char in passphrase),
            "WLAN-Passphrase muss 20 bis 63 druckbare ASCII-Zeichen ohne Leerzeichen haben.")
    return passphrase


def service(description, start, *, unit="", options="", service_type="exec"):
    return (
        f"[Unit]\nDescription={description}\nPartOf={TARGET}\n{unit}\n"
        f"[Service]\nType={service_type}\nExecStart={start}\n{options}"
    )


def render(site, passphrase):
    ap = validate_site(site)
    require(20 <= len(passphrase) <= 63 and all(33 <= char <= 126 for char in passphrase),
            "Ungültige WLAN-Passphrase.")
    iface = site["ap_interface"]
    uplink = site["uplink_interface"]
    device = output("systemd-escape", "--path", "--suffix=device",
                    f"/sys/subsystem/net/devices/{iface}")
    psk = hashlib.pbkdf2_hmac("sha1", passphrase, site["ssid"].encode("ascii"), 4096, 32).hex()
    targets = site["ssh_jump_targets"]
    dns_server = site.get("wlan_dns_server")
    web_port = site.get("wlan_admin_https_port")
    dns_firewall = ""
    dns_dhcp = "dhcp-option=option:dns-server"
    if dns_server is not None:
        dns_firewall = (
            f'        iifname "{iface}" ip saddr {ap.network} ip daddr {ap.ip} '
            'udp dport 53 accept\n'
            f'        iifname "{iface}" ip saddr {ap.network} ip daddr {ap.ip} '
            'tcp dport 53 accept\n'
            f'        iifname "{iface}" ip saddr {ap.network} ip daddr {ap.ip} '
            f'tcp dport {web_port} tcp flags syn ct state new limit rate 20/minute burst 10 packets accept\n'
        )
        dns_dhcp = f"dhcp-option=option:dns-server,{dns_server}"
    allow_users = site["admin_user"]
    jump_match = ""
    if targets:
        allow_users += f" {site['jump_user']}"
        jump_match = (
            f"\nMatch User {site['jump_user']}\n"
            "    AllowTcpForwarding local\n"
            "    PermitOpen " + " ".join(f"{address}:22" for address in targets) + "\n"
            "    PermitTTY no\n"
            "    ForceCommand /bin/false\n"
        )
    firewall = f"""# Replace only this project's table in one transaction on reload.
add table inet sasd_ap
delete table inet sasd_ap
table inet sasd_ap {{
    chain input {{
        type filter hook input priority filter; policy drop;
        iifname "lo" accept
        ct state invalid drop
        ct state {{ established, related }} accept
        iifname "{iface}" udp sport 68 udp dport 67 accept
        iifname "{iface}" ip saddr {ap.network} ip daddr {ap.ip} tcp dport 22 tcp flags syn ct state new limit rate 6/minute burst 4 packets accept
{dns_firewall}        iifname "{iface}" ip saddr {ap.network} ip daddr {ap.ip} icmp type echo-request limit rate 5/second burst 10 packets accept
        iifname "{iface}" limit rate 5/minute burst 10 packets log prefix "sasd-ap-wlan-drop: " level warning drop
        iifname "{iface}" drop
        iifname "{uplink}" udp sport 67 udp dport 68 accept
        iifname "{uplink}" udp sport 547 udp dport 546 accept
        iifname "{uplink}" meta l4proto ipv6-icmp accept
        limit rate 5/minute burst 10 packets log prefix "sasd-ap-input-drop: " level warning
    }}
    chain forward {{
        type filter hook forward priority filter; policy drop;
    }}
}}
"""
    files = {
        CONFIG / "firewall.nft": firewall,
        CONFIG / "hostapd.conf": f"""interface={iface}
driver=nl80211
ssid={site["ssid"]}
country_code={site["country"]}
ieee80211d=1
hw_mode=g
channel={site["channel"]}
wmm_enabled=1
ap_isolate=1
auth_algs=1
wpa=2
wpa_key_mgmt=WPA-PSK
rsn_pairwise=CCMP
ieee80211w=1
wpa_psk={psk}
""",
        CONFIG / "dnsmasq.conf": f"""port=0
interface={iface}
bind-interfaces
dhcp-authoritative
dhcp-range={site["dhcp_start"]},{site["dhcp_end"]},{ap.netmask},12h
dhcp-option=option:router
{dns_dhcp}
dhcp-leasefile=/var/lib/sasd-ap/dnsmasq.leases
""",
        CONFIG / "sshd.conf": f"""AddressFamily inet
ListenAddress {ap.ip}:22
PermitRootLogin no
PubkeyAuthentication yes
AuthenticationMethods publickey
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitEmptyPasswords no
UsePAM yes
AuthorizedKeysFile .ssh/authorized_keys
AllowUsers {allow_users}
AllowTcpForwarding no
PermitOpen none
AllowStreamLocalForwarding no
AllowAgentForwarding no
X11Forwarding no
PermitTunnel no
GatewayPorts no
PermitUserEnvironment no
MaxAuthTries 3
LoginGraceTime 20
MaxStartups 3:30:10
Subsystem sftp internal-sftp
{jump_match}
""",
        NM: f"[device-sasd-ap]\nmatch-device=interface-name:{iface}\nmanaged=0\n",
        APT: (
            'APT::Periodic::Update-Package-Lists "1";\n'
            'APT::Periodic::Unattended-Upgrade "1";\n'
            'Unattended-Upgrade::Automatic-Reboot "false";\n'
        ),
        UNITS / TARGET: (
            "[Unit]\nDescription=SASD isolated WLAN access point\n"
            f"BindsTo={' '.join(name + '.service' for name in SERVICES)}\n"
            "\n[Install]\nWantedBy=multi-user.target\n"
        ),
        UNITS / "sasd-ap-firewall.service": service(
            "SASD WLAN firewall", f"/usr/sbin/nft -f {CONFIG}/firewall.nft",
            unit="Wants=network-pre.target\nBefore=network-pre.target\n",
            options=f"ExecReload=/usr/sbin/nft -f {CONFIG}/firewall.nft\nRemainAfterExit=yes\n",
            service_type="oneshot",
        ),
        UNITS / "sasd-wlan-address.service": service(
            "Assign SASD WLAN address", f"/usr/sbin/ip -4 address add {ap} dev {iface}",
            unit=(f"BindsTo={device} sasd-ap-firewall.service\n"
                  f"After={device} sasd-ap-firewall.service NetworkManager.service\n"
                  "JobTimeoutSec=45s\n"),
            options=(f"ExecStartPre=/usr/sbin/ip link set dev {iface} up\n"
                     f"ExecStop=-/usr/sbin/ip -4 address del {ap} dev {iface}\n"
                     "RemainAfterExit=yes\n"),
            service_type="oneshot",
        ),
        UNITS / "sasd-hostapd.service": service(
            "SASD WLAN access point", f"/usr/sbin/hostapd {CONFIG}/hostapd.conf",
            unit="BindsTo=sasd-wlan-address.service\nAfter=sasd-wlan-address.service\n",
        ),
        UNITS / "sasd-dhcp.service": service(
            "SASD WLAN DHCP", f"/usr/sbin/dnsmasq --keep-in-foreground --conf-file={CONFIG}/dnsmasq.conf",
            unit="BindsTo=sasd-hostapd.service\nAfter=sasd-hostapd.service\n",
            options="StateDirectory=sasd-ap\n",
        ),
        UNITS / "sasd-sshd.service": service(
            "SASD WLAN OpenSSH", f"/usr/sbin/sshd -D -e -f {CONFIG}/sshd.conf",
            unit="BindsTo=sasd-hostapd.service\nAfter=sasd-hostapd.service\n",
            options=("RuntimeDirectory=sshd\nRuntimeDirectoryMode=0755\n"
                     f"ExecStartPre=/usr/sbin/sshd -t -f {CONFIG}/sshd.conf\n"),
        ),
    }
    return files


def fingerprint(files):
    return hashlib.sha256(json.dumps(
        {str(path): body for path, body in files.items()}, sort_keys=True,
    ).encode()).hexdigest()


def active(unit):
    return run("systemctl", "is-active", "--quiet", unit, check=False).returncode == 0


def nm_unmanaged(iface):
    state = output("nmcli", "-g", "GENERAL.STATE", "device", "show", iface)
    return state.startswith("10 ")


def check_ssh_account(username, *, interactive):
    account = pwd.getpwnam(username)
    require(account.pw_uid != 0, "SSH-Konto darf nicht root sein.")
    disabled_shells = ("/bin/false", "/usr/sbin/nologin")
    if interactive:
        require(account.pw_shell not in disabled_shells,
                "Administrationskonto benötigt eine Login-Shell.")
    else:
        require(account.pw_shell in disabled_shells,
                "Sprungkonto benötigt /bin/false oder /usr/sbin/nologin als Shell.")
    keys = Path(account.pw_dir) / ".ssh/authorized_keys"
    require(keys.is_file() and keys.stat().st_size > 0,
            f"Öffentlichen SSH-Schlüssel für {username} in authorized_keys hinterlegen.")
    for path in (keys, keys.parent, keys.parent.parent):
        metadata = path.stat()
        require(metadata.st_uid in (0, account.pw_uid) and not metadata.st_mode & 0o022,
                f"Eigentümer oder Schreibrechte für SSH korrigieren: {path}")


def preflight(site):
    ap = validate_site(site)
    release = platform.freedesktop_os_release()
    require(release.get("ID") in ("debian", "raspbian")
            and release.get("VERSION_CODENAME") in ("bookworm", "trixie"),
            "Unterstützt werden Debian 12/13 und passende Raspberry-Pi-OS-Lite-Basen.")
    require(Path("/proc/1/comm").read_text().strip() == "systemd", "systemd muss als PID 1 laufen.")
    for binary in REQUIRED:
        require(shutil.which(binary), f"Fehlendes Zielsystemprogramm: {binary}")
    for path in ("/usr/sbin/ip", "/usr/sbin/nft", "/usr/sbin/hostapd",
                 "/usr/sbin/dnsmasq", "/usr/sbin/sshd"):
        require(Path(path).is_file(), f"Programm für systemd-Unit fehlt: {path}")

    iface = site["ap_interface"]
    uplink = site["uplink_interface"]
    links = {item["ifname"]: item for item in json.loads(output("ip", "-j", "link", "show"))}
    require(iface in links and uplink in links, "Schnittstellennamen am Pi prüfen.")
    require(links[uplink].get("link_type") == "ether"
            and not (Path("/sys/class/net") / uplink / "phy80211").exists(),
            "Für den Uplink eine kabelgebundene Ethernet-Schnittstelle angeben.")
    require("master" not in links[iface], "WLAN-Schnittstelle ist bereits einer Bridge zugeordnet.")
    require("wiphy" in (info := output("iw", "dev", iface, "info")), "WLAN-Gerät fehlt.")
    require("Not connected." in output("iw", "dev", iface, "link"),
            "WLAN ist verbunden. Zuerst über die Konsole trennen.")
    phy = re.search(r"^\s*wiphy (\d+)\s*$", info, re.MULTILINE)
    require(phy is not None, "WLAN-PHY konnte nicht ermittelt werden.")
    for rfkill in Path("/sys/class/rfkill").glob("rfkill*"):
        if (rfkill / "name").read_text().strip() == f"phy{phy[1]}":
            require(all((rfkill / flag).read_text().strip() == "0" for flag in ("hard", "soft")),
                    "Das WLAN ist per rfkill gesperrt. Sperre an der Konsole prüfen.")
    capabilities = output("iw", "phy", f"phy{phy[1]}", "info")
    require(re.search(r"^\s*\* AP\s*$", capabilities, re.MULTILINE),
            "Der WLAN-Treiber meldet keinen AP-Modus.")
    channel = re.search(rf"^\s*\* \d+ MHz \[{site['channel']}\].*$", capabilities, re.MULTILINE)
    require(channel is not None and "(disabled)" not in channel[0],
            "Der WLAN-Treiber bietet den gewählten Kanal nicht an. Funkland prüfen.")
    require(not json.loads(output("ip", "-j", "-4", "address", "show", "dev", iface))[0]["addr_info"],
            "WLAN-Schnittstelle hat bereits eine IPv4-Adresse.")
    routes = json.loads(output("ip", "-j", "-4", "route", "show", "table", "all"))
    for route in routes:
        destination = route.get("dst", "default")
        if destination != "default":
            require(not ap.network.overlaps(ipaddress.IPv4Network(destination, strict=False)),
                    f"AP-Subnetz überschneidet sich mit der vorhandenen Route {destination}.")
    for destination in site["ssh_jump_targets"]:
        route = json.loads(output("ip", "-j", "-4", "route", "get", destination))[0]
        require(route.get("dev") == uplink, f"Sprungziel {destination} liegt nicht am Ethernet-Uplink.")
    require(output("sysctl", "-n", "net.ipv4.ip_forward") == "0"
            and output("sysctl", "-n", "net.ipv6.conf.all.forwarding") == "0",
            "Das Profil benötigt ausgeschaltetes IPv4- und IPv6-Forwarding.")
    require(not output("nft", "list", "tables"),
            "Bestehende nftables-Regeln erkannt. Das Profil benötigt einen dedizierten Host.")
    for unit in ("ssh.service", "ssh.socket", "hostapd.service", "dnsmasq.service",
                 "nftables.service", "ufw.service", "firewalld.service",
                 "netfilter-persistent.service", "dhcpcd.service",
                 f"wpa_supplicant@{iface}.service", f"wpa_supplicant-nl80211@{iface}.service"):
        enabled = run("systemctl", "is-enabled", unit, capture=True, check=False)
        require(not active(unit) and enabled.stdout.strip() not in ("enabled", "enabled-runtime"),
                f"Konkurrierende Unit zuerst an der Konsole prüfen: {unit}")
    require(not output("ss", "-H", "-ltn", "sport = :22"),
            "Ein anderer Prozess lauscht bereits auf TCP-Port 22.")
    require(not output("ss", "-H", "-lun", "sport = :67"),
            "Ein anderer Prozess lauscht bereits auf UDP-Port 67.")
    if active("systemd-networkd.service"):
        state = output("networkctl", "--no-pager", "status", iface)
        require(re.search(r"Network File:\s+n/a", state),
                "WLAN wird durch systemd-networkd konfiguriert. Zuerst dort ausnehmen.")
    if shutil.which("ifquery"):
        require(iface not in output("ifquery", "--list").split(),
                "WLAN ist in ifupdown konfiguriert. Zuerst dort ausnehmen.")
    check_ssh_account(site["admin_user"], interactive=True)
    if site.get("jump_user"):
        check_ssh_account(site["jump_user"], interactive=False)
    require(Path("/etc/ssh/ssh_host_ed25519_key").is_file()
            or Path("/etc/ssh/ssh_host_rsa_key").is_file(), "SSH-Hostschlüssel fehlen (ssh-keygen -A).")
    for tool in ("iptables-legacy-save", "ip6tables-legacy-save"):
        if shutil.which(tool):
            rules = output(tool)
            require(not any(line.startswith("-A ") or
                            (line.startswith(":") and line.split()[1] == "DROP")
                            for line in rules.splitlines()),
                    "Bestehende iptables-legacy-Regeln erkannt.")


def reload_nm():
    if active("NetworkManager.service"):
        run("nmcli", "general", "reload", "conf")


def owned_paths():
    return [NM, APT, UNITS / TARGET, *(UNITS / f"{name}.service" for name in SERVICES)]


def rollback():
    if not CONFIG.is_dir():
        print("Kein SASD-AP installiert.")
        return
    require((CONFIG / "managed").is_file(), f"{CONFIG} ist keinem SASD-Lauf zugeordnet.")
    units = [TARGET, *(f"{name}.service" for name in SERVICES)]
    loaded = [unit for unit in units
              if run("systemctl", "show", "-p", "LoadState", "--value", unit,
                     capture=True, check=False).stdout.strip() == "loaded"]
    if loaded:
        run("systemctl", "stop", *loaded)
    if run("systemctl", "is-enabled", "--quiet", TARGET, check=False).returncode == 0:
        run("systemctl", "disable", TARGET)
    for path in owned_paths():
        path.unlink(missing_ok=True)
    run("systemctl", "daemon-reload")
    reload_nm()
    if "table inet sasd_ap" in output("nft", "list", "tables").splitlines():
        run("nft", "delete", "table", "inet", "sasd_ap")
    shutil.rmtree(CONFIG)
    print("SASD-AP entfernt. Installierte Debian-Pakete und DHCP-Leasedatei bleiben erhalten.")


def verify_config(files):
    # Stage only files checked independently of the real WLAN interface.
    with tempfile.TemporaryDirectory(prefix="sasd-ap-") as directory:
        for name, command in (("firewall.nft", ["nft", "-c", "-f"]),
                              ("dnsmasq.conf", ["dnsmasq", "--test", "--conf-file"])):
            temp = Path(directory) / name
            temp.write_text(files[CONFIG / name])
            run(*command, str(temp))


def verify_services(site):
    for _ in range(10):
        if all(active(f"{name}.service") for name in SERVICES):
            if not (output("ss", "-H", "-ltn", "sport = :22")
                    and output("ss", "-H", "-lun", "sport = :67")):
                time.sleep(1)
                continue
            wlan = output("iw", "dev", site["ap_interface"], "info").splitlines()
            if any(line.strip() == "type AP" for line in wlan) and any(
                    line.strip() == f"ssid {site['ssid']}" for line in wlan):
                return
        time.sleep(1)
    raise ValueError("Access Point oder abhängiger Dienst wurde nicht betriebsbereit.")


def apply(site, files):
    marker = CONFIG / "managed"
    if marker.is_file():
        require(marker.read_text() == fingerprint(files)
                and all(path.is_file() and path.read_text() == body for path, body in files.items()),
                "Inventar oder installierte Dateien wurden geändert. Erst kontrolliert zurückbauen.")
        require(active(TARGET), "Installation ist unvollständig oder inaktiv. Status prüfen und zurückbauen.")
        verify_services(site)
        print("SASD-AP ist mit diesem Inventar bereits aktiv.")
        return

    for path in [CONFIG, *owned_paths()]:
        require(not path.exists() and not path.is_symlink(), f"Pfad ist bereits belegt: {path}")
    preflight(site)
    verify_config(files)

    # Mark ownership before the first system change so interrupted runs can be rolled back.
    CONFIG.mkdir(mode=0o700)
    try:
        marker.write_text(fingerprint(files))
        for path, body in files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("x", encoding="utf-8") as stream:
                os.fchmod(stream.fileno(), 0o600 if path.parent == CONFIG else 0o644)
                stream.write(body)
        reload_nm()
        if active("NetworkManager.service"):
            for _ in range(10):
                if nm_unmanaged(site["ap_interface"]):
                    break
                time.sleep(1)
            else:
                raise ValueError("NetworkManager hat das WLAN-Gerät nicht freigegeben.")
        run("systemctl", "daemon-reload")
        run("systemctl", "start", TARGET)
        verify_services(site)
        run("systemctl", "enable", TARGET)
    except (Exception, KeyboardInterrupt):
        print("Aktivierung fehlgeschlagen. Rückbau wird versucht.", file=sys.stderr)
        try:
            rollback()
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            print(f"Rückbau an der Konsole prüfen: {error}", file=sys.stderr)
        raise
    print(f"SASD-AP aktiv. SSH: {site['admin_user']}@{site['ap_address'].split('/')[0]}")


def status():
    result = run("systemctl", "--no-pager", "--full", "status", TARGET,
                 *(f"{name}.service" for name in SERVICES), check=False)
    return result.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("validate", "check", "apply", "status", "rollback"))
    parser.add_argument("--site", type=Path)
    parser.add_argument("--passphrase-file", type=Path)
    parser.add_argument("--console", action="store_true", help="Lokale Rückfallkonsole ist verfügbar")
    args = parser.parse_args()
    require(args.action in ("validate", "status") or os.geteuid() == 0,
            "Für diese Aktion sind root-Rechte auf dem Ziel nötig.")
    if args.action == "status":
        sys.exit(status())
    if args.action in ("apply", "rollback"):
        require(args.console and not (os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_TTY")),
                "Aktivierung und Rückbau an der lokalen Konsole mit --console ausführen.")
    if args.action != "rollback":
        require(args.site and args.passphrase_file, "--site und --passphrase-file angeben.")
        site = json.loads(args.site.read_text(encoding="utf-8"))
        files = render(site, read_passphrase(args.passphrase_file))
        if args.action == "validate":
            print("Inventar und generierte Konfiguration sind plausibel.")
            return
    with (RUN / "sasd-ap.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action == "check":
            preflight(site)
            verify_config(files)
            print("Zielsystem und Konfiguration sind für die Erstaktivierung geprüft.")
        elif args.action == "apply":
            apply(site, files)
        else:
            rollback()


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(f"Fehler: {error}", file=sys.stderr)
        sys.exit(1)
