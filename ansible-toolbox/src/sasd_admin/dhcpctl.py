"""SASD dnsmasq DHCPv4 observations, not active DHCP discovery."""
from collections import Counter
import ipaddress
import json
import re
import sys
from . import logctl, svcctl
from .cli_common import run_cli
from .inventory import InventoryError, unique_json
from .remote import RemoteError, ansible_probe

DESCRIPTIONS = {
    "status": "Observe SASD DHCP systemd service",
    "leases": "Read recorded IPv4 leases without client identifiers",
    "pool": "Estimate recorded active lease occupancy in configured SASD pool",
    "expired": "Read expired records still present in lease file",
    "conflicts": "Report duplicate active IPv4 records, not live address conflicts",
    "errors": "Read visible current-boot DHCP warning/error journal entries",
    "interfaces": "Read configured SASD DHCP interface, not effective socket binding",
}

def need(condition):
    if not condition:
        raise RemoteError("Invalid DHCP evidence; no raw data disclosed.")

def report_view(command, raw):
    need(isinstance(raw, str) and len(raw) <= 262144)
    try:
        document = json.loads(raw, object_pairs_hook=unique_json)
        expected = {"observed_epoch"}
        if command in {"pool", "interfaces"}:
            expected.update({"pool", "options"})
        if command != "interfaces":
            expected.add("leases")
        need(isinstance(document, dict) and set(document) == expected)
        now = document["observed_epoch"]
        need(type(now) is int and 0 < now < 10**12)
        rows = document.get("leases", [])
        need(isinstance(rows, list) and len(rows) <= 2048)
        leases = []
        for row in rows:
            need(isinstance(row, dict) and set(row) == {"address", "expiry_epoch"})
            address, expiry = row["address"], row["expiry_epoch"]
            need(isinstance(address, str) and str(ipaddress.IPv4Address(address)) == address
                 and type(expiry) is int and 0 <= expiry < 10**12)
            leases.append({"address": address, "expiry_epoch": expiry,
                           "state": "infinite" if expiry == 0 else "expired" if expiry <= now else "active"})
        active = Counter(row["address"] for row in leases if row["state"] != "expired")
        data = {"observed_epoch": now, "clock_source": "target"}
        if command == "leases":
            data["leases"] = leases
        elif command == "expired":
            data["leases"] = [row for row in leases if row["state"] == "expired"]
        elif command == "conflicts":
            data["duplicate_active_records"] = [{"address": address, "count": count}
                                                  for address, count in sorted(active.items()) if count > 1]
            data["live_conflict_detection_performed"] = False
        else:
            pool = document["pool"]
            need(isinstance(pool, dict) and set(pool) == {"start", "end", "network", "interface"})
            need(all(isinstance(value, str) for value in pool.values()))
            start, end = ipaddress.IPv4Address(pool["start"]), ipaddress.IPv4Address(pool["end"])
            network = ipaddress.IPv4Network(pool["network"])
            need(network.network_address < start <= end < network.broadcast_address
                 and re.fullmatch(r"[A-Za-z0-9_.-]{1,15}", pool["interface"]) is not None)
            options = document["options"]
            need(isinstance(options, dict) and set(options) == {
                "router_suppressed", "dns_servers", "bind_interfaces", "authoritative", "lease_seconds"})
            need(options["router_suppressed"] is True and options["bind_interfaces"] is True
                 and options["authoritative"] is True and type(options["lease_seconds"]) is int
                 and options["lease_seconds"] == 43200)
            dns = options["dns_servers"]
            need(isinstance(dns, list) and len(dns) <= 1)
            for address in dns:
                need(isinstance(address, str) and str(ipaddress.IPv4Address(address)) == address
                     and not ipaddress.IPv4Address(address).is_unspecified
                     and network.network_address < ipaddress.IPv4Address(address) < network.broadcast_address)
            data["configured_pool"] = pool
            data["configured_dhcp_options"] = options
            data["effective_config_verified"] = False
            data["client_options_verified"] = False
            if command == "pool":
                capacity = int(end) - int(start) + 1
                in_pool = {address: count for address, count in active.items()
                           if start <= ipaddress.IPv4Address(address) <= end}
                occupied = len(in_pool)
                data.update(configured_addresses=capacity, recorded_active_addresses=occupied,
                            recorded_occupancy_percent=round(100 * occupied / capacity, 2),
                            addresses_without_active_record=capacity - occupied,
                            recorded_active_addresses_outside_pool=len(active) - occupied,
                            recorded_duplicate_active_addresses=sum(count > 1 for count in active.values()),
                            recorded_expired_rows=sum(row["state"] == "expired" for row in leases),
                            recorded_infinite_rows=sum(row["state"] == "infinite" for row in leases),
                            actual_available_addresses=None)
        return data
    except (ValueError, KeyError, TypeError, RecursionError, InventoryError) as exc:
        raise RemoteError("Invalid DHCP evidence; no raw data disclosed.") from exc

def execute(target, command, timeout):
    if command == "status":
        result = ansible_probe(target, "service.status", timeout, unit="sasd-dhcp.service")
        svcctl.transform("status", result)
        result["unit"] = "sasd-dhcp.service"
        result["note"] = "SASD service state only; no DHCP exchange performed."
        return result
    result = ansible_probe(target, "dhcp." + command, timeout)
    if command == "errors":
        logctl.transform("errors", result)
        result["note"] = logctl.NOTE + " SASD DHCP unit warnings/errors only."
        return result
    native = result.get("data", {})
    if result["exit_code"] != 0:
        rc = native.get("rc") if isinstance(native, dict) else None
        result["data"] = {"rc": rc}
        if rc == 124:
            result.update(status="error", exit_code=6)
        result["error"] = "SASD DHCP evidence absent, inaccessible or unsupported."
        return result
    need(isinstance(native, dict))
    result["data"] = report_view(command, native.get("stdout"))
    result["note"] = ("Recorded SASD dnsmasq IPv4 evidence only; not live allocation, "
                      "actual availability, effective configuration or conflict detection.")
    return result

def main(argv=None, *, describe=False):
    return run_cli("dhcpctl", "dhcp", DESCRIPTIONS, execute, argv, describe=describe)

if __name__ == "__main__":
    sys.exit(main())
