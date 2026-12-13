# H14 — fixed failed HTTP fixture recovery (0.31.8)

Unaccepted implementation candidate for one disposable Debian 12 VM.
This deliberately supports exactly sasd-lab-recovery.service, not
arbitrary installed services. No production execution, playbookctl apply,
sudoers grant, deployment or installation by the playbook.

## Contract

The reviewed unit in examples/service-recovery uses the existing target
Python standard library HTTP server, loopback only (127.0.0.1:18765), with
one public synthetic health.txt response, a dynamic unprivileged user,
no restart policy and basic systemd sandboxing. The fixture is not a
production web server. A root operator must manually prepare and review
the fixture only on a disposable snapshot VM. Never install on inf01 or
another real infrastructure host. No new runtime package dependency
beyond existing Python, systemd, GNU tools and iproute2.

The playbook validates one exact approved host and fixed unit, explicit
lab authorization, root context and Debian 12. It checks directory
ownership/type/mode, exact SHA-256 of the fixture and synthetic response,
single-link regular files and no other served entries. Exact manager
fragment, static unit, no drop-ins, no pending daemon reload, no
OnFailure/OnSuccess actions and reviewed type/restart are required.
An empty observed job queue and unused port are required before a failed
fixture can be started. Manual review must establish the effective
unit configuration, all relevant dependencies, aliases and triggers,
host identity, console access and quiescence. Observations are not an
atomic lock; a start can also activate systemd dependencies. Never claim
no dependency effects. No generic graph-based decision, start-limit
reset, stop, restart, enable, unmask, daemon-reload, retry or rollback.

Only loaded failed/substate failed, MainPID=0 and Result=exit-code can
trigger one native systemctl start --job-mode=fail. Already active/running
is checked without action. Inactive, masked, missing and transitional
states are rejected. Preserve failure evidence independently before
approval; no logs are deleted. The native action has 30 s timeout; a
timeout can leave a manager job or changed state. No job cancel or retry.
Other probes use 20 s timeouts; readiness wait is 5 s; URI socket timeout
5 s, and Ansible transport has its usual limits. Readiness polling is
not an action retry.

## Manual lab experiment

Use console access to a confirmed disposable Bookworm VM and snapshot.
Before the experiment, review the example unit and health file and
manually stage the exact bytes as root:root 0644, at
/etc/systemd/system/sasd-lab-recovery.service and
/var/lib/sasd-lab-recovery/health.txt. The directory must be root:root
0755 and contain only health.txt. Check existing paths and abort if
anything conflicts; do not overwrite existing files. Review unit
with systemd-analyze verify, manually load it via daemon-reload during
fixture preparation, never enable it. No configuration management
operation installs the fixture. Establish the expected normal response
and failure with a controlled port-conflict experiment on that VM;
release the competing disposable listener before recovery. Preserve the
journal and failure evidence. Avoid exhausting start limits. Never
reset-failed just to pass the gate. Restore snapshot between cases.

Private JSON example; verify actual host and fixture independently:

    {
      "sasd_allow_failed_service_recovery": true,
      "sasd_recovery_disposable_lab": true,
      "sasd_recovery_fixture_reviewed": true,
      "sasd_recovery_quiescent": true,
      "sasd_recovery_evidence_preserved": true,
      "sasd_recovery_lab_host": "lab01",
      "sasd_recovery_unit": "sasd-lab-recovery.service"
    }

Use existing svcctl status/dependencies and logctl unit for read-only
evidence. With a trusted checkout, authorized existing root context,
private inventory and JSON, first run only on the confirmed VM:

    ansible-playbook -i /secure/lab.yml playbooks/maintain/services/failed-service-recovery.yml --limit lab01 --become --ask-become-pass -e @/secure/recovery-lab.json --check

Check mode observes only; no start or HTTP probe. Review before apply.
Only after separate authorization on the disposable VM repeat without
--check. No global approval, untrusted extra vars, skipping tasks or
overriding internal variables. Re-observe before start; attempt once.
Postchecks are fresh systemd show and one target-loopback GET with
expected HTTP 200 AND exact synthetic body. No redirects, proxies or
netrc. State and HTTP must agree, with same observed invocation/PID
before and after GET. A successful start alone is not success.
The URI response is not logged. The tiny trusted fixture response is
expected; this is not a general bounded response parser or a sandbox
against a malicious listener. The HTTP probe does not authenticate
process ownership; reviewed fixture and quiescence remain required.
A single response is not sustained health. Ordinary systemd logs,
dynamic user and runtime artifacts are possible.

Use existing independent service verification afterwards:

    verifyctl service -g lab01 --unit sasd-lab-recovery.service --format json

Require exit zero AND explicit data.verification_passed=true. This
state-only check does not replace the target-loopback HTTP check.
Controller-side verifyctl HTTP uses the inventory address, so it
cannot verify this loopback-only service from a remote controller.

## Acceptance matrix — no VM execution yet

| Case | Expected |
| --- | --- |
| Missing approval, wrong host/OS/account or unit | Reject before action |
| Altered unit/health file, extra served files, symlink/drop-in | Reject |
| Masked, missing, inactive or transitional state | Reject |
| Failed start for reason other than exit-code | Reject |
| Pending jobs or occupied port | Reject |
| Valid check mode | Read-only observations |
| Failed fixture and free port | One start, active/running and exact HTTP response |
| Already running fixture | No start, independent verification |
| Start limit or timeout/nonzero native status | Fail/unknown, no reset or retry |
| Active but incorrect HTTP response | Failure |
| Invocation/PID changes or missing postcheck | Failure/unknown |

Record commit, versions, exact fixture bytes, before/after unit state,
native status, HTTP condition and private journal evidence. No practical
SSH, systemd mutation or production acceptance. General service recovery
remains unimplemented. Next work is the separate inactive case.

## 0.31.11 consolidation

Require the reviewed active/running state before contacting the fixture
HTTP endpoint. If the start is skipped, require the initial running state
and unchanged observed MainPID/InvocationID through verification. If the
initial state required action, skipped or missing native execution is not
success. The existing independent final HTTP and state conditions remain.
