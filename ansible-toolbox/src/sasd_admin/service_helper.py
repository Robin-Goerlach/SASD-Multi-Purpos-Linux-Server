"""H14 standalone target helper: check only, never starts a service."""
import hashlib
import json
import os
import selectors
import signal
import subprocess
import sys
import time
from . import apt_target as trust, service_model as model, service_target as target

VERSION = "0.33.2"
INSTALLED = "/usr/local/libexec/sasd/service-recovery-check"
OPERATION = "maintenance.service-privileged-check"
SYSTEMCTL = "/usr/bin/systemctl"
ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "HOME": "/",
       "SYSTEMD_PAGER": "cat", "SYSTEMD_COLORS": "0"}
MAX_OUTPUT = 8192


def show_argv(unit):
    target.exact_unit(unit)
    return [SYSTEMCTL, "--no-pager", "--all", "show",
            "--property=" + ",".join(model.PROPERTIES), "--", unit]


def bounded_show(unit):
    """Fixed query with bounded merged output and deadline; never a shell."""
    deadline = time.monotonic() + 8
    with subprocess.Popen(show_argv(unit), env=ENV, cwd="/", stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as child:
        output = bytearray()
        try:
            with selectors.DefaultSelector() as selector:
                os.set_blocking(child.stdout.fileno(), False)
                selector.register(child.stdout, selectors.EVENT_READ)
                while True:
                    remaining = deadline-time.monotonic()
                    if remaining <= 0 or not selector.select(remaining):
                        raise TimeoutError()
                    try:
                        chunk = os.read(child.stdout.fileno(), MAX_OUTPUT+1-len(output))
                    except BlockingIOError:
                        continue
                    if not chunk:
                        break
                    output.extend(chunk)
                    trust.require(len(output) <= MAX_OUTPUT, "manager_output_oversized")
            trust.require(child.wait(timeout=max(0,deadline-time.monotonic())) == 0,
                          "manager_query_failed")
        except subprocess.TimeoutExpired as exc:
            raise TimeoutError() from exc
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
    # Any warning or extra line invalidates the exact property parser.
    return model.decode(output.decode("ascii"), unit)


def check(caller):
    """Read policy and ledger under the same exclusive host lock; no reservation."""
    clock = target.read_clock()
    snapshot = target.load_local_grant(caller, target.wall_datetime(clock))
    grant, digest = snapshot
    unit = grant["unit"]
    intent = {"unit": unit, "action": grant["action"]}
    with target.locked_ledger(unit) as ledger:
        target.revalidate_grant(snapshot, caller, intent, target.wall_datetime(target.read_clock()))
        observation = bounded_show(unit)
        state = model.assess(observation, intent)
        clock = target.read_clock()
        target.revalidate_grant(snapshot, caller, intent, target.wall_datetime(clock))
        budget = ledger.inspect(grant, clock)
        decision = state["decision"]
        if decision == "candidate" and not budget["eligible"]:
            decision = "blocked"
        # This is target-side observation, not the configuration/dependency
        # review or application-level verification required before apply.
        return {"decision": decision, "unit": unit, "action": intent["action"],
                "target_policy_sha256": digest, "observation": observation,
                "budget": budget, "state_decision": state["decision"],
                "target_policy_current": True, "host_lock_obtained": True,
                "configuration_verified": False, "dependencies_verified": False}


def installed_digest():
    trust.require(os.path.abspath(sys.argv[0]) == INSTALLED, "unexpected_helper_location")
    return hashlib.sha256(trust.read_trusted(INSTALLED, 512*1024, 0o755)).hexdigest()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    result = {"schema_version": 1, "helper_version": VERSION,
              "operation": "service-recovery-check", "changed": False,
              "apply_enabled": False, "approval_granted": False,
              "verification_passed": None, "caller_identity_verified": False}
    code = 7
    try:
        trust.require(argv == ["--check-delegated"], "only_check_supported")
        trust.require(os.getuid() == 0 and os.geteuid() == 0 and
                      sys.flags.isolated and sys.flags.no_site, "root_isolated_python_required")
        signal.signal(signal.SIGALRM, trust.alarm_handler)
        signal.alarm(20)
        digest = installed_digest()
        caller = trust.delegated_identity(os.environ)
        result["data"] = check(caller)
        result.update(caller_identity_verified=True, caller_account=caller[0],
                      helper_sha256=digest)
        decision = result["data"]["decision"]
        # A completed read-only negative observation is valid evidence, not
        # a native transport failure. Controller maps blocked to exit 7.
        result["status"] = "planned" if decision == "candidate" else decision
        code = 0
    except trust.Blocked as exc:
        result.update(status="blocked", data={"reason": str(exc)})
        code = 3 if str(exc) == "only_check_supported" else 7
    except TimeoutError:
        result.update(status="error", data={"reason": "helper_deadline"})
        code = 6
    except (OSError, ValueError, UnicodeError, OverflowError):
        result.update(status="error", data={"reason": "local_evidence_unavailable"})
        code = 5
    finally:
        signal.alarm(0)
    result["exit_code"] = code
    print(json.dumps(result, ensure_ascii=True, allow_nan=False))
    return code
