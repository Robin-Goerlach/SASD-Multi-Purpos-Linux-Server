"""H14 internal lab-only effective manager review and native read adapter.

No CLI, remote operation, sudo rule, start, or apply authorization.
Selected systemd 252 properties are checked conservatively; the actual
Bookworm property contract and implicit dependencies require VM acceptance.
Raw configuration, command lines and dependency names are never reported.
"""
import math
import os
import re
import sys
import time
from pathlib import Path
from . import apt_target as trust, remote, service_helper, service_lab_review as disk
from . import service_postcheck as post

UNIT = post.LAB_UNIT
MODE_PATH = "/run/sasd-recovery-lab/mode"
MAX_OUTPUT = 16384
REVIEW_TIMEOUT = 45
SYSTEMCTL = service_helper.SYSTEMCTL

# Only this reviewed disposable fixture profile. No generic unit names,
# globs or arguments received from callers. Unexpected implicit edges are
# blocked pending review, rather than automatically added to this profile.
PREREQUISITES = frozenset({"sysinit.target", "basic.target", "network.target",
    "system.slice", "-.mount", "tmp.mount", "var-tmp.mount", "systemd-journald.socket"})
CONFLICT = "shutdown.target"
SCALARS = {
    "Id": UNIT, "LoadState": "loaded", "UnitFileState": "enabled",
    "FragmentPath": disk.UNIT_PATH, "DropInPaths": "", "SourcePath": "",
    "NeedDaemonReload": "no", "DefaultDependencies": "yes", "Type": "simple",
    "DynamicUser": "yes", "NoNewPrivileges": "yes", "ProtectSystem": "strict",
    "ProtectHome": "yes", "PrivateTmp": "yes", "PrivateDevices": "yes",
    "Restart": "no", "Slice": "system.slice", "UMask": "0077",
    "RefuseManualStart": "no", "CanStart": "yes", "StopWhenUnneeded": "no",
}
EMPTY = ("ExecCondition", "ExecStartPre", "ExecStartPost", "ExecReload",
         "ExecStop", "ExecStopPost", "Environment", "EnvironmentFiles",
         "PassEnvironment", "RootDirectory", "RootImage", "BindPaths",
         "BindReadOnlyPaths", "SupplementaryGroups", "WorkingDirectory",
         "OnFailure", "OnSuccess", "BindsTo", "Requisite", "PartOf", "ConsistsOf",
         "Upholds", "UpheldBy", "Triggers", "TriggeredBy", "PropagatesStopTo",
         "StopPropagatedFrom", "ConflictedBy", "RequiredBy", "RequisiteOf",
         "BoundBy", "PropagatesReloadTo", "ReloadPropagatedFrom")
EDGES = ("Requires", "Wants", "After", "Before", "Conflicts", "WantedBy")
OTHER = ("ExecStart", "User", "Group", "RestrictAddressFamilies", "RequiresMountsFor")
PROPERTIES = tuple(SCALARS) + EMPTY + EDGES + OTHER
EXEC_START = re.compile(
    r"\{ path=/usr/bin/python3 ; argv\[\]=/usr/bin/python3 -IS "
    r"/usr/local/libexec/sasd/recovery-lab\.py ; ignore_errors=no ; "
    r"start_time=\[[^\[\];{}]{0,80}\] ; stop_time=\[[^\[\];{}]{0,80}\] ; "
    r"pid=[0-9]{1,10} ; code=[A-Za-z0-9_-]{1,32} ; "
    r"status=[A-Za-z0-9_/-]{1,64} \}\Z")


def parse(raw, keys):
    """Exact keys including empty properties; duplicates/unknowns fail."""
    trust.require(isinstance(raw,str) and raw.isascii() and 0 < len(raw) <= MAX_OUTPUT,
                  "manager_configuration_invalid")
    values={}
    for line in raw.splitlines():
        if not line:
            continue
        key,sep,value=line.partition("=")
        trust.require(bool(sep) and key in keys and key not in values
                      and len(value)<=2048 and (not value or value.isprintable()),
                      "manager_configuration_invalid")
        values[key]=value
    trust.require(set(values)==set(keys),"manager_configuration_incomplete")
    return values


def words(value):
    tokens=value.split()
    trust.require(len(tokens)<=32 and len(set(tokens))==len(tokens),
                  "manager_dependency_invalid")
    return set(tokens)


def assess(raw):
    """Validate selected loaded unit settings and direct dependency edges.

    Returns internal prerequisite names only, never raw command/environment
    output. Requires/Wants are pull-in edges; After/Before are ordering.
    """
    values=parse(raw,PROPERTIES)
    for field,expected in SCALARS.items():
        trust.require(values[field]==expected,"manager_setting_mismatch:"+field)
    for field in EMPTY:
        trust.require(values[field]=="","manager_unexpected_setting:"+field)
    trust.require(EXEC_START.fullmatch(values["ExecStart"]) is not None,
                  "manager_exec_start_mismatch")
    trust.require(values["User"] in {"", "sasd-recovery-lab"}
                  and values["Group"] in {"", "sasd-recovery-lab"},
                  "manager_account_mismatch")
    trust.require(words(values["RestrictAddressFamilies"])=={"AF_INET","AF_UNIX"},
                  "manager_address_families_mismatch")
    trust.require(words(values["RequiresMountsFor"]) <= {"/tmp","/var/tmp"},
                  "manager_mount_requirement_unexpected")
    requires,wants,after,before,conflicts,wanted_by=(words(values[k]) for k in EDGES)
    trust.require("sysinit.target" in requires and requires|wants <= PREREQUISITES,
                  "manager_pull_in_unexpected")
    trust.require({"sysinit.target","basic.target","network.target"} <= after
                  and after <= PREREQUISITES, "manager_ordering_unexpected")
    trust.require(conflicts=={CONFLICT},"manager_conflict_unexpected")
    trust.require(CONFLICT in before and before <= {CONFLICT,"multi-user.target"},
                  "manager_reverse_ordering_unexpected")
    trust.require(wanted_by=={"multi-user.target"},"manager_reverse_dependency_unexpected")
    return frozenset(requires|wants)


def show_argv(unit, properties):
    """Internal exact query shapes, not a public command builder."""
    allowed = ((unit==UNIT and properties==PROPERTIES)
               or (unit in PREREQUISITES|{CONFLICT} and properties==("Id","LoadState","ActiveState")))
    trust.require(allowed,"unreviewed_manager_query")
    return [SYSTEMCTL,"--no-pager","--all","show","--property="+",".join(properties),"--",unit]


def jobs_argv():
    return [SYSTEMCTL,"--no-pager","--no-legend","--plain","list-jobs"]


def read(argv, limit):
    """Bounded local native read, fixed environment, never a shell."""
    trust.require(type(limit) is int and 1<=limit<=30,"invalid_native_deadline")
    result=remote.run_process(argv,limit,cwd="/",env=service_helper.ENV)
    trust.require(result.get("rc")==0 and type(result["rc"]) is int
                  and isinstance(result.get("stderr"),str) and not result["stderr"].strip()
                  and isinstance(result.get("stdout"),str)
                  and len(result["stdout"])<=MAX_OUTPUT,"native_review_evidence_unavailable")
    return result["stdout"]


def check_jobs(raw):
    trust.require(raw.strip() in {"","No jobs running."},"manager_jobs_pending_or_unknown")


def check_dependency(raw, unit):
    values=parse(raw,("Id","LoadState","ActiveState"))
    trust.require(values["Id"]==unit and values["LoadState"]=="loaded",
                  "dependency_identity_unavailable")
    expected="inactive" if unit==CONFLICT else "active"
    trust.require(values["ActiveState"]==expected,"dependency_not_in_expected_state")


def check_disk():
    report=disk.check_files()
    # Explicit console operator has corrected the failed fixture's mode.
    trust.require(trust.read_trusted(MODE_PATH,16,0o644)==b"ok\n","lab_mode_not_ready")
    return report


def review(*, clock=time.monotonic):
    """Internal root-console candidate review, no installed privileged entry.

    Read selected effective properties twice, inspect all direct pull-in
    prerequisites, the shutdown conflict and global job queue. Review
    immutable fixture bytes/mode before and after. No transitive proof.
    """
    trust.require(os.getuid()==0 and os.geteuid()==0,"root_required")
    deadline=clock()+REVIEW_TIMEOUT

    def query(argv):
        left=math.floor(deadline-clock())
        trust.require(left>=1,"manager_review_deadline")
        raw=read(argv,min(8,left))
        trust.require(clock()<deadline,"manager_review_deadline")
        return raw

    first_disk=check_disk()
    check_jobs(query(jobs_argv()))
    first=query(show_argv(UNIT,PROPERTIES))
    dependencies=assess(first)
    for unit in sorted(dependencies|{CONFLICT}):
        check_dependency(query(show_argv(unit,("Id","LoadState","ActiveState"))),unit)
    second=query(show_argv(UNIT,PROPERTIES))
    trust.require(parse(first,PROPERTIES)==parse(second,PROPERTIES)
                  and assess(second)==dependencies,"manager_configuration_changed")
    check_jobs(query(jobs_argv()))
    trust.require(check_disk()==first_disk and clock()<deadline,"lab_review_changed")
    return {"selected_manager_checks_passed":True,
            "configuration_files_match":True,"direct_prerequisites_active":True,
            "direct_prerequisite_count":len(dependencies),"shutdown_conflict_inactive":True,
            "job_queue_empty_at_checks":True,"configuration_snapshot_unchanged":True,
            "manager_configuration_verified":False,"dependencies_verified":False,
            "transitive_dependencies_verified":False,"incident_reviewed":False,
            "endpoint_ownership_verified":False,"approval_granted":False,"apply_enabled":False}


def post_read(operation, limit):
    """Internal native observation adapter, not included in the check bundle.

    Reuses the same fixed target operations as the controller, without SSH
    or caller-supplied argv. The HTTP probe is a loopback GET only.
    No dispatch or ledger write. Native apply remains disabled.
    """
    trust.require(operation in {post.STATE_OPERATION,post.FUNCTION_OPERATION},
                  "unsupported_native_postcheck")
    if operation==post.STATE_OPERATION:
        argv=[SYSTEMCTL,"--no-pager","--all","show",
              "--property="+",".join(post.PROPERTIES),"--",UNIT]
    else:
        # Fixed source and endpoint; no command or URL from a caller.
        source=Path(post.__file__).with_name("http_probe.py").read_text(encoding="utf-8")
        trust.require(0<len(source)<=MAX_OUTPUT,"native_http_source_unavailable")
        argv=["/usr/bin/python3","-IS","-c",source,post.ADDRESS,str(post.PORT),
              post.ADDRESS,post.PATH,"http"]
    return read(argv,min(8,limit))
