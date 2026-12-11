"""Internal selected activation review for the exact H14 lab fixture.

Reuse the frozen H14 manager/profile and relationship parsers, but bind
the graph root to the inactive scenario and independent intent/hold.
No public CLI, delegated helper entry, native start or policy mutation.
"""
from datetime import datetime,timezone
import math
import os
import time
from . import apt_target as trust, service_activation as activation
from . import service_activation_target as target, service_graph as graph
from . import service_native_review as native, remote

UNIT=activation.UNIT
CONSTRAINTS={"unit":UNIT,"action":"review-activation","desired_state":"running"}
TIMEOUT=120
BUSCTL="/usr/bin/busctl"
BUS="org.freedesktop.systemd1"
OBJECT="/org/freedesktop/systemd1/unit/sasd_2drecovery_2dlab_2eservice"
INTERFACE=BUS+".Unit"
ARRAYS=("Conditions","Asserts")
require=trust.require


def condition_argv(property_name):
    require(property_name in ARRAYS,"unsupported_activation_property")
    return [BUSCTL,"--system","--no-pager","get-property",BUS,OBJECT,INTERFACE,property_name]


def empty_array(raw):
    """Exact typed D-Bus empty array; never interpret condition arguments.

    Historical ConditionResult/AssertResult are not current proof.
    Nonempty or malformed arrays cannot yield positive evidence.
    """
    require(isinstance(raw,str) and raw in {"a(sbbsi) 0","a(sbbsi) 0\n"},
            "configured_or_unavailable_conditions")


def state_argv():
    return [native.SYSTEMCTL,"--no-pager","--all","show",
            "--property="+",".join(activation.PROPERTIES),"--",UNIT]


def state(raw):
    try:
        observation=activation.decode(raw,UNIT)
        require(activation.assess(observation,CONSTRAINTS)["decision"]=="review_candidate_only",
                "inactive_activation_candidate_unavailable")
    except remote.RemoteError as exc:
        raise trust.Blocked("activation_state_invalid") from exc
    return observation


def intent(caller,now):
    evidence=target.check(caller,now=now)
    require(evidence["unit"]==UNIT and evidence["action"]==CONSTRAINTS["action"]
            and evidence["desired_state"]=="running"
            and evidence["intent_review_eligible"] is True
            and evidence["decision"]=="intent_review_candidate_only",
            "administrative_activation_block")
    return evidence


def review(caller,*,now=lambda:datetime.now(timezone.utc),clock=time.monotonic):
    """Root-console-only review model, no installed privileged entry.

    Bound all queries with one deadline. Read unit metadata only; systemd
    may load metadata as a side effect of show. A graph is not a native
    transaction simulation. The caller must not be externally supplied.
    """
    require(os.getuid()==0 and os.geteuid()==0,"root_required")
    deadline=clock()+TIMEOUT

    def guard():
        require(clock()<deadline,"activation_review_deadline")

    def query(argv):
        left=math.floor(deadline-clock())
        require(left>=1,"activation_review_deadline")
        raw=native.read(argv,min(8,left))
        guard()
        return raw

    first_intent=intent(caller,now)
    guard()
    first_disk=native.check_disk()
    native.check_jobs(query(native.jobs_argv()))
    first_state=query(state_argv())
    state(first_state)
    first_config=query(native.show_argv(UNIT,native.PROPERTIES))
    direct=native.assess(first_config)
    config=native.parse(first_config,native.PROPERTIES)
    for property_name in ARRAYS:
        empty_array(query(condition_argv(property_name)))

    # Explicit direct checks reuse H14 and include the shutdown conflict.
    for unit in sorted(direct|{native.CONFLICT}):
        native.check_dependency(query(native.show_argv(unit,("Id","LoadState","ActiveState"))),unit)

    def read_unit(unit):
        graph.exact_unit(unit)
        raw=query([native.SYSTEMCTL,"--no-pager","--all","show",
                   "--property="+",".join(graph.PROPERTIES),"--",unit])
        if unit==UNIT:
            value=graph.decode(raw,UNIT)
            require(value["ActiveState"]=="inactive","activation_graph_root_changed")
            # Cross-check overlapping fields, not just independent positive
            # observations of potentially different dependency sets.
            for key in graph.RELATIONS:
                if key in config:
                    require(set(value[key])==set(config[key].split()),
                            "activation_graph_profile_changed")
        return raw

    try:
        selected=graph.collect(UNIT,read_unit)
    except graph.GraphError as exc:
        raise trust.Blocked(str(exc)) from exc

    for property_name in ARRAYS:
        empty_array(query(condition_argv(property_name)))
    second_config=query(native.show_argv(UNIT,native.PROPERTIES))
    require(native.parse(second_config,native.PROPERTIES)==config
            and native.assess(second_config)==direct,"activation_manager_configuration_changed")
    second_state=query(state_argv())
    require(second_state==first_state and state(second_state)==state(first_state),
            "activation_runtime_state_changed")
    native.check_jobs(query(native.jobs_argv()))
    require(native.check_disk()==first_disk and intent(caller,now)==first_intent,
            "activation_intent_or_fixture_changed")
    guard()
    return {"decision":"selected_review_candidate_only" if selected["selected_graph_clear"] else "blocked",
            "selected_manager_checks_passed":True,"configuration_files_match":True,
            "direct_prerequisites_active":True,"direct_prerequisite_count":len(direct),
            "shutdown_conflict_inactive":True,"root_condition_arrays_empty_observed":True,
            "runtime_snapshot_unchanged":True,"intent_snapshot_unchanged":True,
            "job_queue_empty_at_checks":True,"graph":selected,
            "manager_configuration_verified":False,"dependencies_verified":False,
            "transitive_dependencies_verified":False,"conditions_verified":False,
            "administrator_intent_verified":False,"shared_service_lock_verified":False,
            "transaction_simulated":False,"approval_granted":False,"apply_enabled":False,
            "verification_passed":None}


def native_apply():
    raise trust.Blocked("inactive_service_activation_not_released")
