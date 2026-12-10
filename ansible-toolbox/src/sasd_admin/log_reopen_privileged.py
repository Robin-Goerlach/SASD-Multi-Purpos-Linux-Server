"""Controller validation of H15 delegated observation, no apply."""
import hashlib
import json
import re
from . import inventory, remote, log_reopen as log, log_reopen_helper as helper, log_reopen_bundle as bundle, log_reopen_holders as holders

SHA=re.compile(r"[0-9a-f]{64}\Z")
need=log.need


def validate_holder_report(value,observation):
    """Check cross-field consistency; never infer complete kernel coverage."""
    need(isinstance(value,dict) and value.get("scope")==holders.SCOPE)
    if observation["unique_unlinked_files"]==0:
        need(value=={"scope":holders.SCOPE,"scan_status":"not_needed_no_matching_inode"})
        return False
    need(set(value)=={"scope","scan_status","observed_process_count","holder_process_count",
                      "main_fd_count","other_fd_count","main_mapping_count","other_mapping_count",
                      "snapshot_unchanged"} and value["scan_status"]=="observed"
         and value["snapshot_unchanged"] is True)
    p,h,f,o,m,n=(value[k] for k in ("observed_process_count","holder_process_count",
              "main_fd_count","other_fd_count","main_mapping_count","other_mapping_count"))
    need(all(type(v) is int for v in (p,h,f,o,m,n))
         and 1<=h<=p<=holders.MAX_PROCESSES
         and f==observation["matching_descriptors"] and f>0
         and 0<=o and f+o<=holders.MAX_TOTAL_FDS
         and 0<=m and 0<=n and m+n<=holders.MAX_TOTAL_MAP_ROWS
         and (h==1)==(o+n==0) and h-1<=o+n)
    return o+m+n>0


def interpret(raw,target,constraints):
    log.validate_constraints(constraints)
    need(isinstance(raw,str) and 0<len(raw)<=8192)
    try:
        report=json.loads(raw,object_pairs_hook=inventory.unique_json)
    except (ValueError,TypeError,RecursionError,inventory.InventoryError) as exc:
        raise remote.RemoteError("Invalid delegated log evidence.") from exc
    need(isinstance(report,dict) and set(report)=={
        "schema_version","helper_version","operation","changed","apply_enabled",
        "approval_granted","caller_identity_verified","verification_passed",
        "data","status","caller_account","helper_sha256","exit_code"})
    digest=hashlib.sha256(bundle.build()).hexdigest()
    need(type(report["schema_version"]) is int and report["schema_version"]==1
         and report["helper_version"]==helper.VERSION and report["operation"]=="log-reopen-check"
         and report["changed"] is False and report["apply_enabled"] is False
         and report["approval_granted"] is False and report["verification_passed"] is None
         and report["caller_identity_verified"] is True and report["caller_account"]==target["user"]
         and report["helper_sha256"]==digest and report["status"]=="observed"
         and type(report["exit_code"]) is int and report["exit_code"]==0)
    data=report["data"]
    need(isinstance(data,dict) and set(data)=={
        "unit","action","minimum_allocated_bytes","target_policy_sha256","target_policy_current",
        "fixture_files_match","manager_configuration_verified","all_holders_verified","observation","holder_observation"})
    need(data["unit"]==constraints["unit"] and data["action"]==constraints["action"]
         and type(data["minimum_allocated_bytes"]) is int
         and data["minimum_allocated_bytes"]==constraints["minimum_allocated_bytes"]
         and isinstance(data["target_policy_sha256"],str) and SHA.fullmatch(data["target_policy_sha256"])
         and data["target_policy_current"] is True and data["fixture_files_match"] is True
         and data["manager_configuration_verified"] is False and data["all_holders_verified"] is False
         and isinstance(data["observation"],dict) and data["observation"].get("observation_complete") is True)
    outcome=log.interpret(json.dumps(data["observation"]),constraints)
    additional=validate_holder_report(data["holder_observation"],data["observation"])
    if additional and outcome["data"]["decision"]=="candidate_only":
        outcome.update(status="blocked",exit_code=7)
        outcome["data"]["decision"]="additional_references_observed"
    outcome["data"].update(holder_observation=data["holder_observation"],
        additional_references_observed=additional,target_policy_sha256=data["target_policy_sha256"],
        target_policy_current=True,fixture_files_match=True,manager_configuration_verified=False,
        helper_digest_matched=True,helper_sha256=digest,caller_identity_verified=True,
        privileged_check_completed=True,privileges_verified=False,preconditions_verified=False)
    return outcome


def run(target,constraints,timeout,*,host_key):
    log.validate_constraints(constraints)
    result=remote.ansible_probe(target,helper.OPERATION,timeout,host_key=host_key)
    data=result.get("data",{})
    if result["exit_code"]!=0:
        return {"status":"error","exit_code":6 if data.get("rc") in (6,124) else result["exit_code"],
                "data":{"decision":"unknown","privileged_check_completed":False,
                        "execution_enabled":False,"approval_granted":False,"apply_enabled":False}}
    need(isinstance(data,dict) and type(data.get("rc")) is int and data["rc"]==0
         and isinstance(data.get("stderr"),str) and not data["stderr"].strip())
    return interpret(data.get("stdout"),target,constraints)
