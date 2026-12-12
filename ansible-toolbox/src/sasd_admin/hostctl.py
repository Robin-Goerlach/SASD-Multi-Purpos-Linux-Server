"""Read-only host connectivity and facts CLI."""
import sys

from .cli_common import run_cli
from .remote import ansible_probe, local_probe

LOCAL = ("dns", "tcp", "reachability", "ssh-check")
DESCRIPTIONS = {
    "dns": "Resolve the configured target from the controller",
    "tcp": "Check the configured SSH port",
    "reachability": "Check the configured SSH port (not ICMP)",
    "ssh-check": "Test authenticated SSH and known host key",
    "ping": "Test Ansible module execution",
    "facts": "Gather selected system facts",
    "uptime": "Show uptime and load",
    "kernel": "Show kernel version",
}


def main(argv=None, *, describe=False):
    def probe(target, command, timeout):
        backend = local_probe if command in LOCAL else ansible_probe
        return backend(target, command, timeout)
    return run_cli("hostctl", "host", DESCRIPTIONS, probe, argv, describe=describe)


if __name__ == "__main__":
    sys.exit(main())

