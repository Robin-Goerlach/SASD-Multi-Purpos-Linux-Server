"""H15 policy-pinned read-only candidate for one exact lab log."""
import json
from pathlib import Path
from . import inventory, remote, log_reopen_probe as probe

ID="maintain/logging/deleted-open-log"
OPERATION="maintenance.deleted-open-log-observe"
UNIT=probe.UNIT
MAX_BYTES=probe.MAX_BYTES


def validate_constraints(constraints):
    inventory.require(isinstance(constraints,dict) and set(constraints)==
                      {"unit","action","minimum_allocated_bytes"}
                      and constraints["unit"]==UNIT and constraints["action"]=="reopen-log"
                      and type(constraints["minimum_allocated_bytes"]) is int
                      and 1<=constraints["minimum_allocated_bytes"]<=MAX_BYTES,
                      "Unsupported deleted-open log constraints.")


def operation_spec():
    source=Path(probe.__file__).read_text(encoding="utf-8")
    inventory.require(0<len(source)<=16384,"Invalid fixed log probe source.")
    return remote.bounded_command("/usr/bin/python3","-IS","-c",source,seconds=20)


def need(condition):
    if not condition:
        raise remote.RemoteError("Invalid deleted-open log evidence.")


def interpret(raw,constraints):
    validate_constraints(constraints)
    need(isinstance(raw,str) and 0<len(raw)<=4096)
    try:
        report=json.loads(raw,object_pairs_hook=inventory.unique_json)
    except (ValueError,TypeError,RecursionError,inventory.InventoryError) as exc:
        raise remote.RemoteError("Invalid deleted-open log evidence.") from exc
    need(isinstance(report,dict) and type(report.get("schema_version")) is int
         and report["schema_version"]==1 and report.get("unit")==UNIT
         and type(report.get("observation_complete")) is bool)
    base={"decision":"unknown","unit":UNIT,"approval_granted":False,
          "execution_enabled":False,"apply_enabled":False,
          "verification_passed":None,"reclaimable_bytes_verified":False,
          "target_readiness":"observed","host_key_verified":True,
          "all_holders_verified":False,"mutation_attempted":False}
    if not report["observation_complete"]:
        need(set(report)=={"schema_version","unit","observation_complete"})
        return {"status":"error","exit_code":7,"data":{**base,"observation_complete":False}}
    need(set(report)=={"schema_version","unit","observation_complete",
                       "matching_descriptors","unique_unlinked_files","logical_bytes","allocated_bytes"})
    descriptors,files,logical,allocated=(report[k] for k in ("matching_descriptors",
                 "unique_unlinked_files","logical_bytes","allocated_bytes"))
    need(all(type(v) is int for v in (descriptors,files,logical,allocated))
         and 0<=files<=descriptors<=probe.MAX_FDS
         and 0<=logical<=MAX_BYTES and 0<=allocated<=MAX_BYTES and allocated%512==0
         and ((descriptors==0 and files==0 and logical==allocated==0) or files>0))
    candidate=files>0 and allocated>=constraints["minimum_allocated_bytes"]
    return {"status":"planned" if candidate else "not_needed","exit_code":0,
            "data":{**base,**report,"decision":"candidate_only" if candidate else
                    "no_matching_allocation_observed"}}


def run(target,constraints,timeout,*,host_key):
    validate_constraints(constraints)
    result=remote.ansible_probe(target,OPERATION,timeout,host_key=host_key)
    data=result.get("data",{})
    if result["exit_code"]!=0:
        return {"status":"error","exit_code":6 if data.get("rc")==124 else result["exit_code"],
                "data":{"decision":"unknown","observation_complete":False,
                        "execution_enabled":False,"approval_granted":False}}
    need(type(data.get("rc")) is int and data["rc"]==0 and
         isinstance(data.get("stderr"),str) and not data["stderr"].strip())
    return interpret(data.get("stdout"),constraints)
