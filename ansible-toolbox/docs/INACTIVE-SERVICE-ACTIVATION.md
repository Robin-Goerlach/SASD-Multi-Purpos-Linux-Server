# H14 — explicitly desired inactive fixture activation (0.31.9)

Unaccepted implementation candidate for one disposable Debian 12 VM.
Same fixed sasd-lab-recovery.service and exact fixture bytes as
[failed service recovery](FAILED-SERVICE-RECOVERY.md). No arbitrary unit
selection, production use, playbookctl apply, deployment or sudoers grant.

## Intent is separate from observation

An inactive service may be intentionally stopped. The operator must
independently confirm the desired running state, absence of administrative
hold/maintenance prohibition, and a quiescent window. These are explicit
operator attestations, not automatically detected hold state or an
authorization boundary. Failed-service approval is not activation approval.

| Observed state | Behavior |
| --- | --- |
| loaded, inactive/dead, MainPID=0, Result=success | eligible for one start |
| loaded, active/running | no action; verify on apply |
| failed, inactive with unsuccessful result, or transitional | reject |
| masked, absent, altered unit, drop-ins or pending reload | reject |
| unapproved intent or administrative hold | reject |

All existing fixture checks are retained: root-owned trusted paths, exact
SHA-256 of unit and static health response, fixed fragment, static unit,
no additional served files, no OnFailure/OnSuccess actions, no pending
jobs, free port for inactive state and immediate state recheck. Review
effective configuration, dependencies, triggers, console access and host
identity independently. Native start can activate dependencies; these
observations are not an atomic lock. No reset-failed, enable, restart,
unmask, stop, daemon-reload, job cancellation, automatic retry or rollback.
Start does not change boot enablement.

## Manual lab experiment

Use the disposable snapshot and fixture preparation in
FAILED-SERVICE-RECOVERY.md. Establish a clean inactive/dead fixture, e.g.
after manually stopping the reviewed fixture on that VM. Never stop or
enable a real service to test this candidate. Confirm desired activation
and no administrative hold before running. Private JSON example:

    {
      "sasd_allow_inactive_service_activation": true,
      "sasd_activation_disposable_lab": true,
      "sasd_activation_fixture_reviewed": true,
      "sasd_activation_quiescent": true,
      "sasd_activation_lab_host": "lab01",
      "sasd_activation_unit": "sasd-lab-recovery.service",
      "sasd_activation_desired_state": "running",
      "sasd_activation_no_admin_hold": true
    }

Do not use global or alert-supplied approvals, skip tasks or override
internal variables. Use svcctl status/dependencies and logctl unit for
read-only evidence. Only on the verified disposable VM and separately
authorized root context, from trusted checkout:

    ansible-playbook -i /secure/lab.yml playbooks/maintain/services/inactive-service-activation.yml --limit lab01 --become --ask-become-pass -e @/secure/activation-lab.json --check

Check mode observes only; no start or HTTP probe. Review results and
reconfirm intent and quiescence. Only after separate authorization repeat
without --check on that VM. One native start --job-mode=fail (30s timeout)
if eligible. A timeout can leave a manager job. Fresh state observations
and fixed target-loopback GET must independently match active/running,
HTTP 200 and exact synthetic body, with stable observed PID and invocation
ID. Native failure remains failure even if later observed active. The
readiness wait is not an action retry. Probes and limitations are the same
as failed recovery; URI socket timeout is not a hard body-size limit.
Normal systemd logs and dynamic-user artifacts may occur. No sustained
health or process-owner authentication claim. Snapshot restore is the
lab rollback, not automatic service stop.

Independently verify service state afterwards:

    verifyctl service -g lab01 --unit sasd-lab-recovery.service --format json

Require exit zero AND explicit data.verification_passed=true. This
state-only check cannot replace the target-loopback HTTP condition.

## Lab acceptance (not executed)

| Case | Expected |
| --- | --- |
| Missing activation approval or failed-recovery approval alone | Reject |
| Desired stopped/unknown, administrative hold, string booleans | Reject |
| Wrong host/OS/unit/account or changed fixture | Reject |
| Inactive/dead, successful prior result, MainPID=0 | Eligible for one start |
| Failed or inactive with unsuccessful result/nonzero MainPID | Reject |
| Already active/running | No start; verify |
| Transitional, masked, pending jobs or occupied port | Reject |
| Check mode | No mutation |
| Native timeout or start-limit failure | Failure/unknown, no retry |
| HTTP mismatch or changing invocation/PID | Failure |
| Unit enablement before/after | Remains static |

The CI state-gate matrix executes only the actual assertion with synthetic
manager observations. It does not exercise a live service or validate the
whole positive apply path. Record exact versions, before/after unit state,
native result, HTTP condition and private journal evidence on the VM.
Restore snapshot between cases. General service activation remains out of
scope; no release or H14 acceptance claim.

## 0.31.11 consolidation

Require the reviewed active/running state before contacting the fixture
HTTP endpoint. If the start is skipped, require the initial running state
and unchanged observed MainPID/InvocationID through verification. If the
initial state required action, skipped or missing native execution is not
success. The existing independent final HTTP and state conditions remain.
