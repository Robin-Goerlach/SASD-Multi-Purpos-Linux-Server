"""Fixed target-side APT cache observation and conservative controller decision.

No sudo, deletion, package changes, lock acquisition or shell evaluation.
The embedded program is invoked only by the internal maintenance probe.
"""
import json
from . import inventory, remote

ID = "maintain/filesystem/apt-cache-cleanup"
FIELDS = {"state", "root_available_bytes", "root_filesystem", "standard_cache",
          "same_root_mount", "writable_mount", "trusted_cache_directory",
          "package_count", "package_allocated_bytes", "unexpected_entries",
          "partial_inspected"}

# The installed source is shared with the separately reviewed target helper.
# Do not transfer the root-only section to the non-root Ansible probe.
from pathlib import Path
_SOURCE = Path(__file__).with_name("apt_target.py").read_text(encoding="utf-8")
_PREFIX, _MARKER, _REST = _SOURCE.partition("# SASD_ROOT_CHECK_SECTION")
if not _MARKER:
    raise RuntimeError("Missing APT target source boundary")
TARGET = _PREFIX + "\nif __name__==\"__main__\":\n    try:\n        print(json.dumps(observe(),ensure_ascii=True))\n    except (OSError,ValueError,UnicodeError,OverflowError):\n        print('{\"state\":\"unavailable\"}')\n"



def need(condition):
    if not condition:
        raise remote.RemoteError("Invalid APT preflight evidence; raw output withheld.")


def decode(raw):
    need(isinstance(raw,str) and 0<len(raw)<=16384)
    try:
        data=json.loads(raw,object_pairs_hook=inventory.unique_json)
    except (ValueError,RecursionError,inventory.InventoryError) as exc:
        raise remote.RemoteError("Invalid APT preflight evidence.") from exc
    need(isinstance(data,dict) and isinstance(data.get("state"),str))
    if data["state"] in {"unsupported","unavailable"}:
        need(set(data)=={"state"})
        return data
    need(set(data)==FIELDS and data["state"]=="observed")
    need(isinstance(data["root_filesystem"],str) and 0<len(data["root_filesystem"])<=64
         and data["root_filesystem"].isascii() and data["root_filesystem"].isprintable())
    for key in ("standard_cache","same_root_mount","writable_mount","trusted_cache_directory","partial_inspected"):
        need(type(data[key]) is bool)
    for key in ("root_available_bytes","package_allocated_bytes","package_count","unexpected_entries"):
        need(type(data[key]) is int and 0<=data[key]<2**64)
    need(data["package_count"]+data["unexpected_entries"]<=4096
         and data["partial_inspected"] is False
         and (data["package_count"]!=0 or data["package_allocated_bytes"]==0))
    return data


def assess(data, constraints):
    """Observation classification, not authorization or a cleanup promise."""
    if data["state"]!="observed":
        return {"decision":"unknown","blockers":[data["state"]],"observation":data}
    blockers=[]
    if data["root_filesystem"] not in {"ext4","xfs"}:
        blockers.append("unsupported_root_filesystem")
    for key in ("standard_cache","same_root_mount","writable_mount","trusted_cache_directory"):
        if not data[key]:
            blockers.append(key+"_not_established")
    if data["unexpected_entries"]:
        blockers.append("unexpected_cache_entries")
    if blockers:
        decision="blocked"
    elif data["root_available_bytes"]>constraints["trigger_max_available_bytes"]:
        decision="not_needed"
    elif data["package_count"]==0 or data["package_allocated_bytes"]==0:
        decision="no_visible_reclaimable_packages"
    else:
        decision="candidate"
    return {"decision":decision,"blockers":blockers,"observation":data,
            "required_min_available_bytes":constraints["required_min_available_bytes"],
            "estimated_visible_allocated_bytes":data["package_allocated_bytes"],
            "reclaimable_bytes_verified":False}


def run(target, constraints, timeout, *, host_key):
    result=remote.ansible_probe(target,"maintenance.apt-preflight",timeout,host_key=host_key)
    if result["exit_code"]!=0:
        code=6 if result.get("data",{}).get("rc")==124 else result["exit_code"]
        return {"status":"error","exit_code":code,"data":{"decision":"unknown","blockers":["probe_failed"]}}
    native=result.get("data",{})
    need(isinstance(native,dict) and isinstance(native.get("stderr",""),str))
    if native.get("stderr","").strip():
        return {"status":"error","exit_code":7,"data":{"decision":"unknown","blockers":["native_warning"]}}
    data=assess(decode(native.get("stdout")),constraints)
    data["host_key_verified"]=True
    decision=data["decision"]
    return {"status":"planned" if decision=="candidate" else "not_needed" if decision=="not_needed" else "blocked",
            "exit_code":0 if decision in {"candidate","not_needed"} else 5 if decision=="unknown" else 7,
            "data":data}


def postcondition(before, after, required_minimum, native_completed):
    """Pure future result classification; no proof of causality or execution."""
    for value in (before,after,required_minimum):
        need(type(value) is int and 0<=value<2**64)
    need(type(native_completed) is bool)
    return {"observed_delta_bytes":after-before,"condition_met":after>=required_minimum,
            "native_completed":native_completed,
            "result":"unknown" if not native_completed else "condition_met" if after>=required_minimum
                     else "no_improvement" if after<=before else "insufficient_improvement"}
