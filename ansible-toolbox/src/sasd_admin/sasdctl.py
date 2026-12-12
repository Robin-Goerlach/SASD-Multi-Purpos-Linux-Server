"""Local catalog and capability discovery; deliberately no dispatch command."""
import argparse
import importlib.metadata
import json
import shutil
import sys
from . import __version__
from .tool_catalog import build_catalog

KINDS = ("diagnostic", "verification", "inventory", "helper", "catalog")


def common_parser():
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument("--format", choices=("text", "json"), default="text")
    return parser


def command_parser(common=None):
    common = common_parser() if common is None else common
    parser = argparse.ArgumentParser(prog="sasdctl", parents=[common], allow_abbrev=False,
                                     description="Local SASD operation catalog; never executes operations")
    parser.add_argument("-V", "--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    descriptions = {
        "tools": "List primary tools and aliases",
        "list": "List operations with optional tool/kind filters",
        "show": "Show one exact operation identifier",
        "search": "Search operation identifiers and descriptions",
        "capabilities": "Summarize declared interfaces and backends, not target readiness",
        "doctor": "Inspect local executable presence and package metadata only",
        "version": "Report toolbox and catalog schema versions",
        "catalog": "Export complete machine-readable interface catalog",
    }
    for name, description in descriptions.items():
        child = commands.add_parser(name, allow_abbrev=False, help=description, description=description)
        if name == "list":
            child.add_argument("--tool")
            child.add_argument("--kind", choices=KINDS)
        elif name == "show":
            child.add_argument("id")
        elif name == "search":
            child.add_argument("query")
    return parser


def package_version(name):
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def doctor():
    programs = {name: shutil.which(name) is not None for name in ("ansible", "ansible-playbook", "ssh")}
    dependencies = {"PyYAML": package_version("PyYAML")}
    ready = programs["ansible"] and programs["ssh"] and dependencies["PyYAML"] is not None
    return {"python": sys.version.split()[0], "executables_present": programs,
            "package_versions": dependencies, "ad_hoc_prerequisites_present": ready,
            "target_readiness": "not_checked",
            "note": "Presence only; no executable invocation, version compatibility, inventory, SSH or target test."}, (0 if ready else 5)


def select(args, catalog):
    operations = catalog["operations"]
    tools = catalog["tools"]
    if args.command == "catalog":
        return catalog, 0
    if args.command == "tools":
        return {"tools": tools}, 0
    if args.command == "list":
        name = args.tool
        if name is not None:
            matches = [tool["name"] for tool in tools if name == tool["name"] or name in tool["aliases"]]
            if len(matches) != 1:
                return {"error": "Unknown or ambiguous tool name."}, 3
            name = matches[0]
        rows = [row for row in operations if (name is None or row["tool"] == name)
                and (args.kind is None or row["kind"] == args.kind)]
        return {"operations": rows, "count": len(rows)}, 0
    if args.command == "show":
        rows = [row for row in operations if row["id"] == args.id]
        return (rows[0], 0) if len(rows) == 1 else ({"error": "Unknown operation identifier."}, 3)
    if args.command == "search":
        words = args.query.casefold().split()
        if not words or len(args.query) > 256:
            return {"error": "Search query must contain 1..256 characters."}, 3
        rows = [row for row in operations if all(word in (
            row["id"] + " " + row["tool"] + " " + row["description"] + " " +
            " ".join(row["prerequisites"])).casefold() for word in words)]
        return {"operations": rows, "count": len(rows)}, 0
    if args.command == "capabilities":
        counts = {kind: sum(row["kind"] == kind for row in operations) for kind in KINDS}
        return {"tool_count": len(tools), "operation_count": len(operations), "counts": counts,
                "diagnostic_and_verification_count": counts["diagnostic"] + counts["verification"],
                "backends": sorted({row["backend"] for row in operations}),
                "target_readiness": "not_checked", "operation_dispatch": False,
                "automatic_repair": False}, 0
    if args.command == "doctor":
        return doctor()
    if args.command == "version":
        return {"toolbox_version": __version__, "catalog_schema_version": catalog["schema_version"]}, 0
    return {"error": "Unknown catalog command."}, 3


def main(argv=None):
    common = common_parser()
    options, rest = common.parse_known_args(argv)
    parser = command_parser(common)
    args = parser.parse_args(rest)
    try:
        catalog = build_catalog(command_parser())
        data, code = select(args, catalog)
    except (ValueError, TypeError) as exc:
        # A catalog construction defect is a failure, never an empty catalog.
        data, code = {"error": "Catalog construction failed: " + type(exc).__name__}, 7
    result = {"schema_version": 1, "toolbox_version": __version__,
              "tool_id": "catalog." + args.command, "status": "ok" if code == 0 else "error",
              "exit_code": code, "data": data}
    print(json.dumps(result, indent=None if options.format == "json" else 2, ensure_ascii=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
