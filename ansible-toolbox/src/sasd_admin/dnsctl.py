"""DNS/NSS diagnostics via the common Ansible ad-hoc executor."""
import re
import sys
from . import netctl, svcctl
from .cli_common import run_cli
from .remote import (DNS_TYPES, RemoteError, ansible_probe, dns_operation_spec,
                     network_name_spec)

DESCRIPTIONS = {
    "lookup": "Resolve one name through target NSS, including hosts files",
    "server": "Observe one explicitly selected DNS server response",
    "records": "Query selected DNS record type at an explicit server",
    "reverse": "Query PTR for one address at an explicit server",
    "dnssec": "Request DNSSEC records and observe AD flag, not local validation",
    "latency": "Observe native DNS query time for one query",
    "pihole-status": "Observe pihole-FTL systemd state only",
}

def parse_dig(stdout):
    """Retain native RDATA, but check reply header and answer count."""
    if not isinstance(stdout, str) or not 0 < len(stdout) <= 262144:
        raise RemoteError("Missing or oversized DNS report.")
    headers = re.findall(r"^;; ->>HEADER<<- opcode: QUERY, status: ([A-Z0-9]+), id: [0-9]+\s*$",
                         stdout, re.M)
    flags = re.findall(r"^;; flags: ([a-z ]*); QUERY: ([0-9]+), ANSWER: ([0-9]+), AUTHORITY: [0-9]+, ADDITIONAL: [0-9]+\s*$",
                       stdout, re.M)
    times = re.findall(r"^;; Query time: ([0-9]+) msec\s*$", stdout, re.M)
    if len(headers) != 1 or len(flags) != 1 or len(times) != 1 or flags[0][1] != "1":
        raise RemoteError("Incomplete or ambiguous DNS reply.")
    flagset = flags[0][0].split()
    if "qr" not in flagset:
        raise RemoteError("DNS response flag missing.")
    answers = []
    in_answer = False
    for line in stdout.splitlines():
        if line == ";; ANSWER SECTION:":
            in_answer = True
            continue
        if not line.strip() or line.startswith(";"):
            in_answer = False
            continue
        if in_answer:
            fields = line.split(None, 4)
            if (len(fields) != 5 or not re.fullmatch(r"[0-9]{1,10}", fields[1])
                    or fields[2] != "IN" or not all(c.isprintable() or c == "\t" for c in line)):
                raise RemoteError("Malformed DNS answer record.")
            answers.append({"name": fields[0], "ttl": int(fields[1]),
                            "type": fields[3], "rdata": fields[4]})
    if len(answers) != int(flags[0][2]) or len(answers) > 512:
        raise RemoteError("Incomplete DNS answer section.")
    return {"rcode": headers[0], "flags": flagset, "answers": answers,
            "query_time_ms": int(times[0]), "authenticated_data": "ad" in flagset,
            "local_dnssec_validation": False, "truncated": "tc" in flagset}

def execute(target, command, timeout, name=None, server=None, kind=None):
    if command == "lookup":
        network_name_spec(name)
        result = ansible_probe(target, "network.dns", timeout, query_name=name)
        netctl.transform("dns", result)
    elif command == "pihole-status":
        result = ansible_probe(target, "service.status", timeout, unit="pihole-FTL.service")
        svcctl.transform("status", result)
        result["unit"] = "pihole-FTL.service"
        result["note"] = "Systemd state only; no Pi-hole API access or DNS functionality assertion."
    else:
        operation = "dns." + command
        dns_operation_spec(operation, name, server, kind)
        result = ansible_probe(target, operation, timeout, query_name=name,
                               dns_server=server, record_type=kind)
        data = result.get("data", {})
        if result["exit_code"] != 0:
            rc = data.get("rc") if isinstance(data, dict) else None
            result["data"] = {"rc": rc}
            if rc == 124:
                result.update(status="error", exit_code=6)
            result["error"] = "DNS query failed; check dig, server reachability and permissions."
        else:
            report = parse_dig(data.get("stdout"))
            result["data"] = report
            if report["truncated"]:
                result.update(status="failed", exit_code=7, error="Truncated DNS reply.")
            result["note"] = ("DNS response observed, not necessarily a positive answer. AD is a resolver "
                              "assertion, not independent DNSSEC validation. Query time is one native sample.")
        result["server"] = server
        result["record_type"] = "PTR" if command == "reverse" else kind or "A"
    if name is not None:
        result["query"] = name
    return result

def main(argv=None, *, describe=False):
    def configure(command, parser):
        if command == "lookup":
            parser.add_argument("--name", required=True)
        elif command != "pihole-status":
            parser.add_argument("--server", required=True, metavar="IP")
            if command == "reverse":
                parser.add_argument("--address", required=True, dest="name")
            else:
                parser.add_argument("--name", required=True)
                parser.add_argument("--type", choices=DNS_TYPES, dest="kind", default="A")
    def probe(target, command, timeout, args):
        return execute(target, command, timeout, getattr(args, "name", None),
                       getattr(args, "server", None), getattr(args, "kind", None))
    return run_cli("dnsctl", "dns", DESCRIPTIONS, probe, argv, configure=configure, describe=describe)

if __name__ == "__main__":
    sys.exit(main())
