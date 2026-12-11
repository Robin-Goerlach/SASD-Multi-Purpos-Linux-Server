"""Shared controller model for DNF and Zypper fixed-path observations."""
import json
from pathlib import Path
import re
from . import inventory, remote, rpm_cache_target as native

IDS={"maintain/filesystem/dnf-cache-cleanup":"dnf",
     "maintain/filesystem/zypper-cache-cleanup":"zypper"}
OPERATIONS={"maintenance.dnf-cache-observe":"dnf",
            "maintenance.zypper-cache-observe":"zypper"}


def need(condition):
    if not condition:
        raise remote.RemoteError("Invalid RPM cache observation; raw evidence withheld.")


def operation_spec(operation):
    inventory.require(operation in OPERATIONS,"Unsupported RPM cache operation.")
    source=Path(native.__file__).read_text(encoding="utf-8")
    inventory.require(0<len(source.encode("utf-8"))<=24576,"Invalid fixed RPM cache probe.")
    return remote.bounded_command("/usr/bin/python3","-IS","-c",source,OPERATIONS[operation],seconds=20)


def decode(raw,provider):
    need(provider in native.PROFILES and isinstance(raw,str) and 0<len(raw)<=4096)
    try:
        data=json.loads(raw,object_pairs_hook=inventory.unique_json)
    except (ValueError,RecursionError,inventory.InventoryError) as exc:
        raise remote.RemoteError("Invalid RPM cache evidence.") from exc
    need(isinstance(data,dict) and type(data.get("schema_version")) is int
         and data["schema_version"]==1 and data.get("provider")==provider
         and isinstance(data.get("state"),str))
    base={"schema_version","provider","state"}
    if data["state"] in {"unsupported","unavailable","layout_blocked"}:
        need(set(data)==base)
        return data
    counts={"package_count","package_allocated_bytes","unexpected_entries",
            "entries_examined","root_available_bytes"}
    extra={provider+"_configuration"}
    need(data["state"]=="observed" and set(data)==base|counts|extra|{
        "root_filesystem","fixed_path_observed","effective_configuration_verified",
        "native_lock_verified","reclaimable_bytes_verified"})
    need(isinstance(data["root_filesystem"],str)
         and re.fullmatch(r"[a-zA-Z0-9_.-]{1,64}",data["root_filesystem"])
         and data["fixed_path_observed"] is True)
    need(all(data[k] is False for k in ("effective_configuration_verified",
             "native_lock_verified","reclaimable_bytes_verified")))
    need(all(type(data[k]) is int and 0<=data[k]<=native.MAX_BYTES for k in counts)
         and data["package_count"]+data["unexpected_entries"]<=data["entries_examined"]<=native.MAX_ENTRIES
         and data["package_allocated_bytes"]%512==0
         and (data["package_count"]>0 or data["package_allocated_bytes"]==0))
    if provider=="dnf":
        config=data["dnf_configuration"]
        need(isinstance(config,dict) and isinstance(config.get("state"),str))
        if config["state"] in {"unavailable","unsupported_launcher"}:
            need(set(config)=={"state"})
        else:
            need(config["state"]=="observed")
            try:
                native.decode_dnf_native(json.dumps({k:v for k,v in config.items() if k!="state"}).encode("ascii"))
            except (ValueError,TypeError,UnicodeError) as exc:
                raise remote.RemoteError("Invalid DNF configuration evidence.") from exc
    else:
        config=data["zypper_configuration"]
        need(isinstance(config,dict) and isinstance(config.get("state"),str))
        if config["state"] in {"unavailable","unsupported_launcher","unreviewed_layers"}:
            need(set(config)=={"state"})
        else:
            flags=native.ZYPP_FLAGS|{"client_settings_present","environment_override_present",
                                     "retention_marker_present","native_version_verified"}
            need(set(config)==flags|{"state","main_source"} and config["state"]=="observed"
                 and config["main_source"] in ("system","vendor")
                 and all(type(config[key]) is bool for key in flags)
                 and config["native_version_verified"] is False)
    return data


def assess(data,constraints):
    need(isinstance(constraints,dict) and set(constraints)=={
        "mount","trigger_max_available_bytes","required_min_available_bytes"}
         and constraints["mount"]=="/"
         and all(type(constraints[k]) is int and 0<=constraints[k]<2**64
                 for k in ("trigger_max_available_bytes","required_min_available_bytes"))
         and constraints["trigger_max_available_bytes"]<constraints["required_min_available_bytes"])
    result={"observation":data,"provider":data["provider"],"decision":"unknown",
            "approval_granted":False,"apply_enabled":False,"execution_enabled":False,
            "effective_configuration_verified":False,"native_lock_verified":False,
            "reclaimable_bytes_verified":False,"verification_passed":None}
    if data["state"]!="observed":
        result["blockers"]=[data["state"]]
        return result
    blockers=[]
    if data["root_filesystem"] not in {"ext4","xfs"}:
        blockers.append("filesystem_not_accepted_for_cleanup")
    if data["unexpected_entries"]:
        blockers.append("unexpected_package_entries")
    if data["provider"]=="dnf":
        config=data["dnf_configuration"]
        if config["state"]!="observed":
            blockers.append("dnf_configuration_"+config["state"])
        else:
            for key in ("main_config_standard","cache_standard","system_cache_standard",
                        "installroot_standard","persistdir_standard","reposdir_standard"):
                if not config[key]:
                    blockers.append("dnf_"+key+"_not_established")
            if config["plugins_enabled"]:
                blockers.append("dnf_plugin_effects_unreviewed")
        result["dnf_library_configuration_observed"]=config["state"]=="observed"
        result["dnf_repository_configuration_verified"]=False
        result["dnf_cli_effective_configuration_verified"]=False
    else:
        config=data["zypper_configuration"]
        if config["state"]!="observed":
            blockers.append("zypper_configuration_"+config["state"])
        else:
            for key in sorted(native.ZYPP_FLAGS):
                if not config[key]:
                    blockers.append("zypper_"+key+"_not_established")
            for key in ("client_settings_present","environment_override_present","retention_marker_present"):
                if config[key]:
                    blockers.append("zypper_"+key)
        result["zypper_static_configuration_observed"]=config["state"]=="observed"
        result["zypper_cli_effective_configuration_verified"]=False
        result["zypper_repository_configuration_verified"]=False
        result["zypper_native_version_verified"]=False
    result.update(blockers=blockers,estimated_visible_allocated_bytes=data["package_allocated_bytes"],
                  required_min_available_bytes=constraints["required_min_available_bytes"])
    if blockers:
        result["decision"]="blocked"
    elif data["root_available_bytes"]>constraints["trigger_max_available_bytes"]:
        result["decision"]="not_needed"
    elif not data["package_allocated_bytes"]:
        result["decision"]="no_visible_allocated_packages"
    else:
        result["decision"]="review_candidate_only"
    return result


def run(target,identity,constraints,timeout,*,host_key):
    inventory.require(identity in IDS,"Unsupported RPM cache playbook.")
    provider=IDS[identity]
    op="maintenance."+provider+"-cache-observe"
    result=remote.ansible_probe(target,op,timeout,host_key=host_key)
    data=result.get("data",{})
    if result["exit_code"]!=0:
        return {"status":"error","exit_code":6 if data.get("rc")==124 else result["exit_code"],
                "data":{"decision":"unknown","approval_granted":False,"apply_enabled":False}}
    need(isinstance(data,dict) and type(data.get("rc")) is int and data["rc"]==0
         and isinstance(data.get("stderr"),str) and not data["stderr"].strip())
    value=assess(decode(data.get("stdout"),provider),constraints)
    value["host_key_verified"]=True
    value["target_readiness"]="observed"
    decision=value["decision"]
    return {"status":"planned" if decision=="review_candidate_only" else
            "not_needed" if decision=="not_needed" else "blocked",
            "exit_code":0 if decision in {"review_candidate_only","not_needed"} else 7,
            "data":value}
