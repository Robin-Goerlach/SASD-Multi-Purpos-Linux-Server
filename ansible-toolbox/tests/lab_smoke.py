#!/usr/bin/env python3
"""Explicit single-disposable-host smoke test; not run automatically in CI."""
import argparse
import json
import os
from pathlib import Path
import tempfile
import sys
from sasd_admin import __version__, inventory, playbook_catalog, remote

STEPS = (
    ("hostctl", "ssh-check", "host.ssh-check"),
    ("hostctl", "ping", "host.ping"),
    ("hostctl", "facts", "host.facts"),
    ("hostctl", "uptime", "host.uptime"),
    ("diskctl", "usage", "disk.usage"),
    ("diskctl", "mounts", "disk.mounts"),
    ("cpuctl", "sample", "cpu.sample"),
    ("memctl", "usage", "memory.usage"),
    ("svcctl", "list", "service.list"),
)

# Only inexpensive, reviewed read-only playbooks. No maintenance, expensive
# filesystem traversal or arbitrary caller-selected IDs in this smoke test.
PLAYBOOK_STEPS = (
    "diagnose/filesystem/disk-usage",
    "diagnose/system/process-limits",
)

def valid_playbook_result(data, rc, row, catalog_hash, host):
    """Check execution evidence, not the health of the target."""
    if not isinstance(data, dict) or not isinstance(data.get("data"), dict):
        return False
    observed = data["data"]
    return (type(rc) is int and rc == 0 and
            type(data.get("schema_version")) is int and data["schema_version"] == 1 and
            data.get("toolbox_version") == __version__ and
            data.get("tool_id") == "playbook.run" and
            data.get("execution_mode") == "diagnostic" and
            data.get("host") == host and data.get("playbook_id") == row["id"] and
            data.get("playbook_sha256") == row["sha256"] and
            data.get("catalog_sha256") == catalog_hash and
            data.get("execution_enabled") is True and
            data.get("dispatch_attempted") is True and
            data.get("target_contacted") is True and data.get("changed") is False and
            data.get("status") == "ok" and
            type(data.get("exit_code")) is int and data["exit_code"] == 0 and
            observed.get("diagnosis_complete") is True and
            "verification_passed" in observed and observed["verification_passed"] is None and
            observed.get("health_verified") is False)

def prepare_playbooks(source_root):
    if not source_root.is_absolute() or not source_root.is_dir():
        raise ValueError("Explicit absolute reviewed source root required.")
    catalog, _ = playbook_catalog.load(source_root)
    rows = [playbook_catalog.exact(catalog, identity) for identity in PLAYBOOK_STEPS]
    if any(row["kind"] != "diagnose" or row["execution_enabled"] is not True
           for row in rows):
        raise ValueError("Smoke test requires reviewed diagnostic bytes.")
    return rows, catalog["catalog_sha256"]

def run_playbooks(args, folder, rows, catalog_hash):
    for row in rows:
        identity = row["id"]
        name = "live-playbook-" + identity.replace("/", "-") + ".json"
        try:
            executable = remote.executable("playbookctl")
            argv = [executable, "run", identity, args.host, "-i", str(args.inventory),
                    "--source-root", str(args.playbook_source_root),
                    "--confirm-diagnostic", "--format", "json", "--timeout", "90"]
            result = remote.run_process(argv, 105)
            data = json.loads(result["stdout"], object_pairs_hook=inventory.unique_json)
            fd = os.open(folder / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(data, stream, ensure_ascii=True, allow_nan=False)
            if not valid_playbook_result(data, result["rc"], row, catalog_hash, args.host):
                print(name + ": failed or incomplete evidence; stop.", file=sys.stderr)
                return 7
            print(name + ": passed (diagnosis only)", flush=True)
        except (OSError, ValueError, TypeError, RecursionError,
                inventory.InventoryError, remote.RemoteError):
            print(name + ": execution or evidence failure; stop.", file=sys.stderr)
            return 7
    return 0

def check_tool_versions(include_playbooks):
    """Check all fixed executables locally before any preview or live probe."""
    tools = tuple(dict.fromkeys(tool for tool, _, _ in STEPS))
    if include_playbooks:
        tools += ("playbookctl",)
    for tool in tools:
        executable = remote.executable(tool)
        result = remote.run_process([executable, "--version"], 10)
        if (type(result["rc"]) is not int or result["rc"] != 0
                or result["stdout"].strip() != __version__):
            raise ValueError("Missing or mismatched installed toolbox version: " + tool)

def valid_result(data, rc, identity, host, preview):
    return (isinstance(data, dict) and type(rc) is int and rc == 0 and
            type(data.get("schema_version")) is int and data["schema_version"] == 1 and
            type(data.get("exit_code")) is int and data["exit_code"] == 0 and
            data.get("tool_id") == identity and data.get("host") == host and
            data.get("changed") is False and
            data.get("execution_mode") == ("preview" if preview else "execute") and
            data.get("probe_invoked") is (not preview) and
            data.get("status") == ("planned" if preview else "ok") and
            isinstance(data.get("data"), dict) and
            (not preview or (data["data"].get("local_validation_passed") is True
                             and "verification_passed" in data["data"]
                             and data["data"]["verification_passed"] is None)))

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument("--inventory",type=Path,required=True)
    parser.add_argument("--host",required=True)
    parser.add_argument("--confirm-disposable-lab",action="store_true",required=True)
    parser.add_argument("--playbook-source-root", type=Path,
                        help="Also test two reviewed diagnostic playbooks from this absolute source root.")
    args=parser.parse_args(argv)
    # This is intentionally a separate, manually invoked test. Resolve
    # once before any probe and reject invalid/disabled/group targets.
    try:
        if not args.inventory.is_absolute() or not args.inventory.is_file():
            raise ValueError("Explicit absolute inventory file required.")
        remote.select_target(args.inventory,args.host)
        prepared = None
        if args.playbook_source_root is not None:
            remote.select_target(args.inventory, args.host, required_group="sasd_targets")
            prepared = prepare_playbooks(args.playbook_source_root)
        check_tool_versions(prepared is not None)
    except (ValueError,OSError,remote.InventoryError,remote.RemoteError) as exc:
        print("Lab preflight failed; check target, source and installed versions.",file=sys.stderr)
        return 3
    folder=Path(tempfile.mkdtemp(prefix="sasd-lab-smoke-"))
    print("Private local evidence directory:",folder,flush=True)
    # Run every preview before allowing the first live operation.
    for preview in (True,False):
        for tool,command,identity in STEPS:
            name=("preview-" if preview else "live-")+identity+".json"
            try:
                executable=remote.executable(tool)
                argv=[executable,command,args.host,"-i",str(args.inventory),
                      "--format","json","--timeout","30"]
                if preview:
                    argv.append("--dry-run")
                result=remote.run_process(argv,40)
                data=json.loads(result["stdout"], object_pairs_hook=inventory.unique_json)
                fd=os.open(folder/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                with os.fdopen(fd,"w",encoding="utf-8") as stream:
                    json.dump(data,stream,ensure_ascii=True,allow_nan=False)
                if not valid_result(data,result["rc"],identity,args.host,preview):
                    print(name+": failed or unexpected result; stop.",file=sys.stderr)
                    return 7
                print(name+": passed",flush=True)
            except (OSError,ValueError,TypeError,RecursionError,inventory.InventoryError,remote.RemoteError):
                print(name+": execution or evidence failure; stop.",file=sys.stderr)
                return 7
    if prepared is not None:
        rc = run_playbooks(args, folder, *prepared)
        if rc:
            return rc
    print("Baseline smoke passed. Full lab acceptance remains separate.")
    return 0

if __name__=="__main__":
    sys.exit(main())
