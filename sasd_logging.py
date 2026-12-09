#!/usr/bin/env python3
"""Validate and render central logging profiles without installing secrets."""

import argparse
import ipaddress
import json
from pathlib import Path
import re
import sys


FIELDS = {
    "mode", "server_host", "server_port", "client_certificate", "client_key",
    "trusted_ca", "rsyslog_protocol", "queue_max_disk_space",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate(config):
    require(isinstance(config, dict) and config.keys() == FIELDS,
            "Das Logging-Inventar muss genau die Felder des Beispiels enthalten.")
    require(config["mode"] in ("journal-upload", "rsyslog"),
            "mode muss journal-upload oder rsyslog sein.")
    host = config["server_host"]
    try:
        ipaddress.ip_address(host)
    except ValueError:
        require(isinstance(host, str) and len(host) <= 253 and all(
            re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label)
            for label in host.split(".")
        ), "Ungültiger Logserver-Name.")
    require(type(config["server_port"]) is int and 1 <= config["server_port"] <= 65535,
            "Ungültiger Logserver-Port.")
    for key in ("client_certificate", "client_key", "trusted_ca"):
        require(isinstance(config[key], str) and config[key].startswith("/")
                and "\n" not in config[key], f"{key} muss ein absoluter Pfad sein.")
    require(config["rsyslog_protocol"] in ("tls", "relp"),
            "rsyslog_protocol muss tls oder relp sein.")
    require(re.fullmatch(r"[1-9][0-9]*(?:k|m|g)", config["queue_max_disk_space"]),
            "queue_max_disk_space benötigt eine Größe wie 256m.")
    return config


def render(config):
    validate(config)
    if config["mode"] == "journal-upload":
        return {
            "journal-upload.conf": (
                "[Upload]\n"
                f"URL=https://{config['server_host']}:{config['server_port']}\n"
                f"ServerKeyFile={config['client_key']}\n"
                f"ServerCertificateFile={config['client_certificate']}\n"
                f"TrustedCertificateFile={config['trusted_ca']}\n"
            ),
            "journald.conf": (
                "[Journal]\nStorage=persistent\nSystemMaxUse=512M\n"
                "SystemKeepFree=512M\nMaxRetentionSec=30day\n"
                "RateLimitIntervalSec=30s\nRateLimitBurst=10000\n"
            ),
        }
    if config["rsyslog_protocol"] == "relp":
        action = (
            'type="omrelp"\n'
            f'    target="{config["server_host"]}" port="{config["server_port"]}"\n'
            '    tls="on" tls.authMode="name"\n'
            f'    tls.permittedPeer="{config["server_host"]}"\n'
            f'    tls.caCert="{config["trusted_ca"]}"\n'
            f'    tls.myCert="{config["client_certificate"]}"\n'
            f'    tls.myPrivKey="{config["client_key"]}"\n'
        )
        module = 'module(load="omrelp")\n'
    else:
        action = (
            'type="omfwd"\n'
            f'    target="{config["server_host"]}" port="{config["server_port"]}" protocol="tcp"\n'
            '    StreamDriver="gtls" StreamDriverMode="1"\n'
            '    StreamDriverAuthMode="x509/name"\n'
            f'    StreamDriverPermittedPeers="{config["server_host"]}"\n'
        )
        module = ""
    return {
        "60-sasd-remote.conf": (
            "# Validate with: rsyslogd -N1\n"
            + module
            + f'global(DefaultNetstreamDriverCAFile="{config["trusted_ca"]}"\n'
            f'       DefaultNetstreamDriverCertFile="{config["client_certificate"]}"\n'
            f'       DefaultNetstreamDriverKeyFile="{config["client_key"]}")\n\n'
            "action(\n    " + action
            + '    queue.type="LinkedList" queue.filename="sasd-forward"\n'
            f'    queue.maxDiskSpace="{config["queue_max_disk_space"]}"\n'
            '    queue.saveOnShutdown="on" action.resumeRetryCount="-1"\n)\n'
        )
    }


def write_rendered(files, directory):
    directory.mkdir(parents=True, exist_ok=True)
    for name, body in files.items():
        target = directory / name
        require(not target.exists(), f"Ausgabedatei existiert bereits: {target}")
        target.write_text(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("validate", "render"))
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    config = validate(json.loads(args.config.read_text()))
    if args.action == "validate":
        print("Logging-Inventar ist plausibel; Zertifikatsdateien wurden nicht gelesen.")
        return
    require(args.output_dir is not None, "Für render --output-dir angeben.")
    write_rendered(render(config), args.output_dir)
    print(f"Logging-Konfiguration erzeugt: {args.output_dir}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"Fehler: {error}", file=sys.stderr)
        sys.exit(1)
