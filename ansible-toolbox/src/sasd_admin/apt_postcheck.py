"""Independent pinned root free-space observation for a future apply runner.

No public command yet. Never equate a measured condition with confirmed
cleanup; native operation completion is separate evidence.
"""
from . import apt_preflight, remote, verifyctl

def run(target, required_minimum, timeout, *, host_key):
    apt_preflight.need(type(required_minimum) is int and 0<required_minimum<2**64)
    native=remote.ansible_probe(target,"maintenance.apt-postcheck",timeout,host_key=host_key)
    if native["exit_code"]!=0:
        return {"verification_passed":None,"available_bytes":None,"exit_code":native["exit_code"]}
    data=native.get("data",{})
    apt_preflight.need(isinstance(data,dict) and isinstance(data.get("stderr",""),str))
    if data.get("stderr","").strip():
        return {"verification_passed":None,"available_bytes":None,"exit_code":7}
    available=verifyctl.filesystem_bytes(data.get("stdout"),"/")
    return {"verification_passed":available>=required_minimum,"available_bytes":available,
            "exit_code":0 if available>=required_minimum else 7,"host_key_verified":True,
            "mount":"/","required_min_available_bytes":required_minimum}

def classify(cleanup, verification):
    """No effect/insufficient/unknown are distinct from a verified condition."""
    if cleanup.get("status")=="not_needed":
        return "not_needed"
    if cleanup.get("status") not in {"condition_observed","no_improvement","insufficient_improvement"}:
        return "unknown"
    if verification.get("verification_passed") is None:
        return "unknown"
    if verification["verification_passed"] is True:
        return "condition_verified"
    return "no_improvement" if cleanup["status"]=="no_improvement" else "insufficient_improvement"
