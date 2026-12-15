"""Explicit single-target postconditions; never decide or perform remediation."""
import ipaddress
import json
from pathlib import Path
import re
import sys

from . import certctl, dbctl, dnsctl, svcctl, tcp_path_probe
from .cli_common import run_cli
from .db_probes import DB_ENGINES
from .inventory import InventoryError, require, unique_json
from .remote import (RemoteError, ansible_probe, certificate_operation_spec,
                     local_probe, run_process, service_operation_spec)

DESCRIPTIONS = {
    "tcp": "Verify one TCP port, optionally with exact controller source and device binding",
    "http": "Verify expected HTTP GET status from the controller",
    "https": "Verify expected HTTPS GET status and TLS trust/name",
    "dns": "Verify exact direct A/AAAA address set from target perspective",
    "service": "Verify a loaded and active systemd service",
    "database": "Verify local native database readiness/liveness, not SQL",
    "filesystem": "Verify minimum available bytes on an exact local mount",
    "certificate": "Verify selected certificate file validity and lifetime",
}
PATH = re.compile(r"/(?:[A-Za-z0-9._~/-]{0,255})\Z")
DF_ROW = re.compile(r"(\S+)\s+([0-9]{1,20})\s+([0-9]{1,20})\s+([0-9]{1,20})\s+([0-9]{1,6})%\s+(.+)\Z")


def need(condition):
    if not condition:
        raise RemoteError("Malformed verification evidence.")


def exact_path(path):
    return (isinstance(path, str) and PATH.fullmatch(path) is not None
            and not path.startswith("//") and not any(
                segment in {".", ".."} for segment in path.split("/")))


def port_number(port):
    require(type(port) is int and 1 <= port <= 65535, "Explicit valid port required.")
    return port


def finish(result, passed, perspective, condition):
    """False is an observed mismatch; null means evidence was not established."""
    result["perspective"] = perspective
    result["condition"] = condition
    # Never turn a backend failure into a verification success.
    if result["exit_code"] != 0 and passed is True:
        passed = None
    data = result.setdefault("data", {})
    need(isinstance(data, dict))
    data["verification_passed"] = passed
    if passed is False and result["exit_code"] == 0:
        result.update(status="verification_failed", exit_code=7,
                      error="Explicit expected condition not met.")
    if passed is None and result["exit_code"] == 0:
        result.update(status="failed", exit_code=7, error="Verification evidence unavailable.")
    return result


def tcp_path_parameters(target, source, interface):
    if source is None and interface is None:
        return None
    require(source is not None and interface is not None,
            "--source-address and --interface must be specified together.")
    try:
        return tcp_path_probe.parameters(target["address"], source, interface)
    except ValueError as exc:
        raise InventoryError(str(exc)) from exc


def bound_tcp_check(path, port, timeout):
    destination, source, interface = path
    run = run_process([sys.executable, "-I", str(Path(__file__).with_name("tcp_path_probe.py")),
                       destination, source, interface, str(port)], timeout)
    rc = run["rc"]
    need(type(rc) is int and rc in {0, 4, 5, 6, 7} and not run["stderr"])
    result = {"status": "ok" if rc == 0 else "failed", "exit_code": rc,
              "backend_rc": rc, "duration_ms": run["duration_ms"], "data": {},
              "endpoint": {"address": destination, "port": port},
              "note": "One device-bound TCP connection; no application, physical path or failover proof."}
    if rc == 0:
        try:
            data = json.loads(run["stdout"], object_pairs_hook=unique_json)
        except (ValueError, TypeError, RecursionError, InventoryError) as exc:
            raise RemoteError("Malformed bound TCP evidence.") from exc
        expected = {"source_address": source, "peer": destination, "port": port,
                    "interface": interface, "device_bound": True}
        need(isinstance(data, dict) and data == expected
             and type(data["port"]) is int and data["device_bound"] is True)
        result["data"] = data
    else:
        need(not run["stdout"])
        result["error"] = {4: "Bound TCP connection failed.",
                           5: "Required source/device binding unavailable or denied.",
                           6: "Bound TCP connection timed out.",
                           7: "Bound TCP evidence unavailable."}[rc]
    return finish(result, True if rc == 0 else None, "controller",
                  {"tcp_connected": True, "source_address": source, "interface": interface,
                   "device_bound": True})


def http_check(target, command, port, name, path, expected, timeout):
    port_number(port)
    require(exact_path(path), "Use an absolute simple path without query, fragment or traversal.")
    require(type(expected) is int and 200 <= expected <= 599, "Expected HTTP status must be 200..599.")
    identity = certctl.endpoint_identity(name if name is not None else target["address"])
    run = run_process([sys.executable, "-I", str(Path(__file__).with_name("http_probe.py")),
                       target["address"], str(port), identity, path, command], timeout)
    try:
        result = json.loads(run["stdout"])
    except (ValueError, TypeError, RecursionError) as exc:
        raise RemoteError("Invalid HTTP verification result.") from exc
    need(isinstance(result, dict) and type(result.get("exit_code")) is int
         and result["exit_code"] == run["rc"] and run["rc"] in {0, 4, 6, 7}
         and result.get("status") in {"ok", "failed", "error", "verification_failed"})
    if run["rc"] == 0:
        data = result.get("data")
        need(isinstance(data, dict) and set(data) == {"http_status", "tls_verified"}
             and type(data["http_status"]) is int and 200 <= data["http_status"] <= 599
             and data["tls_verified"] is (command == "https"))
        passed = data["http_status"] == expected
    else:
        passed = False if result["status"] == "verification_failed" else None
        result["data"] = {}
    result.update(endpoint={"address": target["address"], "port":port, "name":identity, "path":path},
                  backend_rc=run["rc"], duration_ms=run["duration_ms"],
                  note="One GET response status only; no redirect, body, authentication or application transaction check.")
    return finish(result, passed, "controller", {"http_status":expected, "tls_required":command=="https"})


def dns_expectation(kind, addresses):
    require(kind in {"A","AAAA"} and isinstance(addresses,list) and 1 <= len(addresses) <= 32,
            "One to 32 expected A or AAAA addresses required.")
    normalized = []
    for address in addresses:
        require(isinstance(address,str) and "%" not in address,"Expected literal IP address required.")
        try:
            parsed = ipaddress.ip_address(address)
        except ValueError:
            require(False,"Expected literal IP address required.")
        require(parsed.version == (4 if kind=="A" else 6),"Expected address family does not match type.")
        normalized.append(str(parsed))
    require(len(set(normalized))==len(normalized),"Duplicate expected address.")
    return sorted(normalized)


def dns_matches(data, name, kind, expected):
    need(isinstance(data,dict) and isinstance(data.get("answers"),list)
         and isinstance(data.get("rcode"),str) and type(data.get("truncated")) is bool)
    if data["truncated"]:
        return None
    if data["rcode"] != "NOERROR":
        return False
    owner = name.rstrip(".").lower() + "."
    found = set()
    for row in data["answers"]:
        need(isinstance(row,dict) and all(isinstance(row.get(key),str) for key in ("name","type","rdata")))
        if row["name"].lower() != owner or row["type"] != kind:
            continue
        try:
            address = ipaddress.ip_address(row["rdata"])
        except ValueError as exc:
            raise RemoteError("Invalid DNS address evidence.") from exc
        need(address.version == (4 if kind=="A" else 6) and "%" not in row["rdata"])
        found.add(str(address))
    # No CNAME chasing, no unrelated additional addresses.
    return sorted(found) == expected


def filesystem_bytes(raw, mount):
    need(isinstance(raw,str) and len(raw)<=524288)
    lines=raw.splitlines()
    need(bool(lines) and lines[0].startswith("Filesystem") and lines[0].endswith("Mounted on"))
    matches=[]
    for line in lines[1:]:
        row=DF_ROW.fullmatch(line)
        if row is None:
            # Do not silently ignore malformed/ambiguous native rows.
            raise RemoteError("Unsupported df output; cannot establish exact mount evidence.")
        if row[6] == mount:
            size, used, available = map(int,row.group(2,3,4))
            need(all(0 <= value < 1<<64 for value in (size,used,available)) and available<=size)
            matches.append(available)
    if len(matches)!=1:
        raise RemoteError("Exact local mount absent or ambiguous.", 7)
    return matches[0]


def execute(target, command, timeout, args):
    if command == "tcp":
        port=port_number(args.port)
        path=tcp_path_parameters(target, getattr(args, "source_address", None),
                                 getattr(args, "interface", None))
        if path is not None:
            return bound_tcp_check(path, port, timeout)
        result=local_probe({**target,"port":port},"tcp",timeout)
        data=result.get("data",{})
        if result["exit_code"]==0:
            need(isinstance(data,dict) and isinstance(data.get("peer"),str)
                 and data.get("port")==port)
        result["endpoint"]={"address":target["address"],"port":port}
        return finish(result,True if result["exit_code"]==0 else None,"controller",{"tcp_connected":True})
    if command in {"http","https"}:
        return http_check(target,command,args.port,args.name,args.path,args.expect_status,timeout)
    if command=="dns":
        expected=dns_expectation(args.kind,args.expect_address)
        result=dnsctl.execute(target,"records",timeout,args.name,args.server,args.kind)
        passed=dns_matches(result["data"],args.name,args.kind,expected) if result["exit_code"]==0 else None
        return finish(result,passed,"target",{"type":args.kind,"exact_addresses":expected})
    if command=="service":
        service_operation_spec("service.verify",args.unit)
        result=ansible_probe(target,"service.verify",timeout,unit=args.unit)
        svcctl.transform("verify",result)
        result["unit"]=args.unit
        passed=result.get("data",{}).get("verification_passed")
        need(passed is None or type(passed) is bool)
        return finish(result,passed,"target",{"loaded_and_active":True})
    if command=="database":
        result=dbctl.execute(target,"ping",timeout,engine=args.engine,port=port_number(args.port))
        observation=result.get("data",{}).get("observation")
        expected="accepting_connections" if args.engine=="postgresql" else "server_alive"
        passed=(observation==expected) if observation in {
            "accepting_connections","rejecting_connections","server_alive"} else None
        return finish(result,passed,"target",{"observation":expected,"authenticated_sql":False})
    if command=="filesystem":
        require(exact_path(args.mount),"Use exact simple absolute local mount path.")
        require(type(args.min_available_bytes) is int and 0<=args.min_available_bytes<1<<64,
                "Minimum available bytes must be an unsigned 64-bit integer.")
        result=ansible_probe(target,"disk.usage",timeout)
        native=result.get("data",{})
        need(isinstance(native,dict))
        if result["exit_code"]==0:
            available=filesystem_bytes(native.get("stdout"),args.mount)
            result["data"]={"mount":args.mount,"available_bytes":available}
            passed=available>=args.min_available_bytes
        else:
            result["data"]={"rc":native.get("rc")}
            if native.get("rc")==124:
                result.update(status="error",exit_code=6)
            passed=None
        return finish(result,passed,"target",{"mount":args.mount,"minimum_available_bytes":args.min_available_bytes})
    if command=="certificate":
        certificate_operation_spec("certificate.inspect",args.file)
        require(type(args.minimum_days) is int and 0<=args.minimum_days<=3650,"Minimum days must be 0..3650.")
        result=ansible_probe(target,"certificate.inspect",timeout,certificate_path=args.file)
        result.update(minimum_days=args.minimum_days,certificate_path=args.file)
        certctl.transform("verify-expiry",result)
        passed=result.get("data",{}).get("verification_passed")
        need(passed is None or type(passed) is bool)
        return finish(result,passed,"target-file/controller-clock",
                      {"minimum_days":args.minimum_days,"certificate_chain_verified":False})
    raise RemoteError("Unknown verification command.")


def main(argv=None, *, describe=False):
    def configure(command,parser):
        if command in {"tcp","http","https","database"}:
            parser.add_argument("--port",type=int,required=True)
        if command == "tcp":
            parser.add_argument("--source-address", help="Literal local source IP; requires --interface and literal inventory IP")
            parser.add_argument("--interface", help="Exact Linux device; requires --source-address; no fallback")
        if command in {"http","https"}:
            parser.add_argument("--name",help="HTTP Host / TLS identity; does not change destination")
            parser.add_argument("--path",required=True)
            parser.add_argument("--expect-status",type=int,required=True)
        elif command=="dns":
            parser.add_argument("--name",required=True)
            parser.add_argument("--server",required=True)
            parser.add_argument("--type",dest="kind",choices=("A","AAAA"),required=True)
            parser.add_argument("--expect-address",action="append",required=True)
        elif command=="service":
            parser.add_argument("--unit",required=True)
        elif command=="database":
            parser.add_argument("--engine",choices=DB_ENGINES,required=True)
        elif command=="filesystem":
            parser.add_argument("--mount",required=True)
            parser.add_argument("--min-available-bytes",type=int,required=True)
        elif command=="certificate":
            parser.add_argument("--file",required=True)
            parser.add_argument("--minimum-days",type=int,required=True)
    return run_cli("verifyctl","verify",DESCRIPTIONS,execute,argv,configure=configure, describe=describe)


if __name__=="__main__":
    sys.exit(main())
