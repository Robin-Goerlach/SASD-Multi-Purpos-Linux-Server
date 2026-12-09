"""Fixed reader for the existing SASD AP IPv4 dnsmasq files."""
DHCP_PROBE = r"""
import ipaddress, json, os, re, stat, sys, time
from pathlib import Path
CONFIG = Path("/etc/sasd-ap/dnsmasq.conf")
LEASES = Path("/var/lib/sasd-ap/dnsmasq.leases")
def read(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode):
            raise ValueError()
        raw = stream.read(262145)
        after = os.fstat(stream.fileno())
    if len(raw) > 262144 or before.st_size != after.st_size or before.st_mtime_ns != after.st_mtime_ns:
        raise ValueError()
    return raw.decode("utf-8")
def pool():
    allowed = {"port", "interface", "bind-interfaces", "dhcp-authoritative",
               "dhcp-range", "dhcp-option", "dhcp-leasefile"}
    values = {}
    for line in read(CONFIG).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, sep, value = line.strip().partition("=")
        if key not in allowed:
            raise ValueError()
        if key == "dhcp-option":
            continue
        if key in values:
            raise ValueError()
        values[key] = value
    if values.get("port") != "0" or values.get("dhcp-leasefile") != str(LEASES):
        raise ValueError()
    interface = values["interface"]
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,15}", interface):
        raise ValueError()
    start, end, mask, duration = values["dhcp-range"].split(",")
    if duration != "12h":
        raise ValueError()
    start, end = ipaddress.IPv4Address(start), ipaddress.IPv4Address(end)
    network = ipaddress.IPv4Network((str(start), mask), strict=False)
    if not network.network_address < start <= end < network.broadcast_address:
        raise ValueError()
    return {"start": str(start), "end": str(end), "network": str(network),
            "interface": interface}
def leases():
    rows = []
    for line in read(LEASES).splitlines():
        if not line.strip():
            continue
        fields = line.split()
        if len(fields) != 5 or not re.fullmatch(r"[0-9]{1,12}", fields[0]):
            raise ValueError()
        rows.append({"address": str(ipaddress.IPv4Address(fields[2])),
                     "expiry_epoch": int(fields[0])})
        if len(rows) > 2048:
            raise ValueError()
    return rows
try:
    command = sys.argv[1]
    result = {"observed_epoch": int(time.time())}
    if command in ("pool", "interfaces"):
        result["pool"] = pool()
    if command != "interfaces":
        result["leases"] = leases()
    print(json.dumps(result))
except (OSError, ValueError, KeyError, IndexError):
    raise SystemExit("SASD DHCP evidence absent, inaccessible or unsupported.")
"""
