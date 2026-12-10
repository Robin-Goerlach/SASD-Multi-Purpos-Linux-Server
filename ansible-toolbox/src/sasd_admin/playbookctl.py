"""Catalog-restricted playbook discovery, local validation and syntax only."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
from . import __version__, inventory, remote, playbook_catalog

DESCRIPTIONS = {
    "list": "List registered playbooks by kind",
    "show": "Show one exact registered ID and content hash",
    "search": "Search registered IDs and descriptions",
    "catalog": "Export the verified local catalog metadata",
    "capabilities": "Report local catalog coverage and disabled execution",
    "validate": "Validate exact playbook and active inventory host locally",
    "syntax": "Run native Ansible syntax-check on isolated copied YAML only",
}

def common_parser():
    parser = inventory.options_parser()
    parser.add_argument("--source-root", metavar="PATH", help="Reviewed ansible-toolbox checkout")
    return parser

def command_parser(common=None):
    common = common_parser() if common is None else common
    parser = argparse.ArgumentParser(prog="playbookctl", parents=[common], allow_abbrev=False,
                                     description=__doc__)
    parser.add_argument("-V", "--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, description in DESCRIPTIONS.items():
        child = commands.add_parser(name, allow_abbrev=False, description=description, help=description)
        if name == "list":
            child.add_argument("--kind", choices=("diagnose", "maintain"))
        elif name == "search":
            child.add_argument("query")
        elif name in {"show", "validate", "syntax"}:
            child.add_argument("id")
            if name == "validate":
                child.add_argument("host")
            if name == "syntax":
                child.add_argument("--timeout", type=int, default=30)
    return parser

def syntax(blob, timeout):
    inventory.require(type(timeout) is int and 1 <= timeout <= 120, "Timeout must be 1..120 seconds.")
    executable = remote.executable("ansible-playbook")
    with tempfile.TemporaryDirectory(prefix="sasd-playbook-syntax-") as work:
        directory = Path(work)
        source = directory / "registered.yml"
        source.write_bytes(blob)
        source.chmod(0o600)
        inv, env = remote.prepare_ansible(directory, {"address":"syntax-only.invalid","user":"ops","port":22})
        # The synthetic host exists only for parsing; no real target is read.
        inv.write_text(json.dumps({"all":{"children":{"sasd_targets":{"hosts":{"sasd_target":{
            "ansible_host":"syntax-only.invalid","ansible_user":"ops","ansible_port":22}}}}}}))
        result = remote.run_process([executable, "-i", str(inv), "--syntax-check", "--limit",
                                     "sasd_target", str(source)], timeout, cwd=directory, env=env)
    if result["rc"] != 0:
        raise remote.RemoteError("Ansible syntax check failed; native output withheld.")
    return {"syntax_passed": True, "backend_rc": result["rc"], "duration_ms": result["duration_ms"],
            "target_readiness": "not_checked", "execution_enabled": False}

def execute(options, args):
    inventory.require(options.source_root is not None, "Explicit --source-root is required.")
    if args.command != "validate":
        inventory.require(all(getattr(options, key) is None for key in ("scope","inventory","profile","provider")),
                          "Inventory options apply only to validate.")
    catalog, blobs = playbook_catalog.load(options.source_root)
    rows = catalog["playbooks"]
    if args.command == "catalog":
        return catalog
    if args.command == "capabilities":
        return {"registered": len(rows),
                "diagnose": sum(row["kind"] == "diagnose" for row in rows),
                "maintain": sum(row["kind"] == "maintain" for row in rows),
                "execution_enabled": False, "target_readiness": "not_checked",
                "catalog_sha256": catalog["catalog_sha256"]}
    if args.command == "list":
        return {"playbooks": [row for row in rows if args.kind is None or row["kind"] == args.kind]}
    if args.command == "search":
        words = args.query.casefold().split()
        inventory.require(words and len(args.query) <= 256, "Search query must contain 1..256 characters.")
        return {"playbooks": [row for row in rows if all(
            word in (row["id"]+" "+row["description"]).casefold() for word in words)]}
    row = playbook_catalog.exact(catalog,args.id)
    if args.command == "show":
        return row
    if args.command == "syntax":
        return {"playbook":row, **syntax(blobs[args.id], args.timeout)}
    if args.command == "validate":
        if options.inventory is not None:
            options.scope = "explicit"
        path = inventory.resolve_path(options)
        remote.select_target(path, args.host, required_group="sasd_targets")
        return {"playbook":row, "host":args.host, "local_validation_passed":True,
                "target_readiness":"not_checked", "verification_passed":None,
                "execution_enabled":False, "approval_granted":False,
                "catalog_sha256":catalog["catalog_sha256"]}
    raise remote.RemoteError("Unknown local playbook command.")

def main(argv=None):
    common = common_parser()
    options, rest = common.parse_known_args(argv)
    args = command_parser(common).parse_args(rest)
    result = {"schema_version":1,"toolbox_version":__version__,"tool_id":"playbook."+args.command,
              "execution_mode":"local-syntax" if args.command=="syntax" else "local-only",
              "target_contacted":False,"changed":False,"execution_enabled":False}
    try:
        result.update(status="ok",exit_code=0,data=execute(options,args))
        if args.command=="validate":
            result["status"]="planned"
    except inventory.InventoryError as exc:
        result.update(status="error",exit_code=3,error=str(exc),data={})
    except remote.RemoteError as exc:
        result.update(status="error",exit_code=exc.code,error=str(exc),data={})
    except OSError:
        result.update(status="error",exit_code=5,error="Local source or prerequisite unavailable.",data={})
    print(json.dumps(result,ensure_ascii=True,indent=None if options.format=="json" else 2))
    return result["exit_code"]

if __name__=="__main__":
    sys.exit(main())
