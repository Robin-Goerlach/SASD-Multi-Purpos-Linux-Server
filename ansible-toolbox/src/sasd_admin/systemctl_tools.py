"""Small CPU, memory and process diagnostics sharing one CLI implementation."""
import json
import re
from .cli_common import run_cli
from .remote import RemoteError, ansible_probe

CPU = {
    "info": "CPU topology (lscpu JSON)",
    "load": "Load averages and runnable tasks",
    "usage": "vmstat two samples; second is the interval measurement",
    "sample": "One-second structured CPU, context switch, interrupt and swap rates",
    "pressure": "Linux CPU pressure stall information",
    "io-pressure": "Linux I/O pressure stall information",
    "io-statistics": "Extended I/O statistics; optional sysstat",
    "top": "Processes sorted by lifetime-average CPU percentage",
}
MEMORY = {
    "usage": "RAM and swap in bytes",
    "info": "Kernel memory counters",
    "swap": "Active swap areas",
    "top": "Processes sorted by resident memory",
    "pressure": "Linux memory pressure stall information",
    "oom": "Recent matching kernel journal lines from current boot",
}
PROCESS = {
    "list": "Visible processes without full command-line arguments",
    "count": "Count visible processes",
    "zombies": "Visible processes with zombie state",
    "threads": "Thread counts sorted by process",
    "limits": "System-wide PID, thread and file handle limits/counters",
}


def transform(namespace, command, result):
    data = result.get("data", {})
    if not isinstance(data, dict):
        raise RemoteError("Malformed system probe.")
    if result["exit_code"] != 0:
        if data.get("rc") == 124:
            result.update(status="error", exit_code=6, error="Remote command timed out.")
        return
    if namespace == "cpu" and command == "sample":
        from .cgroupctl import host_sample
        # Clear raw data even if parsing raises.
        result["data"] = {}
        result["data"] = host_sample(data.get("stdout"))
        if not result["data"]["cpu_sample_valid"]:
            result.update(status="failed", exit_code=7, error="CPU counter interval invalid.")
        result["note"] = "One visible procfs interval; swap rates are pages/s, iowait is approximate."
        return
    stdout = data.get("stdout")
    if not isinstance(stdout, str):
        raise RemoteError("Missing native stdout.")
    try:
        if namespace == "cpu" and command == "info":
            records = json.loads(stdout)["lscpu"]
            if not isinstance(records, list) or not all(isinstance(item, dict) for item in records):
                raise ValueError("Invalid lscpu collection")
            data["lscpu"] = records
        elif namespace == "cpu" and command == "load":
            match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)\s+(\d+)/(\d+)\s+(\d+)\s*", stdout)
            if match is None:
                raise ValueError("Invalid loadavg")
            data["load"] = {"one": float(match[1]), "five": float(match[2]),
                            "fifteen": float(match[3]), "runnable": int(match[4]),
                            "entities": int(match[5]), "last_pid": int(match[6])}
        elif namespace == "process" and command == "count":
            lines = stdout.split()
            if not all(token.isascii() and token.isdecimal() for token in lines):
                raise ValueError("Invalid PID list")
            data["count"] = len(lines)
            data.pop("stdout", None)
        elif namespace == "process" and command == "zombies":
            records = []
            for line in stdout.splitlines():
                columns = line.split(None, 3)
                if len(columns) != 4 or not columns[0].isdigit() or not columns[1].isdigit():
                    raise ValueError("Invalid process row")
                pid, ppid, state, name = columns
                if state.startswith("Z"):
                    records.append({"pid": int(pid), "ppid": int(ppid),
                                    "state": state, "command": name})
            data["zombies"] = records
            data.pop("stdout", None)
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        raise RemoteError("Invalid native system probe result.") from exc
    if namespace == "process" or command == "top":
        result["note"] = "Process visibility is account/namespace dependent; absence is not proof."
    if namespace == "cpu" and command == "top":
        result["note"] += " ps CPU percentages are lifetime averages, not an interval sample."
    if namespace == "cpu" and command == "usage":
        result["note"] = "First vmstat sample is since boot; second is the one-second interval."
    if namespace == "memory" and command == "oom":
        result["note"] = "Restricted current-boot journal visibility; no matches do not exclude OOM."


def main_for(program, namespace, descriptions, argv=None, *, describe=False):
    def probe(target, command, timeout):
        return ansible_probe(target, namespace + "." + command, timeout)
    def convert(command, result):
        transform(namespace, command, result)
    return run_cli(program, namespace, descriptions, probe, argv, convert, describe=describe)


def cpu_main(argv=None, *, describe=False):
    return main_for("cpuctl", "cpu", CPU, argv, describe=describe)


def memory_main(argv=None, *, describe=False):
    return main_for("memctl", "memory", MEMORY, argv, describe=describe)


def process_main(argv=None, *, describe=False):
    return main_for("procctl", "process", PROCESS, argv, describe=describe)
