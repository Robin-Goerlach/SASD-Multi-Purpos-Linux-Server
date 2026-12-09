#!/usr/bin/env python3
"""Run installed integrity and security scanners without changing baselines."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import sasd_health


def run_tool(name, args, accepted, timeout, *, finding_on_output=False):
    executable = shutil.which(args[0])
    if not executable:
        return {"name": name, "status": "not-installed"}
    try:
        result = subprocess.run(
            [executable, *args[1:]], text=True, capture_output=True, timeout=timeout,
            check=False, env={**os.environ, "LC_ALL": "C"},
        )
    except subprocess.TimeoutExpired:
        return {"name": name, "status": "error", "reason": "timeout"}
    output = "\n".join(filter(None, (result.stdout.strip(), result.stderr.strip())))
    status = "ok" if result.returncode in accepted else "finding"
    if finding_on_output and output:
        status = "finding"
    return {
        "name": name,
        "status": status,
        "exit_code": result.returncode,
        "summary": output[-4000:],
    }


def collect(config, include_optional=False):
    checks = [
        run_tool("aide", ["aide", "--check"], {0}, 1800),
        run_tool("debsums", ["debsums", "--silent"], {0}, 1800, finding_on_output=True),
        run_tool("debsecan", ["debsecan", "--format", "summary"], {0}, 600, finding_on_output=True),
        run_tool("check-support-status", ["check-support-status"], {0}, 300, finding_on_output=True),
        run_tool("needrestart", ["needrestart", "-b"], {0}, 300),
    ]
    if include_optional:
        checks.extend([
            run_tool("rkhunter", ["rkhunter", "--check", "--skip-keypress", "--report-warnings-only"], {0}, 1800, finding_on_output=True),
            run_tool("chkrootkit", ["chkrootkit", "-q"], {0}, 1800, finding_on_output=True),
            run_tool("lynis", ["lynis", "audit", "system", "--cronjob", "--quiet"], {0}, 3600),
        ])
        paths = [path for path in config["clamav_scan_paths"] if Path(path).exists()]
        if paths:
            checks.append(run_tool("clamav", ["clamscan", "--infected", "--recursive", *paths], {0}, 3600))
    return {
        "schema_version": 1,
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "baseline_updated": False,
        "checks": checks,
        "status": "finding" if any(item["status"] in ("finding", "error") for item in checks) else "ok",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--include-optional", action="store_true")
    args = parser.parse_args()
    require_root = os.geteuid() == 0
    if not require_root:
        raise ValueError("Integritätsprüfungen benötigen root-Rechte.")
    config = sasd_health.validate_config(json.loads(args.config.read_text()))
    report = collect(config, args.include_optional)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    os.chmod(args.output, 0o600)
    sys.exit(1 if report["status"] == "finding" else 0)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"Fehler: {error}", file=sys.stderr)
        sys.exit(2)
