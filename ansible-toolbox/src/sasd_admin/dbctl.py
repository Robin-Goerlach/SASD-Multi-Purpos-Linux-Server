"""Credential-free, read-only database service diagnostics via Ansible."""
import json
import sys
from . import svcctl, logctl
from .cli_common import run_cli
from .db_probes import DB_BINARIES, DB_ENGINES
from .inventory import require
from .remote import RemoteError, DB_UNIT, ansible_probe, db_operation_spec

DESCRIPTIONS = {
    "provider": "Detect known database executables on target PATH",
    "status": "Observe exact database systemd unit state",
    "tcp": "Test one local IPv4 loopback database port, without database login",
    "ping": "Observe native PostgreSQL readiness or MariaDB server liveness",
    "errors": "Read visible current-boot database service warnings/errors",
}

def need(condition):
    if not condition:
        raise RemoteError("Malformed database diagnostic report.")

def transform(command, result, engine=None):
    native = result.get("data", {})
    need(isinstance(native, dict))
    if result["exit_code"] != 0:
        rc = native.get("rc")
        result["data"] = {"rc": rc}
        if rc == 124:
            result.update(status="error", exit_code=6)
        result["error"] = "Database diagnostic failed; check prerequisites."
        return
    try:
        report = json.loads(native.get("stdout", ""))
    except (ValueError, TypeError, RecursionError) as exc:
        raise RemoteError("Invalid database diagnostic report.") from exc
    need(isinstance(report, dict))
    if command == "provider":
        need(set(report) == {"installed"} and isinstance(report["installed"], dict)
             and set(report["installed"]) == set(DB_BINARIES)
             and all(type(value) is bool for value in report["installed"].values()))
        result["data"] = {"installed_binaries": report["installed"], "service_verified": False}
        return
    state = report.get("state")
    if command == "tcp":
        need(set(report) == {"state"} and state in ("connected", "not_connected", "timeout"))
        data = {"observation": state, "protocol_verified": False, "authentication_verified": False}
        code = {"connected": 0, "not_connected": 7, "timeout": 6}[state]
    elif state in ("unavailable", "timeout"):
        need(set(report) == {"state"})
        data = {"observation": state, "authentication_verified": False}
        code = 5 if state == "unavailable" else 6
    else:
        need(state == "observed" and set(report) == {"state", "native_rc"}
             and type(report["native_rc"]) is int and -255 <= report["native_rc"] <= 255)
        rc = report["native_rc"]
        if engine == "postgresql":
            observation = {0:"accepting_connections", 1:"rejecting_connections",
                           2:"no_response", 3:"no_attempt"}.get(rc, "client_failure")
        else:
            observation = "server_alive" if rc == 0 else "not_confirmed_alive"
        data = {"observation": observation, "native_rc": rc, "authentication_verified": False}
        code = 0 if rc == 0 else 7
    result["data"] = data
    result["note"] = "Local loopback observation only; no authenticated SQL, database or application health verification."
    if code:
        result.update(status="not_supported" if code == 5 else "failed",
                      exit_code=code, error="Expected readiness/liveness was not established.")

def execute(target, command, timeout, unit=None, engine=None, port=None):
    if command in {"status", "errors"}:
        require(isinstance(unit, str) and DB_UNIT.fullmatch(unit), "Exact supported database unit required.")
        if command == "status":
            result = ansible_probe(target, "service.status", timeout, unit=unit)
            svcctl.transform("status", result)
        else:
            result = ansible_probe(target, "db.errors", timeout, unit=unit)
            logctl.transform("errors", result)
        result["unit"] = unit
        return result
    operation = "db." + command
    db_operation_spec(operation, engine, port)
    result = ansible_probe(target, operation, timeout, db_engine=engine, db_port=port)
    transform(command, result, engine)
    if engine:
        result.update(engine=engine, endpoint={"address":"127.0.0.1", "port":port},
                      perspective="target")
    return result

def main(argv=None, *, describe=False):
    def configure(command, parser):
        if command in {"status", "errors"}:
            parser.add_argument("--unit", required=True)
        if command in {"tcp", "ping"}:
            parser.add_argument("--engine", choices=DB_ENGINES, required=True)
            parser.add_argument("--port", type=int, required=True)
    def probe(target, command, timeout, args):
        return execute(target, command, timeout, getattr(args, "unit", None),
                       getattr(args, "engine", None), getattr(args, "port", None))
    return run_cli("dbctl", "db", DESCRIPTIONS, probe, argv, configure=configure, describe=describe)

if __name__ == "__main__":
    sys.exit(main())
