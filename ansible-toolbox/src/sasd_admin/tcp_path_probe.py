"""One Linux TCP connection constrained to a literal source and device."""
import ipaddress
import json
import re
import socket
import sys


class ProbeError(Exception):
    def __init__(self, code):
        self.code = code


def parameters(destination, source, interface):
    """Pure validation, shared with the controller preview."""
    if not isinstance(interface, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,14}", interface):
        raise ValueError("An exact conventional interface name is required.")
    addresses = []
    for value in (destination, source):
        if not isinstance(value, str) or "%" in value:
            raise ValueError("Literal unscoped IP addresses required.")
        address = ipaddress.ip_address(value)
        if (address.is_unspecified or address.is_multicast or address.is_link_local
                or getattr(address, "ipv4_mapped", None) is not None
                or str(address) == "255.255.255.255"):
            raise ValueError("Unsupported address for a bound TCP probe.")
        addresses.append(address)
    if addresses[0].version != addresses[1].version:
        raise ValueError("Source and destination address families must match.")
    return str(addresses[0]), str(addresses[1]), interface


def observe(destination, source, interface, port):
    destination, source, interface = parameters(destination, source, interface)
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("Invalid port.")
    option = getattr(socket, "SO_BINDTODEVICE", None)
    if option is None or not sys.platform.startswith("linux"):
        raise ProbeError(5)
    ipv6 = ipaddress.ip_address(destination).version == 6
    family = socket.AF_INET6 if ipv6 else socket.AF_INET
    device = interface.encode("ascii") + b"\x00"
    try:
        connection = socket.socket(family, socket.SOCK_STREAM)
    except OSError as exc:
        raise ProbeError(5) from exc
    with connection:
        try:
            connection.settimeout(5)
            if ipv6:
                connection.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
            connection.setsockopt(socket.SOL_SOCKET, option, device)
            if connection.getsockopt(socket.SOL_SOCKET, option, 16) != device:
                raise ProbeError(5)
            connection.bind((source, 0))
        except OSError as exc:
            raise ProbeError(5) from exc
        try:
            connection.connect((destination, port))
        except socket.timeout as exc:
            raise ProbeError(6) from exc
        except OSError as exc:
            raise ProbeError(4) from exc
        try:
            local = connection.getsockname()
            peer = connection.getpeername()
            if (str(ipaddress.ip_address(local[0])) != source
                    or str(ipaddress.ip_address(peer[0])) != destination
                    or peer[1] != port
                    or connection.getsockopt(socket.SOL_SOCKET, option, 16) != device):
                raise ProbeError(7)
        except (OSError, ValueError) as exc:
            raise ProbeError(7) from exc
    return {"source_address": source, "peer": destination, "port": port,
            "interface": interface, "device_bound": True}


def main(argv):
    try:
        if len(argv) != 4:
            return 7
        destination, source, interface, port = argv
        data = observe(destination, source, interface, int(port))
    except ValueError:
        return 7
    except ProbeError as exc:
        return exc.code
    print(json.dumps(data, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
