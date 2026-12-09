#!/usr/bin/env python3
"""Validate and run an encrypted restic backup without embedding credentials."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys


FIELDS = {
    "repository", "password_file", "paths", "exclude",
    "keep_daily", "keep_weekly", "keep_monthly",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate(config):
    require(isinstance(config, dict) and config.keys() == FIELDS,
            "Das Backup-Inventar muss genau die Felder des Beispiels enthalten.")
    require(isinstance(config["repository"], str) and config["repository"]
            and "\n" not in config["repository"], "Ungültiges Restic-Repository.")
    require(isinstance(config["password_file"], str)
            and config["password_file"].startswith("/"), "password_file muss absolut sein.")
    for key in ("paths", "exclude"):
        require(isinstance(config[key], list) and all(
            isinstance(path, str) and path.startswith("/") and "\n" not in path
            for path in config[key]
        ), f"{key} darf nur absolute Pfade enthalten.")
    require(config["paths"] and len(config["paths"]) == len(set(config["paths"])),
            "Mindestens einen eindeutigen Sicherungspfad angeben.")
    for key in ("keep_daily", "keep_weekly", "keep_monthly"):
        require(type(config[key]) is int and config[key] > 0, f"{key} muss positiv sein.")
    return config


def check_secret(path):
    require(not path.is_symlink(), "Restic-Passwortdatei darf kein Symlink sein.")
    metadata = path.stat()
    require(stat.S_ISREG(metadata.st_mode) and metadata.st_uid == 0
            and not metadata.st_mode & 0o077,
            "Restic-Passwortdatei benötigt Modus 0600 oder 0400.")
    require(metadata.st_size > 0, "Restic-Passwortdatei ist leer.")


def restic(config, arguments, timeout):
    executable = shutil.which("restic")
    require(executable, "restic fehlt.")
    env = {
        **os.environ,
        "LC_ALL": "C",
        "RESTIC_REPOSITORY": config["repository"],
        "RESTIC_PASSWORD_FILE": config["password_file"],
    }
    result = subprocess.run(
        [executable, *arguments], text=True, capture_output=True, check=False,
        timeout=timeout, env=env,
    )
    require(result.returncode == 0, result.stderr.strip() or "Restic-Aufruf fehlgeschlagen.")
    return result.stdout.strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("validate", "check", "backup", "retention-preview"))
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    config = validate(json.loads(args.config.read_text()))
    if args.action == "validate":
        print("Backup-Inventar ist plausibel; Repository und Geheimnis wurden nicht geöffnet.")
        return
    require(os.geteuid() == 0, "Backup-Prüfung benötigt root-Rechte.")
    check_secret(Path(config["password_file"]))
    if args.action == "check":
        output = restic(config, ["check", "--read-data-subset=1/100"], 7200)
    elif args.action == "retention-preview":
        output = restic(config, [
            "forget", "--dry-run",
            "--keep-daily", str(config["keep_daily"]),
            "--keep-weekly", str(config["keep_weekly"]),
            "--keep-monthly", str(config["keep_monthly"]),
        ], 1800)
    else:
        missing = [path for path in config["paths"] if not Path(path).exists()]
        require(not missing, "Sicherungspfade fehlen: " + ", ".join(missing))
        arguments = ["backup", "--one-file-system", "--json"]
        for path in config["exclude"]:
            arguments.extend(("--exclude", path))
        arguments.extend(config["paths"])
        output = restic(config, arguments, 14400)
    report = {
        "action": args.action,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "output": output[-16000:],
    }
    payload = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload)
        os.chmod(args.output, 0o600)
    else:
        print(payload, end="")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, json.JSONDecodeError, subprocess.SubprocessError) as error:
        print(f"Fehler: {error}", file=sys.stderr)
        sys.exit(1)
