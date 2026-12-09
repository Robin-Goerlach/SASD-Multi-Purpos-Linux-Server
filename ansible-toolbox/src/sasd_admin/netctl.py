"""Read-only network diagnostics, scoped to one active inventory target."""
import ipaddress
import json
import sys

from .cli_common import run_cli
from .remote import RemoteError, ansible_probe, network_name_spec

DESCRIPTIONS = {
    "interfaces": "List network interfaces and link state",
    "addresses": "List interface addresses",
    "routes": "List IPv4 routes in all tables",
    "routes6": "List IPv6 routes in all tables",
    "listeners": "List listening TCP and UDP sockets",
    "connections": "List non-listening TCP and UDP sockets",
    "statistics": "List cumulative interface counters",
    "errors": "Extract receive/transmit errors and drops from interface counters",
    "neighbors": "List existing neighbor-cache entries (no discovery)",
    "dns": "Resolve one name through the target's NSS resolver",
    "dns-config": "Read the target's /etc/resolv.conf",
    "forwarding": "Read global IPv4/IPv6 forwarding settings",
    "bridges": "List Linux bridge interfaces",
    "time-sync": "Read systemd time synchronization indicators",
    "firewall-status": "Read nftables ruleset, if permitted",
}
JSON_LISTS = {
    "interfaces": "interfaces", "addresses": "interfaces",
    "routes": "routes", "routes6": "routes",
    "statistics": "interfaces", "errors": "interfaces",
    "neighbors": "neighbors", "bridges": "bridges",
}
FORWARDING_KEYS = {"net.ipv4.ip_forward", "net.ipv6.conf.all.forwarding"}
TIME_KEYS = {"CanNTP", "NTP", "NTPSynchronized"}


def parse_pairs(stdout, expected):
    """Reject missing, duplicate and unexpected settings."""
    values = {}
    for line in stdout.splitlines():
        key, sep, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if not sep or key not in expected or key in values or not value:
            raise RemoteError("Malformed native network setting.")
        values[key] = value
    if set(values) != expected:
        raise RemoteError("Incomplete native network settings.")
    return values


def native_json(stdout):
    try:
        return json.loads(stdout)
    except (ValueError, TypeError, RecursionError) as exc:
        raise RemoteError("Invalid native network JSON.") from exc


def interface_errors(records):
    """No missing-counter-to-zero conversion and no inferred loss rate."""
    result = []
    for item in records:
        name = item.get("ifname")
        if not isinstance(name, str) or not name:
            raise RemoteError("Interface name missing from statistics.")
        stats = item.get("stats64", item.get("stats"))
        if not isinstance(stats, dict):
            stats = {}
        entry = {"interface": name}
        for direction in ("rx", "tx"):
            counters = stats.get(direction)
            if not isinstance(counters, dict):
                counters = {}
            for field in ("errors", "dropped", "packets"):
                value = counters.get(field)
                entry[direction + "_" + field] = (
                    value if type(value) is int and value >= 0 else None)
        result.append(entry)
    return result


def transform(command, result):
    data = result.get("data", {})
    if not isinstance(data, dict):
        raise RemoteError("Malformed network probe result.")
    if result["exit_code"] != 0:
        if data.get("rc") == 124:
            result.update(status="error", exit_code=6,
                          error="Remote network query timed out.")
        elif command == "dns" and data.get("rc") == 2:
            result["note"] = "NSS returned no result; not proof of DNS NXDOMAIN."
        elif command == "firewall-status":
            result["note"] = "No complete firewall report; check installed nft and existing permissions."
        return
    stdout = data.get("stdout")
    if not isinstance(stdout, str):
        raise RemoteError("Missing native network stdout.")
    if command in JSON_LISTS:
        records = native_json(stdout)
        if not isinstance(records, list) or not all(isinstance(item, dict) for item in records):
            raise RemoteError("Expected native network JSON collection.")
        if command == "errors":
            data["interface_errors"] = interface_errors(records)
            result["note"] = "Cumulative interface counters; null means unavailable. Not an end-to-end packet loss measurement."
        else:
            data[JSON_LISTS[command]] = records
        data.pop("stdout", None)
    elif command == "dns":
        addresses = set()
        try:
            for line in stdout.splitlines():
                columns = line.split()
                if len(columns) < 2:
                    raise ValueError("Invalid NSS output")
                addresses.add(str(ipaddress.ip_address(columns[0])))
        except ValueError as exc:
            raise RemoteError("Invalid NSS address result.") from exc
        if not addresses:
            raise RemoteError("Resolver returned no usable address.")
        data["addresses"] = sorted(addresses)
        result["note"] = "NSS lookup (may use /etc/hosts/cache); not a direct DNS-server test."
    elif command == "forwarding":
        values = parse_pairs(stdout, FORWARDING_KEYS)
        if any(value not in {"0", "1"} for value in values.values()):
            raise RemoteError("Unexpected forwarding value.")
        data["ipv4_forwarding"] = values["net.ipv4.ip_forward"] == "1"
        data["ipv6_global_forwarding"] = values["net.ipv6.conf.all.forwarding"] == "1"
        result["note"] = "Global kernel settings only; not per-interface, bridge, NAT or effective packet-forwarding verification."
    elif command == "time-sync":
        values = parse_pairs(stdout, TIME_KEYS)
        if any(value not in {"yes", "no"} for value in values.values()):
            raise RemoteError("Unexpected time-sync value.")
        data["can_ntp"] = values["CanNTP"] == "yes"
        data["ntp_enabled"] = values["NTP"] == "yes"
        data["ntp_synchronized"] = values["NTPSynchronized"] == "yes"
        result["note"] = "Systemd-reported synchronization state; no clock-offset or NTP-server accuracy test."
    elif command == "firewall-status":
        report = native_json(stdout)
        if not isinstance(report, dict) or not isinstance(report.get("nftables"), list):
            raise RemoteError("Invalid nftables ruleset JSON.")
        if not all(isinstance(item, dict) for item in report["nftables"]):
            raise RemoteError("Invalid nftables ruleset record.")
        data["nftables"] = report["nftables"]
        data.pop("stdout", None)
        result["note"] = "Visible nftables rules only; not proof of firewall effectiveness or legacy iptables coverage."
    elif command == "dns-config":
        result["note"] = "resolv.conf view only; stub resolver and per-link upstream settings may differ."
    elif command in {"listeners", "connections"}:
        result["note"] = "Socket snapshot without process arguments; not a remote port scan or reachability test."


def main(argv=None, *, describe=False):
    def configure(command, parser):
        if command == "dns":
            parser.add_argument("--name", required=True, metavar="DNS-NAME")
    def probe(target, command, timeout, args):
        operation = "network." + command
        if command == "dns":
            network_name_spec(args.name)
            outcome = ansible_probe(target, operation, timeout, query_name=args.name)
            return {**outcome, "query_name": args.name}
        return ansible_probe(target, operation, timeout)
    return run_cli("sasd-netctl", "network", DESCRIPTIONS, probe, argv, transform, configure, describe=describe)


if __name__ == "__main__":
    sys.exit(main())

