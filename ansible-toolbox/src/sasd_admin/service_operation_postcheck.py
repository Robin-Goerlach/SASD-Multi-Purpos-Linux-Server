"""Independent selected service postconditions, bound to a common attempt.

Internal root-context observation only. No native start, imported receipt,
public CLI, helper entry or ledger completion. Both lab start scenarios use
the same process/listener and time evidence; no causal claim.
"""
from dataclasses import dataclass
import math
import os
import time
from . import apt_target as trust, service_operation as operation
from . import service_target as shared, service_activation as activation
from . import service_activation_review as review, service_model as model
from . import service_postcheck as post, service_endpoint as endpoint
from . import service_native_review as native, remote, inventory

PROPERTIES=post.PROPERTIES+activation.EXTRA
BASELINE_SECONDS=30
MAX_BASELINE_AGE=120
WINDOW_SECONDS=120
require=trust.require


@dataclass(frozen=True)
class Baseline:
    scenario: str
    attempt_id: str
    boot_id: str
    time_namespace: tuple
    invocation: str
    captured_us: int
    configuration: tuple
    fixture: tuple


def state_argv():
    return [native.SYSTEMCTL,"--no-pager","--all","show",
            "--property="+",".join(PROPERTIES),"--",operation.UNIT]


def decode(raw):
    values=native.parse(raw,PROPERTIES)
    base=post.decode_state("\n".join(k+"="+values[k] for k in post.PROPERTIES))
    selected=activation.decode("\n".join(k+"="+values[k] for k in activation.PROPERTIES),
                               operation.UNIT)
    require(not any(selected[k] for k in ("pending_job_hint","trigger_source_hint",
                                         "stop_when_unneeded")),
            "service_transition_or_trigger_observed")
    require(base["Type"]=="simple","unexpected_fixture_service_type")
    return base,selected


def time_namespace():
    own=endpoint.namespace("/proc/self/ns/time")
    require(own==endpoint.namespace("/proc/1/ns/time"),"time_namespace_mismatch")
    return own


def candidate(scenario,raw):
    operation.exact(scenario)
    base,selected=decode(raw)
    if scenario=="inactive-activation":
        eligible=activation.assess(selected,review.CONSTRAINTS)["decision"]=="review_candidate_only"
    else:
        eligible=model.assess({k:base[k] for k in model.PROPERTIES},
                    {"unit":operation.UNIT,"action":"start-failed"})["decision"]=="candidate"
    require(eligible,"service_baseline_not_candidate")
    return base,selected


class Reader:
    """One bounded private observation context; no caller-provided native argv."""
    def __init__(self,ledger,scenario,caller,attempt_id,clock,wall,seconds,outer_deadline):
        endpoint.require_root()
        operation.exact(scenario)
        require(isinstance(attempt_id,str) and shared.TOKEN.fullmatch(attempt_id),
                "invalid_service_attempt_identity")
        self.ledger,self.scenario,self.caller,self.attempt_id=ledger,scenario,caller,attempt_id
        self.clock,self.wall=clock,wall
        self.last=clock()
        self.deadline=self.last+seconds
        if outer_deadline is not None:
            self.deadline=min(self.deadline,outer_deadline)
        self.boot=wall().boot_id
        self.namespace=time_namespace()

    def remaining(self):
        now=self.clock()
        require(self.last<=now<self.deadline,"service_observation_deadline")
        self.last=now
        left=math.floor(self.deadline-now)
        require(left>=1,"service_observation_deadline")
        return left

    def guard(self):
        self.remaining()
        result=self.ledger.revalidate(self.scenario,self.caller,self.attempt_id,clock=self.wall)
        require(result=={"reservation_current":True,"common_lock_held":True,
                         "approval_granted":False,"apply_enabled":False},
                "service_reservation_unavailable")
        require(self.wall().boot_id==self.boot and time_namespace()==self.namespace,
                "service_observation_identity_changed")
        self.remaining()

    def query(self,argv):
        self.guard()
        raw=native.read(argv,min(8,self.remaining()))
        self.guard()
        return raw

    def configuration(self):
        self.guard()
        fixture=tuple(sorted(native.check_disk().items()))
        native.check_jobs(self.query(native.jobs_argv()))
        raw=self.query(native.show_argv(operation.UNIT,native.PROPERTIES))
        native.assess(raw)
        values=native.parse(raw,native.PROPERTIES)
        # ExecStart contains dynamic runtime fields; the fixed command shape
        # was validated by assess. Other selected values must remain equal.
        selected=tuple(sorted((k,v) for k,v in values.items() if k!="ExecStart"))
        for key in review.ARRAYS:
            review.empty_array(self.query(review.condition_argv(key)))
        self.guard()
        return selected,fixture

    def no_listener(self):
        self.guard()
        endpoint.preflight()
        self.guard()

    def listener(self,pid):
        self.guard()
        value=endpoint.snapshot(pid)
        self.guard()
        return value

    def http(self):
        self.guard()
        raw=native.post_read(post.FUNCTION_OPERATION,min(8,self.remaining()))
        self.guard()
        return post.functional_status(raw)


def capture(ledger,scenario,caller,attempt_id,*,clock=time.monotonic,
            wall=shared.read_clock,deadline=None):
    """Capture a fresh baseline AFTER reservation, before any simulated action."""
    reader=Reader(ledger,scenario,caller,attempt_id,clock,wall,BASELINE_SECONDS,deadline)
    first=candidate(scenario,reader.query(state_argv()))
    reader.no_listener()
    configuration,fixture=reader.configuration()
    reader.no_listener()
    require(candidate(scenario,reader.query(state_argv()))==first,
            "service_baseline_changed")
    reader.guard()
    captured=int(clock()*1_000_000)
    require(captured>0 and first[0]["ExecMainStartTimestampMonotonic"]<=captured
            and first[0]["ActiveEnterTimestampMonotonic"]<=captured,
            "service_baseline_clock_invalid")
    return Baseline(scenario,attempt_id,reader.boot,reader.namespace,first[0]["InvocationID"],
                    captured,configuration,fixture)


def verify(ledger,scenario,caller,attempt_id,baseline,*,clock=time.monotonic,
           wall=shared.read_clock,sleep=time.sleep,deadline=None):
    """Observe three fresh state/listener/HTTP/listener/state rounds.

    Same new invocation and process/listener tuple across all rounds.
    A healthy endpoint is selected evidence, not proof of authorship,
    continuous availability, full dependency health or exclusive ownership.
    """
    result={"decision":"unknown","samples_completed":0,"samples_required":post.ROUNDS,
            "minimum_interval_seconds":post.INTERVAL,"observed_window_ms":0,
            "selected_conditions_observed":False,"verification_passed":None,
            "repair_attributed":False,"endpoint_ownership_verified":False,
            "dependencies_verified":False,"continuous_availability_verified":False,
            "approval_granted":False,"apply_enabled":False}
    try:
        require(isinstance(baseline,Baseline) and baseline.scenario==scenario
                and baseline.attempt_id==attempt_id
                and type(baseline.captured_us) is int and baseline.captured_us>0,
                "service_baseline_mismatch")
        reader=Reader(ledger,scenario,caller,attempt_id,clock,wall,WINDOW_SECONDS,deadline)
        require(reader.boot==baseline.boot_id and reader.namespace==baseline.time_namespace
                and 0<=int(clock()*1_000_000)-baseline.captured_us<=MAX_BASELINE_AGE*1_000_000,
                "service_baseline_stale_or_changed")
        require(reader.configuration()==(baseline.configuration,baseline.fixture),
                "service_selected_configuration_changed")
        anchor=None
        listener=None
        first_completed=None
        last_completed=None

        def identity():
            base,_=decode(reader.query(state_argv()))
            value=post.healthy_identity(base)
            require(value is not None,"service_not_running")
            require(value[0]!=baseline.invocation and value[3]>baseline.captured_us
                    and value[3]<=value[2]<=int(clock()*1_000_000),
                    "service_new_invocation_not_established")
            return value

        for index in range(post.ROUNDS):
            if index:
                require(reader.remaining()>post.INTERVAL,"service_observation_deadline")
                sleep(post.INTERVAL)
                require(clock()>=last_completed+post.INTERVAL,"service_stability_interval_missing")
            before=identity()
            require(anchor is None or before==anchor,"service_instance_changed")
            socket=reader.listener(before[1])
            require(listener is None or socket==listener,"service_listener_changed")
            status=reader.http()
            require(reader.listener(before[1])==socket and identity()==before,
                    "service_instance_or_listener_changed")
            reader.guard()
            result["samples_completed"]+=1
            if status!=post.EXPECTED_STATUS:
                result["decision"]="functional_condition_not_met"
                return result
            anchor,listener=before,socket
            last_completed=clock()
            if first_completed is None:
                first_completed=last_completed
            result["observed_window_ms"]=math.floor((last_completed-first_completed)*1000)
        require(reader.configuration()==(baseline.configuration,baseline.fixture),
                "service_selected_configuration_changed")
        require(identity()==anchor and reader.listener(anchor[1])==listener
                and identity()==anchor,"service_final_instance_changed")
        reader.guard()
        require(last_completed-first_completed>=(post.ROUNDS-1)*post.INTERVAL,
                "service_stability_interval_missing")
        result.update(decision="selected_conditions_observed",selected_conditions_observed=True,
                      new_invocation_observed=True,same_selected_listener_observed=True,
                      selected_configuration_unchanged=True,loopback_http_condition_observed=True)
    except (trust.Blocked,remote.RemoteError,inventory.InventoryError,OSError,ValueError,
            TypeError,KeyError,OverflowError):
        pass
    return result
