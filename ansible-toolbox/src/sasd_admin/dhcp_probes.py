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
    if len(raw) > 262144 or before.st_size != after.st_size or before.st_mtime_ns != after.st_mtime_ns or before.st_ctime_ns != after.st_ctime_ns:
        raise ValueError()
    return raw.decode("utf-8")
def pool():
    allowed = {"port", "interface", "bind-interfaces", "dhcp-authoritative",
               "dhcp-range", "dhcp-option", "dhcp-leasefile"}
    values = {}
    options = {}
    for line in read(CONFIG).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, sep, value = line.strip().partition("=")
        if key not in allowed:
            raise ValueError()
        if key == "dhcp-option":
            name, comma, data = value.partition(",")
            if not sep or name not in ("option:router", "option:dns-server") or name in options:
                raise ValueError()
            if name == "option:router":
                # The isolated SASD AP intentionally supplies no default gateway.
                if comma:
                    raise ValueError()
                options[name] = []
            else:
                # The rendered profile either suppresses DNS or supplies one IPv4 server.
                if comma:
                    address = ipaddress.IPv4Address(data)
                    if str(address) != data or address.is_unspecified:
                        raise ValueError()
                    options[name] = [str(address)]
                else:
                    options[name] = []
            continue
        if key in values:
            raise ValueError()
        if key in ("bind-interfaces", "dhcp-authoritative"):
            if sep:
                raise ValueError()
        elif not sep:
            raise ValueError()
        values[key] = value
    if (set(values) != allowed - {"dhcp-option"}
            or values["port"] != "0" or values["dhcp-leasefile"] != str(LEASES)
            or set(options) != {"option:router", "option:dns-server"}):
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
    dns = options["option:dns-server"]
    if dns and not network.network_address < ipaddress.IPv4Address(dns[0]) < network.broadcast_address:
        raise ValueError()
    return ({"start": str(start), "end": str(end), "network": str(network),
             "interface": interface},
            {"router_suppressed": True, "dns_servers": dns,
             "bind_interfaces": True, "authoritative": True, "lease_seconds": 43200})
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
        result["pool"], result["options"] = pool()
    if command != "interfaces":
        result["leases"] = leases()
    print(json.dumps(result))
except (OSError, ValueError, KeyError, IndexError):
    raise SystemExit("SASD DHCP evidence absent, inaccessible or unsupported.")
"""
