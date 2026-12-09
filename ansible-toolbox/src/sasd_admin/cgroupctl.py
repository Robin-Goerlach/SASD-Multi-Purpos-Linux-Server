"""Cgroup v2 observations and host interval calculations."""
import json
import re
import sys
from .cli_common import run_cli
from .cgroup_probes import CG_FIELDS
from .remote import RemoteError, ansible_probe, cgroup_operation_spec, valid_cgroup

DESCRIPTIONS = {
    "info": "Visible cgroup v2 controllers and type",
    "list": "Bounded list of visible cgroup paths",
    "tree": "Bounded hierarchy with parent paths",
    "cpu": "CPU accounting, throttling counters and local quota",
    "memory": "Memory and swap accounting",
    "io": "Per-device I/O accounting",
    "pids": "Task count and local PID limit",
    "limits": "Configured local resource limits",
    "pressure": "CPU, memory and I/O pressure stall information",
    "events": "Cgroup and controller events",
    "oom": "Memory OOM event counters",
}
SINGLE = {"cpu.weight", "memory.current", "memory.peak", "memory.swap.current",
          "memory.min", "memory.low", "memory.high", "memory.max", "memory.swap.max",
          "pids.current", "pids.max", "memory.oom.group"}
KEYED = {"cpu.stat", "memory.stat", "pids.events", "cgroup.events",
         "memory.events", "memory.events.local"}

def need(condition):
    if not condition:
        raise RemoteError("Malformed resource observation; raw data withheld.")

def unsigned(value):
    return type(value) is int and 0 <= value < 1<<64

def number(value, allow_max=False):
    if allow_max and value == "max":
        return "max"
    need(re.fullmatch(r"[0-9]{1,20}", value) is not None)
    integer = int(value)
    need(unsigned(integer))
    return integer

def unique(pairs):
    result = {}
    for key, value in pairs:
        need(key not in result)
        result[key] = value
    return result

def decode(raw):
    need(isinstance(raw, str) and 0 < len(raw) <= 524288)
    try:
        return json.loads(raw, object_pairs_hook=unique)
    except (ValueError, RecursionError) as exc:
        raise RemoteError("Invalid resource report.") from exc

def field_value(key, raw):
    if raw is None:
        return None
    need(isinstance(raw, str) and len(raw) <= 16384
         and all(c.isprintable() or c in "\n\t" for c in raw))
    if key in SINGLE:
        return number(raw, key in {"memory.high","memory.max","memory.swap.max","pids.max"})
    if key == "cpu.max":
        parts = raw.split()
        need(len(parts) == 2)
        quota, period = number(parts[0], True), number(parts[1])
        need(period > 0)
        return {"quota_usec":quota, "period_usec":period}
    if key in KEYED:
        rows = {}
        for line in raw.splitlines():
            parts = line.split()
            need(len(parts)==2 and re.fullmatch(r"[a-zA-Z0-9_]+",parts[0]) and parts[0] not in rows)
            rows[parts[0]] = number(parts[1])
        return rows
    if key in {"cgroup.controllers","cgroup.subtree_control"}:
        parts = raw.split()
        need(all(re.fullmatch(r"[a-z0-9_]+",part) for part in parts))
        return parts
    if key == "cgroup.type":
        need(raw in {"domain","domain threaded","domain invalid","threaded"})
        return raw
    # Native PSI and device-keyed I/O formats are retained with units
    # intact; no implicit zero or unsupported rate calculation.
    return raw

def execute(target, command, timeout, group):
    cgroup_operation_spec("cgroup."+command,group)
    result = ansible_probe(target,"cgroup."+command,timeout,cgroup=group)
    native = result.get("data",{})
    need(isinstance(native,dict))
    if result["exit_code"] != 0:
        rc=native.get("rc")
        result["data"]={"rc":rc}
        if rc==124:
            result.update(status="error",exit_code=6)
        result["error"]="Cgroup observation failed."
        return result
    report=decode(native.get("stdout"))
    need(isinstance(report,dict))
    state=report.get("state")
    result["cgroup"]=group
    if state in ("unsupported","failed"):
        need(set(report)=={"state"})
        result.update(status="not_supported" if state=="unsupported" else "failed",
                      exit_code=5 if state=="unsupported" else 7,data={},
                      error="Visible cgroup v2 hierarchy or selected group unavailable.")
        return result
    need(state=="ok")
    if command in {"list","tree"}:
        need(set(report)=={"state","paths","truncated"} and type(report["truncated"]) is bool)
        paths=report["paths"]
        need(isinstance(paths,list) and 1<=len(paths)<=256
             and all(valid_cgroup(path) and (group=="/" or path==group or path.startswith(group+"/"))
                     for path in paths) and len(set(paths))==len(paths) and group in paths)
        data={"paths":paths,"truncated":report["truncated"]}
        if command=="tree":
            data["nodes"]=[{"path":path,"parent":None if path==group else path.rsplit("/",1)[0] or "/"}
                           for path in paths]
        if report["truncated"]:
            result.update(status="failed",exit_code=7,error="Hierarchy listing truncated.")
    else:
        need(set(report)=={"state","fields"} and isinstance(report["fields"],dict)
             and set(report["fields"])==set(CG_FIELDS[command]))
        fields={key:field_value(key,value) for key,value in report["fields"].items()}
        data={"fields":fields,"missing_fields":[key for key,value in fields.items() if value is None]}
        if all(value is None for value in fields.values()):
            result.update(status="not_supported",exit_code=5,error="No selected attributes exposed.")
    result["data"]=data
    result["note"]="Visible cgroup v2 namespace only; local limits are not effective ancestor limits. No health verdict."
    return result

def host_sample(raw):
    report=decode(raw)
    need(isinstance(report,dict) and set(report)=={"elapsed_ns","first","second"}
         and unsigned(report["elapsed_ns"]) and report["elapsed_ns"]>0)
    keys={"cpu_ticks","ctxt","intr","processes","procs_running","procs_blocked",
          "pswpin","pswpout","pgmajfault"}
    first,second=report["first"],report["second"]
    for row in (first,second):
        need(isinstance(row,dict) and set(row)<=keys and "cpu_ticks" in row)
        need(isinstance(row["cpu_ticks"],list) and len(row["cpu_ticks"])==8
             and all(unsigned(v) for v in row["cpu_ticks"]))
        need(all(unsigned(value) for key,value in row.items() if key!="cpu_ticks"))
    delta=[b-a for a,b in zip(first["cpu_ticks"],second["cpu_ticks"])]
    # iowait can decrease. CPU hotplug/reset can also invalidate a sample.
    valid=all(v>=0 for v in delta) and sum(delta)>0
    cpu_names=("user","nice","system","idle","iowait","irq","softirq","steal")
    percentages={key:round(100*value/sum(delta),2) for key,value in zip(cpu_names,delta)} if valid else None
    counters={}
    seconds=report["elapsed_ns"]/1e9
    for key in ("ctxt","intr","processes","pswpin","pswpout","pgmajfault"):
        a,b=first.get(key),second.get(key)
        counters[key]=round((b-a)/seconds,2) if a is not None and b is not None and b>=a else None
    return {"elapsed_seconds":seconds,"cpu_percent":percentages,"cpu_sample_valid":valid,
            "rates_per_second":counters,"runnable":second.get("procs_running"),
            "blocked":second.get("procs_blocked")}

def main(argv=None, *, describe=False):
    def configure(command,parser):
        parser.add_argument("--group",default="/",help="Exact path in visible cgroup hierarchy")
    def probe(target,command,timeout,args):
        return execute(target,command,timeout,args.group)
    return run_cli("cgroupctl","cgroup",DESCRIPTIONS,probe,argv,configure=configure, describe=describe)

if __name__=="__main__":
    sys.exit(main())
