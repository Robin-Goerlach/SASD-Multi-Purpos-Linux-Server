"""Read-only host connectivity and facts CLI."""
import argparse
import json
import sys

from . import __version__
from .inventory import (InventoryError, options_parser, resolve_path)
from .remote import (OPERATIONS, RemoteError, ansible_probe, local_probe, select_target)

LOCAL = ("dns", "tcp", "reachability", "ssh-check")

def main(argv=None):
    common = options_parser()
    options, rest = common.parse_known_args(argv)
    if options.inventory is not None:
        options.scope = "explicit"
    parser = argparse.ArgumentParser(prog="hostctl", parents=[common],
                                     allow_abbrev=False,
                                     description="SASD single-host read-only diagnostics")
    parser.add_argument("-V", "--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in (*LOCAL, *OPERATIONS):
        sub = commands.add_parser(name, allow_abbrev=False)
        sub.add_argument("host")
        sub.add_argument("--timeout", type=int, default=30, metavar="SECONDS")
    args = parser.parse_args(rest)
    if not 1 <= args.timeout <= 120:
        parser.error("--timeout must be between 1 and 120 seconds")
    result = {"schema_version": 1, "tool_id": "host." + args.command,
              "host": args.host, "changed": False}
    try:
        path = resolve_path(options)
        result["inventory"] = str(path)
        target = select_target(path, args.host)
        probe = local_probe if args.command in LOCAL else ansible_probe
        result.update(probe(target, args.command, args.timeout))
    except InventoryError as exc:
        result.update(status="error", exit_code=3, error=str(exc))
    except RemoteError as exc:
        result.update(status="error", exit_code=exc.code, error=str(exc))
    except OSError as exc:
        result.update(status="error", exit_code=5, error=str(exc))
    if options.format == "json":
        print(json.dumps(result, ensure_ascii=True))
    else:
        print(json.dumps(result, indent=2, ensure_ascii=True))
    return result["exit_code"]

if __name__ == "__main__":
    sys.exit(main())

