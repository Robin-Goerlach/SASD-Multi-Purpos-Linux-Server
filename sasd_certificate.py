#!/usr/bin/env python3
"""Validate and atomically deploy an externally issued Pi-hole PEM bundle."""

import argparse
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import pwd
import shutil
import ssl
import subprocess
import sys
import tempfile


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run(*args):
    result = subprocess.run(args, text=True, capture_output=True, check=False)
    require(result.returncode == 0, result.stderr.strip() or f"Fehler bei {args[0]}")
    return result.stdout


def public_key_digest(bundle, *, private=False):
    if private:
        value = run("openssl", "pkey", "-in", str(bundle), "-pubout")
    else:
        value = run("openssl", "x509", "-in", str(bundle), "-pubkey", "-noout")
    return hashlib.sha256(value.encode()).hexdigest()


def validate(bundle, domain, warning_days):
    require(bundle.is_file() and not bundle.is_symlink(), "PEM-Bundle fehlt oder ist ein Symlink.")
    require(shutil.which("openssl"), "openssl fehlt.")
    decoded = ssl._ssl._test_decode_cert(str(bundle))
    run("openssl", "x509", "-in", str(bundle), "-noout", "-checkhost", domain)
    expires = datetime.strptime(decoded["notAfter"], "%b %d %H:%M:%S %Y %Z").replace(
        tzinfo=timezone.utc
    )
    days = int((expires - datetime.now(timezone.utc)).total_seconds() // 86400)
    require(days >= warning_days, f"Zertifikat ist nur noch {days} Tage gültig.")
    require(public_key_digest(bundle) == public_key_digest(bundle, private=True),
            "Zertifikat und privater Schlüssel passen nicht zusammen.")
    return days


def deploy(bundle, target, owner, unit):
    account = pwd.getpwnam(owner)
    target.parent.mkdir(parents=True, exist_ok=True)
    backup = target.with_suffix(target.suffix + ".previous")
    had_target = target.exists()
    if had_target:
        require(not backup.exists(), f"Vorherige Sicherung existiert bereits: {backup}")
        shutil.copy2(target, backup)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(bundle.read_bytes())
    try:
        os.chown(temporary, 0, account.pw_gid)
        os.chmod(temporary, 0o640)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    result = subprocess.run(["systemctl", "reload-or-restart", unit], check=False)
    if result.returncode != 0:
        if had_target:
            os.replace(backup, target)
            subprocess.run(["systemctl", "restart", unit], check=False)
        else:
            target.unlink(missing_ok=True)
        raise ValueError(f"Unit konnte nicht neu geladen werden; Zertifikat zurückgebaut: {unit}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "deploy"))
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--domain", required=True)
    parser.add_argument("--warning-days", type=int, default=30)
    parser.add_argument("--target", type=Path, default=Path("/etc/pihole/tls.pem"))
    parser.add_argument("--owner", default="pihole")
    parser.add_argument("--reload-unit", default="pihole-FTL.service")
    parser.add_argument("--console", action="store_true")
    args = parser.parse_args()
    require(args.warning_days > 0, "--warning-days muss positiv sein.")
    days = validate(args.source, args.domain, args.warning_days)
    if args.action == "deploy":
        require(os.geteuid() == 0, "Deployment benötigt root-Rechte.")
        require(args.console and not (os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_TTY")),
                "Zertifikat an der lokalen Konsole mit --console ausrollen.")
        deploy(args.source, args.target, args.owner, args.reload_unit)
        print(f"Zertifikat atomar ausgerollt; noch {days} Tage gültig.")
    else:
        print(f"Zertifikat, Name und privater Schlüssel passen; noch {days} Tage gültig.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, ssl.CertificateError, ssl.SSLError) as error:
        print(f"Fehler: {error}", file=sys.stderr)
        sys.exit(1)
