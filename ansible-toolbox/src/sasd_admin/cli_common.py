"""Shared CLI parsing and result handling for single-target read-only tools."""
import argparse
import json
import time
import uuid
from datetime import datetime, timezone

from . import __version__
from .inventory import InventoryError, options_parser, resolve_path
from .remote import RemoteError, select_target


def run_cli(program, namespace, descriptions, probe, argv=None, transform=None, configure=None, *, describe=False):
    """Expose only registered operations; preserve the inventory CLI contract."""
    common = options_parser()
    parser = argparse.ArgumentParser(prog=program, parents=[common],
                                     allow_abbrev=False,
                                     description="SASD single-host read-only diagnostics")
    parser.add_argument("-V", "--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, description in descriptions.items():
        sub = commands.add_parser(name, allow_abbrev=False, help=description,
                                  description=description)
        sub.add_argument("host")
        sub.add_argument("--timeout", type=int, default=30, metavar="SECONDS")
        sub.add_argument("--dry-run", action="store_true", help="Validate locally without contacting the target")
        if configure is not None:
            configure(name, sub)
    # Catalog introspection returns the actual declared CLI before any
    # argument parsing, inventory read, executable lookup or remote probe.
    if describe:
        return namespace, parser
    options, rest = common.parse_known_args(argv)
    if options.inventory is not None:
        options.scope = "explicit"
    args = parser.parse_args(rest)
    if not 1 <= args.timeout <= 120:
        parser.error("--timeout must be between 1 and 120 seconds")
    started = time.monotonic()
    result = {"schema_version": 1, "tool_id": namespace + "." + args.command,
              "host": args.host, "changed": False, "data": {},
              "execution_mode": "preview" if args.dry_run else "execute",
              "probe_invoked": False,
              "request_id": str(uuid.uuid4()),
              "started_at_utc": datetime.now(timezone.utc).isoformat()}
    try:
        path = resolve_path(options)
        result["inventory"] = str(path)
        target = select_target(path, args.host)
        if args.dry_run:
            from .preview import validate
            result.update(validate(namespace, args.command, target, args))
        else:
            result["probe_invoked"] = True
            outcome = (probe(target, args.command, args.timeout, args)
                       if configure is not None else probe(target, args.command, args.timeout))
            result.update(outcome)
            if transform is not None:
                transform(args.command, result)
    except InventoryError as exc:
        result.update(status="error", exit_code=3, error=str(exc), data={})
    except RemoteError as exc:
        result.update(status="error", exit_code=exc.code, error=str(exc), data={})
    except OSError:
        result.update(status="error", exit_code=5, error="Local prerequisite or I/O error.", data={})
    # Never retain partially transformed data after a parser exception.
    # Completed negative observations may still have documented evidence.
    result["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    result["elapsed_ms"] = round((time.monotonic() - started) * 1000)
    try:
        encoded = json.dumps(result, indent=None if options.format == "json" else 2,
                             ensure_ascii=True, allow_nan=False)
    except (ValueError, TypeError, RecursionError):
        # Even an invalid derived value must produce a machine-readable failure.
        result = {key: result[key] for key in ("schema_version", "tool_id", "host", "changed",
                  "request_id", "started_at_utc", "finished_at_utc", "elapsed_ms",
                  "execution_mode", "probe_invoked")}
        result.update(status="error", exit_code=7, error="Result is not valid JSON.", data={})
        encoded = json.dumps(result, ensure_ascii=True)
    print(encoded)
    return result["exit_code"]
