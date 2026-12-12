"""Read-only KVM/libvirt diagnostics through the shared Ansible executor."""
import re
import sys
from .cli_common import run_cli
from .remote import (RemoteError, VM_DOMAIN_QUERIES, VM_URI,
                     ansible_probe, vm_operation_spec)

DESCRIPTIONS = {
    "provider": "Query libvirt/QEMU version through a read-only connection",
    "list": "List visible active and inactive VM names",
    "status": "Observe one VM state and reason",
    "resources": "Observe one VM allocation and state information",
    "cpu": "Observe cumulative CPU and vCPU counters",
    "memory": "Observe available balloon and memory counters",
    "storage": "List virtual disk targets without backend source paths",
    "snapshots": "List known snapshot names, not backup validity",
    "networks": "List visible libvirt networks",
    "pools": "List visible libvirt storage pools",
}


def need(condition):
    if not condition:
        raise RemoteError("Malformed libvirt result; no raw output disclosed.")


def counter(text):
    need(re.fullmatch(r"[0-9]{1,20}", text) is not None)
    value = int(text)
    need(value < (1 << 64))
    return value


def memory_counters(stdout):
    values = {}
    for line in stdout.splitlines():
        if not line.strip():
            continue
        fields = line.split()
        need(len(fields) == 2 and re.fullmatch(r"[a-z_][a-z0-9_]{0,63}", fields[0])
             and fields[0] not in values)
        values[fields[0]] = counter(fields[1])
    return values


def cpu_counters(stdout):
    lines = [line.strip() for line in stdout.splitlines() if line.strip()]
    need(bool(lines) and lines[0].startswith("Domain: "))
    values = {}
    for line in lines[1:]:
        key, sep, value = line.partition("=")
        need(sep and re.fullmatch(r"(?:cpu|vcpu)\.[A-Za-z0-9_.-]{1,100}", key)
             and key not in values)
        # Some newer libvirt statistics can contain a signed unavailable
        # value. Retain the native representation, not a fictional zero.
        need(re.fullmatch(r"-?[0-9]{1,20}", value) is not None)
        number = int(value)
        need(-(1 << 63) <= number < (1 << 64))
        values[key] = number if number >= 0 else None
    return values


def storage_targets(stdout):
    lines = [line.strip() for line in stdout.splitlines() if line.strip()]
    need(len(lines) >= 2 and lines[0].split() == ["Type", "Device", "Target", "Source"]
         and re.fullmatch(r"-+", lines[1]) is not None)
    records = []
    for line in lines[2:]:
        fields = line.split(None, 3)
        need(len(fields) == 4 and all(re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", token)
                                      for token in fields[:3]))
        records.append(dict(zip(("type", "device", "target"), fields[:3])))
    return records


def transform(command, result):
    native = result.get("data", {})
    need(isinstance(native, dict))
    if result["exit_code"] != 0:
        rc = native.get("rc")
        result["data"] = {"rc": rc}
        if rc == 124:
            result.update(status="error", exit_code=6, error="Remote libvirt query timed out.")
        else:
            result["error"] = "Libvirt query failed; check installed virsh, daemon, target and existing read permissions."
        return
    stdout = native.get("stdout")
    need(isinstance(stdout, str))
    data = {"rc": native.get("rc")}
    if command in {"list", "snapshots"}:
        data["names"] = [line for line in stdout.splitlines() if line.strip()]
        need(all(len(line) <= 1024 and all(c.isprintable() for c in line) for line in data["names"]))
    elif command == "storage":
        data["targets"] = storage_targets(stdout)
        result["note"] = "Source paths are deliberately omitted; not a backing-chain, capacity or integrity audit."
    elif command in {"cpu", "memory"}:
        data["counters"] = cpu_counters(stdout) if command == "cpu" else memory_counters(stdout)
        if not data["counters"]:
            result.update(status="not_supported", exit_code=5, error="No usable VM counters returned.")
        result["note"] = ("Cumulative native CPU/vCPU counters, not interval utilization."
                          if command == "cpu" else
                          "Native dommemstat counters; memory sizes generally KiB, counts and timestamps have other units.")
    elif command == "status":
        need(bool(stdout.strip()) and len(stdout.strip()) <= 512
             and all(c.isprintable() for c in stdout.strip()))
        data["observed_state"] = stdout.strip()
    else:
        data["stdout"] = stdout
        need(bool(stdout.strip()))
    result["data"] = data
    result.setdefault("note", "Visible libvirt observations only; no guest/application health or completeness guarantee.")


def execute(target, command, timeout, vm_name=None):
    operation = "vm." + command
    vm_operation_spec(operation, vm_name)
    result = ansible_probe(target, operation, timeout, vm_name=vm_name)
    transform(command, result)
    result["connection"] = VM_URI
    if vm_name is not None:
        result["vm"] = vm_name
    return result


def main(argv=None, *, describe=False):
    def configure(command, parser):
        if command in VM_DOMAIN_QUERIES:
            parser.add_argument("--vm", required=True, metavar="NAME-OR-UUID")
    def probe(target, command, timeout, args):
        return execute(target, command, timeout, getattr(args, "vm", None))
    return run_cli("vmctl", "vm", DESCRIPTIONS, probe, argv, configure=configure, describe=describe)


if __name__ == "__main__":
    sys.exit(main())

