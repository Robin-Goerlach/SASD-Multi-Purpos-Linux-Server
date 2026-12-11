"""Registered playbook discovery, validation and read-only diagnosis."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from . import __version__, inventory, remote, playbook_catalog, playbook_runner, maintenance_policy, apt_preflight, apt_privileged, apt_workflow, scratch_workflow, service_recovery, service_privileged, service_postcheck, service_workflow, log_reopen, log_reopen_privileged, rpm_cache_preflight, rpm_cache_privileged, service_activation, service_activation_privileged

DESCRIPTIONS = {
    "list": "List registered playbooks by kind",
    "show": "Show one exact registered ID and content hash",
    "search": "Search registered IDs and descriptions",
    "catalog": "Export the verified local catalog metadata",
    "capabilities": "Report local catalog coverage and diagnostic execution eligibility",
    "validate": "Validate exact playbook and active inventory host locally",
    "syntax": "Run native Ansible syntax-check on isolated copied YAML only",
    "run": "Execute one reviewed diagnostic playbook on one explicitly confirmed host",
    "policy-validate": "Validate the fixed administrator-owned local maintenance policy",
    "policy-check": "Check local maintenance eligibility for one exact host and playbook",
    "precheck": "Observe APT/DNF/Zypper cache, a service state candidate or a deleted-open lab log; no mutation",
    "privileged-precheck": "Request an exact delegated APT, RPM, scratch, service or log check-only helper; no mutation",
    "maintenance-check": "Run combined APT, scratch or service readiness checks; never apply maintenance",
    "postcheck": "Independently observe the reviewed lab service function and stability; no repair",
}

def common_parser():
    parser = inventory.options_parser()
    parser.add_argument("--source-root", metavar="PATH", help="Reviewed ansible-toolbox checkout")
    return parser

def command_parser(common=None):
    common = common_parser() if common is None else common
    parser = argparse.ArgumentParser(prog="playbookctl", parents=[common], allow_abbrev=False,
                                     description=__doc__)
    parser.add_argument("-V", "--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, description in DESCRIPTIONS.items():
        child = commands.add_parser(name, allow_abbrev=False, description=description, help=description)
        if name == "list":
            child.add_argument("--kind", choices=("diagnose", "maintain"))
        elif name == "search":
            child.add_argument("query")
        elif name in {"show", "validate", "syntax", "run", "policy-check", "precheck", "privileged-precheck", "maintenance-check", "postcheck"}:
            child.add_argument("id")
            if name in {"validate", "run", "policy-check", "precheck", "privileged-precheck", "maintenance-check", "postcheck"}:
                child.add_argument("host")
            if name == "run":
                child.add_argument("--confirm-diagnostic", action="store_true", required=True)
                child.add_argument("--timeout", type=int, default=90)
            if name == "precheck":
                child.add_argument("--confirm-precheck", action="store_true", required=True)
                child.add_argument("--timeout", type=int, default=30)
            if name == "privileged-precheck":
                child.add_argument("--confirm-privileged-precheck", action="store_true", required=True)
                child.add_argument("--timeout", type=int, default=45)
            if name == "maintenance-check":
                child.add_argument("--confirm-maintenance-check", action="store_true", required=True)
                child.add_argument("--timeout", type=int, default=120)
            if name == "postcheck":
                child.add_argument("--confirm-postcheck", action="store_true", required=True)
                child.add_argument("--timeout", type=int, default=120)
            if name == "syntax":
                child.add_argument("--timeout", type=int, default=30)
    return parser

def syntax(blob, timeout):
    inventory.require(type(timeout) is int and 1 <= timeout <= 120, "Timeout must be 1..120 seconds.")
    executable = remote.executable("ansible-playbook")
    with tempfile.TemporaryDirectory(prefix="sasd-playbook-syntax-") as work:
        directory = Path(work)
        source = directory / "registered.yml"
        source.write_bytes(blob)
        source.chmod(0o600)
        inv, env = remote.prepare_ansible(directory, {"address":"syntax-only.invalid","user":"ops","port":22})
        # The synthetic host exists only for parsing; no real target is read.
        inv.write_text(json.dumps({"all":{"children":{"sasd_targets":{"hosts":{"sasd_target":{
            "ansible_host":"syntax-only.invalid","ansible_user":"ops","ansible_port":22}}}}}}))
        result = remote.run_process([executable, "-i", str(inv), "--syntax-check", "--limit",
                                     "sasd_target", str(source)], timeout, cwd=directory, env=env)
    if result["rc"] != 0:
        raise remote.RemoteError("Ansible syntax check failed; native output withheld.")
    return {"syntax_passed": True, "backend_rc": result["rc"], "duration_ms": result["duration_ms"],
            "target_readiness": "not_checked", "execution_enabled": False}

def execute(options, args, envelope):
    inventory.require(options.source_root is not None, "Explicit --source-root is required.")
    if args.command not in {"validate", "run", "policy-check", "precheck", "privileged-precheck", "maintenance-check", "postcheck"}:
        inventory.require(all(getattr(options, key) is None for key in ("scope","inventory","profile","provider")),
                          "Inventory options apply only to validate, run and maintenance checks.")
    catalog, blobs = playbook_catalog.load(options.source_root)
    rows = catalog["playbooks"]
    if args.command == "policy-validate":
        grants, digest = maintenance_policy.load(catalog)
        return maintenance_policy.summarize(grants,digest,datetime.now(timezone.utc))
    if args.command == "catalog":
        return catalog
    if args.command == "capabilities":
        return {"registered": len(rows),
                "diagnose": sum(row["kind"] == "diagnose" for row in rows),
                "maintain": sum(row["kind"] == "maintain" for row in rows),
                "execution_enabled": catalog["execution_enabled"],
                "diagnostic_runnable": sum(row["execution_enabled"] for row in rows),
                "maintenance_runnable": 0, "maintenance_policy_check": True,
                "apt_precheck": True, "apt_privileged_precheck": True, "apt_maintenance_check": True, "scratch_privileged_precheck": True,
                "scratch_maintenance_check": True, "service_recovery_precheck": True, "service_privileged_precheck": True, "service_lab_postcheck": True, "service_maintenance_check": True, "deleted_open_log_precheck": True, "deleted_open_log_privileged_precheck": True, "dnf_cache_precheck": True, "zypper_cache_precheck": True, "service_activation_precheck": True, "service_activation_privileged_precheck": True,
                "target_readiness": "not_checked",
                "catalog_sha256": catalog["catalog_sha256"]}
    if args.command == "list":
        return {"playbooks": [row for row in rows if args.kind is None or row["kind"] == args.kind]}
    if args.command == "search":
        words = args.query.casefold().split()
        inventory.require(words and len(args.query) <= 256, "Search query must contain 1..256 characters.")
        return {"playbooks": [row for row in rows if all(
            word in (row["id"]+" "+row["description"]).casefold() for word in words)]}
    row = playbook_catalog.exact(catalog,args.id)
    if args.command == "show":
        return row
    if args.command == "syntax":
        return {"playbook":row, **syntax(blobs[args.id], args.timeout)}
    if args.command in {"validate", "run", "policy-check", "precheck", "privileged-precheck", "maintenance-check", "postcheck"}:
        if options.inventory is not None:
            options.scope = "explicit"
        path = inventory.resolve_path(options)
        target = remote.select_target(path, args.host, required_group="sasd_targets")
        if args.command in {"policy-check","precheck","privileged-precheck", "maintenance-check", "postcheck"}:
            grants, digest = maintenance_policy.load(catalog)
            result = maintenance_policy.evaluate(grants,digest,target,row,os.geteuid(),datetime.now(timezone.utc))
            envelope.update(status="planned" if result["policy_matched"] else "denied",
                            exit_code=0 if result["policy_matched"] else 3,
                            host=args.host,playbook_id=row["id"],playbook_sha256=row["sha256"],
                            catalog_sha256=catalog["catalog_sha256"])
            # The public key is internal transport configuration, not result data.
            host_key = result.pop("_host_key", None)
            if args.command == "policy-check" or not result["policy_matched"]:
                return result
            inventory.require(row["id"] in ({apt_preflight.ID,scratch_workflow.ID,service_recovery.ID,log_reopen.ID,service_activation.ID}|set(rpm_cache_preflight.IDS)), "Unsupported maintenance check.")
            is_activation=row["id"]==service_activation.ID
            inventory.require(not is_activation or args.command in {"precheck","privileged-precheck"}, "Service activation supports read-only prechecks only.")
            is_rpm=row["id"] in rpm_cache_preflight.IDS
            inventory.require(not is_rpm or args.command in {"precheck","privileged-precheck"}, "RPM cache supports read-only prechecks only.")
            is_service=row["id"]==service_recovery.ID
            is_log=row["id"]==log_reopen.ID
            inventory.require(not is_log or args.command in {"precheck","privileged-precheck"}, "Deleted-open log supports read-only prechecks only.")
            inventory.require(args.command!="postcheck" or is_service, "Postcheck supports the lab service only.")
            if args.command=="postcheck":
                service_postcheck.validate_constraints(result["constraints"])
                inventory.require(type(args.timeout) is int and service_postcheck.MIN_TIMEOUT<=args.timeout<=120,
                                  "Service postcheck timeout must be 30..120 seconds.")
            is_scratch=row["id"]==scratch_workflow.ID
            inventory.require(not is_scratch or args.command!="precheck",
                              "Scratch workspace is private; use maintenance-check or privileged-precheck.")
            inventory.require(type(args.timeout) is int and 1<=args.timeout<=120,
                              "Timeout must be 1..120 seconds.")
            from .host_pin import decode
            decode(host_key)
            # Re-read the administrator policy before dispatch. Reject changes,
            # including expiration, rather than automatically using new grants.
            def revalidate():
                inventory.require(remote.select_target(path,args.host,required_group="sasd_targets")==target,
                                  "Maintenance inventory changed before dispatch.")
                fresh_grants, fresh_digest = maintenance_policy.load(catalog)
                fresh = maintenance_policy.evaluate(fresh_grants,fresh_digest,target,row,os.geteuid(),datetime.now(timezone.utc))
                inventory.require(fresh_digest == digest and fresh == {**result,"_host_key":host_key},
                                  "Maintenance policy changed or expired before dispatch.")
            revalidate()
            envelope.update(dispatch_attempted=True,target_contacted=None)
            if is_activation:
                probe=service_activation_privileged.run if args.command=="privileged-precheck" else service_activation.run
                outcome=probe(target,result["constraints"],args.timeout,host_key=host_key)
                revalidate()
            elif is_rpm:
                probe=rpm_cache_privileged.run if args.command=="privileged-precheck" else rpm_cache_preflight.run
                outcome=probe(target,row["id"],result["constraints"],args.timeout,host_key=host_key)
                revalidate()
            elif is_log:
                probe=log_reopen_privileged.run if args.command=="privileged-precheck" else log_reopen.run
                outcome=probe(target,result["constraints"],args.timeout,host_key=host_key)
                revalidate()
            elif args.command=="postcheck":
                outcome=service_postcheck.run(target,result["constraints"],args.timeout,host_key=host_key,revalidate=revalidate)
            elif is_service and args.command=="maintenance-check":
                outcome=service_workflow.check(target,result["constraints"],args.timeout,host_key=host_key,revalidate=revalidate)
            elif is_service:
                probe=service_privileged.run if args.command=="privileged-precheck" else service_recovery.run
                outcome=probe(target,result["constraints"],args.timeout,host_key=host_key)
                revalidate()
            elif args.command=="maintenance-check":
                workflow=scratch_workflow if is_scratch else apt_workflow
                outcome=workflow.check(target,result["constraints"],args.timeout,
                                           host_key=host_key,revalidate=revalidate)
            else:
                probe = (scratch_workflow.privileged if is_scratch else apt_privileged.run
                         if args.command=="privileged-precheck" else apt_preflight.run)
                outcome=probe(target,result["constraints"],args.timeout,host_key=host_key)
            envelope.update(status=outcome["status"],exit_code=outcome["exit_code"])
            readiness=outcome["data"].get("target_readiness",
                        "observed" if "observation" in outcome["data"] else "not_checked")
            if readiness=="observed":
                envelope["target_contacted"]=True
            return {**result,**outcome["data"],"target_readiness":readiness}
        if args.command == "run":
            inventory.require(row["execution_enabled"] and row["kind"]=="diagnose",
                              "Only reviewed diagnostic playbooks may execute; maintenance is disabled.")
            envelope.update(execution_enabled=True, playbook_id=row["id"], host=args.host,
                            playbook_sha256=row["sha256"],catalog_sha256=catalog["catalog_sha256"])
            outcome=playbook_runner.run(target,args.id,blobs[args.id],args.timeout,envelope)
            envelope.update(status=outcome["status"],exit_code=outcome["exit_code"])
            return {**outcome["data"],"verification_passed":None,"health_verified":False}
        return {"playbook":row, "host":args.host, "local_validation_passed":True,
                "target_readiness":"not_checked", "verification_passed":None,
                "execution_enabled":False, "approval_granted":False,
                "catalog_sha256":catalog["catalog_sha256"]}
    raise remote.RemoteError("Unknown local playbook command.")

def main(argv=None):
    common = common_parser()
    options, rest = common.parse_known_args(argv)
    args = command_parser(common).parse_args(rest)
    started=time.monotonic()
    result = {"schema_version":1,"toolbox_version":__version__,"tool_id":"playbook."+args.command,
              "execution_mode":"diagnostic" if args.command=="run" else "maintenance-postcheck" if args.command=="postcheck" else "maintenance-readiness" if args.command=="maintenance-check" else "maintenance-privileged-precheck" if args.command=="privileged-precheck" else "maintenance-precheck" if args.command=="precheck" else "local-syntax" if args.command=="syntax" else "local-only",
              "target_contacted":False,"changed":False,"execution_enabled":False,
              "dispatch_attempted":False,"request_id":str(uuid.uuid4()),
              "started_at_utc":datetime.now(timezone.utc).isoformat()}
    try:
        result.update(status="ok",exit_code=0)
        result["data"]=execute(options,args,result)
        if args.command=="validate":
            result["status"]="planned"
    except inventory.InventoryError as exc:
        result.update(status="error",exit_code=3,error=str(exc),data={})
    except remote.RemoteError as exc:
        result.update(status="error",exit_code=exc.code,error=str(exc),data={})
    except OSError:
        result.update(status="error",exit_code=5,error="Local source or prerequisite unavailable.",data={})
    result["finished_at_utc"]=datetime.now(timezone.utc).isoformat()
    result["elapsed_ms"]=round((time.monotonic()-started)*1000)
    print(json.dumps(result,ensure_ascii=True,indent=None if options.format=="json" else 2))
    return result["exit_code"]

if __name__=="__main__":
    sys.exit(main())
