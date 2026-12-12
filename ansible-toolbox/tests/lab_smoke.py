#!/usr/bin/env python3
"""Explicit single-disposable-host smoke test; not run automatically in CI."""
import argparse
import json
import os
from pathlib import Path
import tempfile
import sys
from sasd_admin import remote

STEPS = (
    ("hostctl", "ssh-check", "host.ssh-check"),
    ("hostctl", "ping", "host.ping"),
    ("hostctl", "facts", "host.facts"),
    ("hostctl", "uptime", "host.uptime"),
    ("diskctl", "usage", "disk.usage"),
    ("diskctl", "mounts", "disk.mounts"),
    ("cpuctl", "sample", "cpu.sample"),
    ("memctl", "usage", "memory.usage"),
    ("svcctl", "list", "service.list"),
)

def valid_result(data, rc, identity, host, preview):
    return (isinstance(data, dict) and rc == 0 and
            data.get("schema_version") == 1 and data.get("exit_code") == 0 and
            data.get("tool_id") == identity and data.get("host") == host and
            data.get("changed") is False and
            data.get("execution_mode") == ("preview" if preview else "execute") and
            data.get("probe_invoked") is (not preview) and
            data.get("status") == ("planned" if preview else "ok") and
            isinstance(data.get("data"), dict) and
            (not preview or (data["data"].get("local_validation_passed") is True
                             and "verification_passed" in data["data"]
                             and data["data"]["verification_passed"] is None)))

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument("--inventory",type=Path,required=True)
    parser.add_argument("--host",required=True)
    parser.add_argument("--confirm-disposable-lab",action="store_true",required=True)
    args=parser.parse_args(argv)
    # This is intentionally a separate, manually invoked test. Resolve
    # once before any probe and reject invalid/disabled/group targets.
    try:
        if not args.inventory.is_absolute() or not args.inventory.is_file():
            raise ValueError("Explicit absolute inventory file required.")
        remote.select_target(args.inventory,args.host)
    except (ValueError,OSError,remote.InventoryError) as exc:
        print("Invalid lab target: "+str(exc),file=sys.stderr)
        return 3
    folder=Path(tempfile.mkdtemp(prefix="sasd-lab-smoke-"))
    print("Private local evidence directory:",folder,flush=True)
    # Run every preview before allowing the first live operation.
    for preview in (True,False):
        for tool,command,identity in STEPS:
            name=("preview-" if preview else "live-")+identity+".json"
            try:
                executable=remote.executable(tool)
                argv=[executable,command,args.host,"-i",str(args.inventory),
                      "--format","json","--timeout","30"]
                if preview:
                    argv.append("--dry-run")
                result=remote.run_process(argv,40)
                data=json.loads(result["stdout"])
                fd=os.open(folder/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                with os.fdopen(fd,"w",encoding="utf-8") as stream:
                    json.dump(data,stream,ensure_ascii=True,allow_nan=False)
                if not valid_result(data,result["rc"],identity,args.host,preview):
                    print(name+": failed or unexpected result; stop.",file=sys.stderr)
                    return 7
                print(name+": passed",flush=True)
            except (OSError,ValueError,TypeError,remote.RemoteError):
                print(name+": execution or evidence failure; stop.",file=sys.stderr)
                return 7
    print("Baseline smoke passed. Full lab acceptance remains separate.")
    return 0

if __name__=="__main__":
    sys.exit(main())
