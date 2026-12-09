#!/usr/bin/env python3
"""Render and preflight the SASD hardening, audit, and monitoring layer."""

import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

import sasd_health


REQUIRED_PACKAGES = (
    "apparmor", "apparmor-utils", "auditd", "aide", "debsums", "debsecan",
    "debian-security-support", "needrestart",
)
OPTIONAL_PACKAGES = ("lynis", "rkhunter", "chkrootkit", "clamav", "clamav-freshclam")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def hardening_dropin(service):
    common = (
        "[Service]\n"
        "UMask=0077\n"
        "PrivateTmp=yes\n"
        "ProtectControlGroups=yes\n"
        "ProtectKernelLogs=yes\n"
        "ProtectKernelModules=yes\n"
        "ProtectKernelTunables=yes\n"
        "ProtectClock=yes\n"
        "LockPersonality=yes\n"
        "RestrictRealtime=yes\n"
        "SystemCallArchitectures=native\n"
    )
    # SSH deliberately receives a conservative profile: it must create sessions,
    # use PAM and change uid/gid. Tighter settings require a target-host regression test.
    if service == "sasd-sshd.service":
        return common + "ProtectSystem=full\nProtectHome=read-only\n"
    if service == "sasd-dhcp.service":
        return common + (
            "NoNewPrivileges=yes\nProtectSystem=strict\nProtectHome=yes\n"
            "ReadWritePaths=/var/lib/sasd-ap\nRestrictSUIDSGID=yes\n"
        )
    if service == "sasd-hostapd.service":
        return common + (
            "NoNewPrivileges=yes\nProtectSystem=strict\nProtectHome=yes\n"
            "RestrictSUIDSGID=yes\n"
        )
    return common + "NoNewPrivileges=yes\nProtectSystem=strict\nProtectHome=yes\n"


def render(config):
    sasd_health.validate_config(config)
    source_directory = Path(__file__).resolve().parent
    watched = "\n".join(
        f"-w {path} -p wa -k sasd_config" for path in config["integrity_scan_paths"]
    )
    files = {
        "security/security.json": json.dumps(config, indent=2, sort_keys=True) + "\n",
        "libexec/sasd-health": (source_directory / "sasd_health.py").read_text(),
        "libexec/sasd-integrity": (source_directory / "sasd_integrity.py").read_text(),
        "sysctl/90-sasd-security.conf": (
            "# Network host, not a router.\n"
            "net.ipv4.ip_forward = 0\n"
            "net.ipv6.conf.all.forwarding = 0\n"
            "net.ipv4.conf.all.accept_redirects = 0\n"
            "net.ipv4.conf.default.accept_redirects = 0\n"
            "net.ipv4.conf.all.send_redirects = 0\n"
            "net.ipv4.conf.default.send_redirects = 0\n"
            "net.ipv4.conf.all.accept_source_route = 0\n"
            "net.ipv4.conf.default.accept_source_route = 0\n"
            "net.ipv4.conf.all.log_martians = 1\n"
            "net.ipv4.tcp_syncookies = 1\n"
            "net.ipv6.conf.all.accept_redirects = 0\n"
            "net.ipv6.conf.default.accept_redirects = 0\n"
            "fs.protected_fifos = 2\nfs.protected_regular = 2\n"
            "fs.protected_hardlinks = 1\nfs.protected_symlinks = 1\n"
            "kernel.dmesg_restrict = 1\nkernel.kptr_restrict = 2\n"
            "kernel.yama.ptrace_scope = 1\n"
        ),
        "journald/90-sasd-security.conf": (
            "[Journal]\nStorage=persistent\nCompress=yes\nSeal=yes\n"
            "SystemMaxUse=512M\nSystemKeepFree=512M\nMaxRetentionSec=30day\n"
            "RateLimitIntervalSec=30s\nRateLimitBurst=10000\n"
        ),
        "audit/90-sasd.rules": (
            "## Generated SASD appliance audit policy; tune before making immutable.\n"
            "-w /etc/passwd -p wa -k identity\n"
            "-w /etc/group -p wa -k identity\n"
            "-w /etc/shadow -p wa -k identity\n"
            "-w /etc/sudoers -p wa -k privilege\n"
            "-w /etc/sudoers.d -p wa -k privilege\n"
            "-w /etc/audit -p wa -k audit_config\n"
            "-w /etc/ssh -p wa -k ssh_config\n"
            "-w /usr/bin/apt -p x -k package_change\n"
            "-w /usr/bin/dpkg -p x -k package_change\n"
            "-w /usr/sbin/nft -p x -k firewall_change\n"
            f"{watched}\n"
            "# Add -e 2 only after the rule set has been observed and approved.\n"
        ),
        "systemd/sasd-health.service": (
            "[Unit]\nDescription=SASD security and service health check\n"
            "After=sasd-ap.target\n\n[Service]\nType=oneshot\n"
            "ExecStart=/usr/local/libexec/sasd-health --config /etc/sasd-security/security.json "
            "--output /var/lib/sasd-security/health.json\n"
            "User=root\nUMask=0077\nNoNewPrivileges=yes\nPrivateTmp=yes\n"
            "ProtectSystem=strict\nProtectHome=yes\n"
            "ReadWritePaths=/var/lib/sasd-security\n"
        ),
        "systemd/sasd-health.timer": (
            "[Unit]\nDescription=Run SASD health check every minute\n\n[Timer]\n"
            "OnBootSec=2min\nOnUnitActiveSec=1min\nAccuracySec=15s\nPersistent=true\n"
            "Unit=sasd-health.service\n\n[Install]\nWantedBy=timers.target\n"
        ),
        "systemd/sasd-integrity.service": (
            "[Unit]\nDescription=SASD daily package and file integrity checks\n\n"
            "[Service]\nType=oneshot\nExecStart=/usr/local/libexec/sasd-integrity "
            "--config /etc/sasd-security/security.json "
            "--output /var/lib/sasd-security/integrity.json\n"
            "User=root\nUMask=0077\nNice=10\nIOSchedulingClass=idle\n"
            "ProtectSystem=strict\nProtectHome=yes\nPrivateTmp=yes\n"
            "ReadWritePaths=/var/lib/sasd-security -/var/log/aide -/var/lib/aide -/var/log/lynis\n"
        ),
        "systemd/sasd-integrity.timer": (
            "[Unit]\nDescription=Run SASD integrity checks daily\n\n[Timer]\n"
            "OnCalendar=daily\nRandomizedDelaySec=30min\nPersistent=true\n"
            "Unit=sasd-integrity.service\n\n[Install]\nWantedBy=timers.target\n"
        ),
    }
    for service in (
        "sasd-ap-firewall.service", "sasd-wlan-address.service",
        "sasd-hostapd.service", "sasd-dhcp.service", "sasd-sshd.service",
    ):
        files[f"systemd/drop-ins/{service}.d/90-sasd-hardening.conf"] = hardening_dropin(service)
    return files


def package_installed(name):
    result = subprocess.run(
        ["dpkg-query", "-W", "-f=${db:Status-Status}", name],
        text=True, capture_output=True, check=False,
        env={**os.environ, "LC_ALL": "C"},
    )
    return result.returncode == 0 and result.stdout == "installed"


def check_target(config):
    release = platform.freedesktop_os_release()
    require(release.get("ID") in ("debian", "raspbian"), "Debian oder Raspberry Pi OS erforderlich.")
    require(Path("/proc/1/comm").read_text().strip() == "systemd", "systemd muss PID 1 sein.")
    require(shutil.which("dpkg-query"), "dpkg-query fehlt.")
    missing = [name for name in REQUIRED_PACKAGES if not package_installed(name)]
    require(not missing, "Fehlende Sicherheitspakete: " + ", ".join(missing))
    sasd_health.validate_config(config)
    return [name for name in OPTIONAL_PACKAGES if package_installed(name)]


def write_files(files, output):
    require(not output.exists(), f"Ausgabeverzeichnis existiert bereits: {output}")
    for relative, body in files.items():
        target = output / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("validate", "check", "render"))
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    config = sasd_health.validate_config(json.loads(args.config.read_text()))
    if args.action == "validate":
        print("Sicherheitsinventar ist plausibel.")
    elif args.action == "check":
        optional = check_target(config)
        print("Zielsystem enthält die erforderlichen Sicherheitspakete.")
        print("Optionale Scanner installiert: " + (", ".join(optional) or "keine"))
    else:
        require(args.output_dir is not None, "Für render --output-dir angeben.")
        write_files(render(config), args.output_dir)
        print(f"Geprüfte Sicherheitskonfiguration erzeugt: {args.output_dir}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, json.JSONDecodeError, subprocess.SubprocessError) as error:
        print(f"Fehler: {error}", file=sys.stderr)
        sys.exit(1)
