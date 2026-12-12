"""Native read-only runner for hash-pinned, registered diagnostic playbooks."""
import json
from pathlib import Path
import tempfile
from . import inventory, remote, playbook_catalog
from .playbook_review import REVIEWED, TASKS

RECAP = {"ok","changed","unreachable","failures","skipped","rescued","ignored"}

def approved(identity, blob):
    inventory.require(identity in REVIEWED and playbook_catalog.digest(blob) == REVIEWED[identity],
                      "Playbook is not an execution-reviewed diagnostic version.")
    play = inventory.load_yaml(blob)[0]
    tasks = play["tasks"]
    inventory.require([task.get("name") for task in tasks] == list(TASKS)
                      and play.get("gather_facts") is False,
                      "Unsupported diagnostic task structure.")
    return [(item["label"],item["required"]) for item in tasks[1]["loop"]]

def need(condition):
    if not condition:
        raise remote.RemoteError("Incomplete or inconsistent playbook evidence; output withheld.")

def interpret(report, expected, backend_rc):
    need(isinstance(report,dict) and set(report)=={"plays","valid","hosts","events","probes","recap"}
         and report["valid"] is True and type(report["plays"]) is int and report["plays"]==1
         and report["hosts"]==["sasd_target"])
    recap=report["recap"]
    need(isinstance(recap,dict) and set(recap)==RECAP
         and all(type(value) is int and 0<=value<=4 for value in recap.values()))
    events=report["events"]
    need(isinstance(events,list) and 1<=len(events)<=4
         and all(isinstance(event,dict) and set(event)=={"task","state"} for event in events))
    need([event["task"] for event in events]==list(TASKS[:len(events)])
         and all(event["state"] in {"ok","skipped","failed","unreachable"} for event in events))
    counts={state:sum(event["state"]==state for event in events)
            for state in ("ok","skipped","failed","unreachable")}
    need(recap["ok"]==counts["ok"] and recap["skipped"]==counts["skipped"]
         and recap["failures"]==counts["failed"] and recap["unreachable"]==counts["unreachable"]
         and not any(recap[key] for key in ("changed","rescued","ignored")))
    if recap["unreachable"]:
        need(backend_rc!=0)
        return {"status":"unreachable","exit_code":4,"data":{"recap":recap,"diagnosis_complete":False}}
    if recap["failures"]:
        need(backend_rc!=0)
        return {"status":"failed","exit_code":7,"data":{"recap":recap,"diagnosis_complete":False}}
    need(backend_rc==0 and len(events)==4 and all(event["state"]=="ok" for event in events[:3])
         and events[3]["state"]==("ok" if any(required for _,required in expected) else "skipped"))
    probes=report["probes"]
    need(isinstance(probes,list) and len(probes)==len(expected) and bool(probes))
    for row,(label,required) in zip(probes,expected):
        need(isinstance(row,dict) and set(row)=={"label","required","rc","stdout","stderr_present"}
             and row["label"]==label and row["required"] is required
             and type(row["rc"]) is int and -255<=row["rc"]<=255
             and type(row["stderr_present"]) is bool
             and (isinstance(row["stdout"],str) and len(row["stdout"].encode("utf-8"))<=65536
                  if row["rc"]==0 else row["stdout"] is None))
        need(not required or row["rc"]==0)
    # Optional probe failures are not hidden by a successful Ansible recap.
    complete=all(row["rc"]==0 and not row["stderr_present"] for row in probes)
    code=0 if complete else 6 if any(row["rc"]==124 for row in probes) else 7
    return {"status":"ok" if complete else "partial","exit_code":code,
            "data":{"recap":recap,"probes":probes,"diagnosis_complete":complete}}

def prepare(directory, target, blob, *, host_key=None):
    source=directory/"registered.yml"
    source.write_bytes(blob)
    source.chmod(0o600)
    inv,env=(remote.prepare_ansible(directory,target,host_key=host_key)
             if host_key is not None else remote.prepare_ansible(directory,target))
    inv.write_text(json.dumps({"all":{"children":{"sasd_targets":{"hosts":{"sasd_target":{
        "ansible_host":target["address"],"ansible_user":target["user"],
        "ansible_port":target["port"],"ansible_become":False}}}}}}))
    env["ANSIBLE_STDOUT_CALLBACK"]="sasd_playbook"
    return source,inv,env

def run(target, identity, blob, timeout, envelope, *, host_key=None):
    expected=approved(identity,blob)
    inventory.require(type(timeout) is int and 1<=timeout<=120,"Timeout must be 1..120 seconds.")
    if host_key is not None:
        from .host_pin import decode
        decode(host_key)
    executable=remote.executable("ansible-playbook")
    with tempfile.TemporaryDirectory(prefix="sasd-diagnose-playbook-",
                                     dir="/tmp" if host_key is not None else None) as work:
        directory=Path(work)
        source,inv,env=(prepare(directory,target,blob,host_key=host_key)
                            if host_key is not None else prepare(directory,target,blob))
        envelope.update(dispatch_attempted=True,target_contacted=None,changed=None)
        result=remote.run_process([executable,"-i",str(inv),"-c","ssh","-f","1","-T","5",
                                   "--limit","sasd_target",str(source)],timeout,cwd=directory,env=env)
        envelope.update(backend_rc=result["rc"],duration_ms=result["duration_ms"])
        try:
            raw,info=inventory.read_regular(directory/"result.json")
            need(len(raw)<=512*1024 and info.st_mode & 0o077==0)
            report=json.loads(raw,object_pairs_hook=inventory.unique_json)
        except (OSError,ValueError,RecursionError,inventory.InventoryError) as exc:
            raise remote.RemoteError("Missing or invalid playbook recap; native output withheld.") from exc
        outcome=interpret(report,expected,result["rc"])
        envelope.update(changed=False,target_contacted=True if outcome["status"] in {"ok","partial"} else None)
        return outcome
