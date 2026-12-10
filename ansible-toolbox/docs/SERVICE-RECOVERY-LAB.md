# H14 integrated recovery readiness and Bookworm lab (0.33.4)

This is an implementation and lab preparation snapshot, not acceptance.
No privileged apply route, installer, scheduler, sudo rule or production
change. The native start gate remains false. The check-only bundle is
unchanged from 0.33.2. The independent postcheck remains read-only.

## Combined readiness (controller)

    playbookctl maintenance-check maintain/services/failed-service-recovery lab01 -g --source-root . --confirm-maintenance-check --format json

Requires matching controller policy and inventory. All three stages share
one monotonic deadline (1–120 seconds, default 120), and revalidate the
policy and inventory before and after each stage. The first unprivileged
observation can return not_needed without using sudo. A failed candidate
must agree exactly with the target delegated check (strict identity,
helper digest, current target policy, host lock and eligible attempt
budget) and the final independently pinned observation. Changes, absent
evidence, errors or expiry block. candidate_only is not permission or
health verification. Neither attempt reservation nor service changes
occur. This combines the existing prechecks for all supported units;
the independent functional test and internal start path remain lab-only.

## Same-attempt completion (internal, not released)

The common three-round observation engine is reused in the internal
start sequence with a trusted fresh observation adapter, not an imported
controller report or a caller-provided success flag. Before and after
dispatch, the same lock context and policy are checked. After confirmed
native completion, a fresh stable instance anchor is observed; all
following samples must match it. Under that same lock, recheck policy
and review, then finalize only the exact reservation: verified, failed
or unknown. A failed ledger write never returns verified. Incomplete
evidence or process death leaves a reserved/unknown record. No retry.
The nested verification report is observation only, not causal proof.

This is fixture-tested internal orchestration. There is still no actual
trusted target adapter for native post-dispatch observation in the
privileged helper; no command or remote operation supplies one. Callback
interfaces are internal, not external authorization. The production
boundary still requires target-side bounded observation, full effective
configuration/dependency and pending-job review, exclusivity of endpoint,
incident review, an overall apply deadline and real sudo/SSH testing.
The separate controller postcheck cannot mark a root-owned attempt verified.
The host lock does not exclude external systemd actors, and an instance
could have been started by another actor before the first post-start
sample; no causal claim is made. Do not enable service_apply manually.

## Disposable Debian 12 VM fixture

Use an isolated, snapshot-capable VM, never the existing R&D gateway,
DNS/DHCP server or a real service host. Use a reviewed checkout and
verify the controller host key on the VM console. Python 3, systemd,
OpenSSH and sudo must be present. Record versions and VM snapshot ID.
No production credentials or network shares. Use a dedicated test
account and a narrowly reviewed check-only sudo rule as described in
SERVICE-RECOVERY-HELPER.md. Do not grant generic systemctl or Python sudo.

Files in lab/h14:
- sasd-recovery-lab.service: fixed simple service, DynamicUser, Restart=no,
  no new privileges, read-only filesystem protections, loopback fixture.
- recovery-lab.py: stdlib HTTP server, fixed 127.0.0.1:18080/healthz.
- initial-ledger.json: initial attempt state, for a NEW fixture only.

Manual console preparation: review the files, confirm the fixture unit
and port are unused, and copy the unit to
/etc/systemd/system/sasd-recovery-lab.service and the Python file to
/usr/local/libexec/sasd/recovery-lab.py (both root-owned 0644). Create
/run/sasd-recovery-lab as root-owned 0755, and its mode file as root-owned
0644. The mode is read only at process startup. Create the private
persistent ledger directory and lock as documented in
SERVICE-RECOVERY-TARGET.md; copy initial-ledger.json only into a new
fixture state, never over existing attempt history. Build and install
the check-only bundle manually after reviewing the hash. Provision the
two current, exact grants with real lab account, UID, SSH address/key
and playbook hash. No automatic provisioning or destructive reset.

On that disposable console only, reload systemd and enable the exact
fixture unit. Use manual systemctl start/stop for the fixture only;
these are deliberate lab actions, not toolbox operations. Before any
start, inspect systemctl cat, effective FragmentPath, DropInPaths,
ExecStart, User/DynamicUser, Requires/Wants/Requisite/BindsTo/PartOf,
Conflicts, Before/After, OnFailure/OnSuccess, pending jobs and the
loopback listener. Confirm no unexpected hooks or drop-ins, dependency
activation/stop effects, mode file ownership and exclusive endpoint.
service_lab_review.check_files compares exact root-owned on-disk bytes
to the fixed reviewed fixture; this is not effective manager or
dependency verification. Native file checks are internal, not deployed.

Modes (change only at the VM console; restart the fixture manually):
- exit: fixture returns exit 1 immediately (any unsupported/missing mode
  also fails). Set ok before a later manual recovery.
- ok: HTTP 200 on /healthz while running.
- http503: HTTP 503 on /healthz while running.
- delayed-exit: HTTP 200 initially; returns exit 1 after about eight seconds.
  To observe the transient, start the separate postcheck promptly; SSH
  overhead can mean it sees an already-failed service instead.

Record evidence and exit codes for the following matrix:

| Case | Expected |
| --- | --- |
| exit mode, enabled failed service, valid grants, unused ledger | combined candidate_only, ledger unchanged |
| healthy mode | combined not_needed, no delegated probe; postcheck condition_observed |
| disabled/inactive/unknown unit state | blocked, no mutation |
| http503 mode | postcheck verification_failed |
| delayed-exit mode | failed or unknown, never verified |
| manually replace instance between rounds | postcheck verification_failed or unknown, never verified |
| absent/stale policy, wrong host key/account/helper digest | no candidate |
| attempt budget exhausted, reserved/unknown/failed prior attempt | no candidate |
| simultaneous checks | host lock contention blocks second delegated check |
| remove/alter fixture, drop-in or dependency | review denies actual apply; disk comparison alone not sufficient |
| disk persistence error / interrupted process | internal fixture tests never return verified |
| direct apply command / generic sudo / unsupported args | unavailable or denied |

Use read-only precheck, privileged-precheck, maintenance-check and postcheck
only. Capture the ledger hash before/after these checks and inspect
journal/systemctl separately. Preserve evidence; do not reset counters,
remove logs, or restore a stale ledger to allow another attempt. Revert
only the disposable VM snapshot when starting an independent test case
with no retained history. On non-lab hosts do not install the fixture.
Native recovery acceptance is a separate release gate.

Repeat on Debian 13, Rocky and openSUSE after Bookworm. The fixture and
test matrix have not been executed on a real VM in this change.

## 0.33.5 follow-up

Selected manager settings, direct pull-in dependencies, conflicts and pending jobs now have an internal lab-only reviewer. The fixed local native postcheck adapter is also implemented but not released or integrated into a privileged helper. See [SERVICE-RECOVERY-MANAGER-REVIEW.md](SERVICE-RECOVERY-MANAGER-REVIEW.md). Actual Bookworm property/edge acceptance and transitive review remain required.

## 0.33.7 lab gate

Internal listener-to-main-process evidence and explicit deny-only release boundary are available. See [SERVICE-RECOVERY-RELEASE-GATE.md](SERVICE-RECOVERY-RELEASE-GATE.md) for the eight open release gates and evidence sheet. No native apply is released or accepted.
