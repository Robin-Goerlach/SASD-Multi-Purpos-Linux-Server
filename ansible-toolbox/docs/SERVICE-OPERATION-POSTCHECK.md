# Common attempt-bound service postcheck (0.36.4)

Internal, root-context observation model only. No service start, remote
route, public command, helper installation or attempt completion.
Existing H14 and activation check-only bundles remain unchanged.

## Independent pre-action baseline

Both exact lab scenarios (failed-recovery and inactive-activation)
can capture an in-memory baseline after the common reservation and
before a test-substituted action. Require the held reservation and
current target policy/hold through service_operation.Ledger.revalidate.
Capture and verify bind to the exact scenario and private attempt ID,
boot identity and time namespace. No imported receipt or external
callback interface. Do not execute a user-writable checkout as root.

Reuse H14 state decoding and endpoint observation, the activation
state model, exact fixture/manager profile, and empty Conditions and
Asserts checks. Require two identical candidate state observations
and two observations of no listener on the fixed lab TCP port.
Check exact fixture bytes/mode, selected loaded configuration,
global job queue and empty root condition arrays. Compare monotonic
systemd timestamps to the target monotonic clock in microseconds;
require the reader and PID 1 to share the time namespace.
The actual VM output and namespace contract still require acceptance.

## Three independent rounds

Require a new nonzero InvocationID, positive MainPID and start time
strictly after baseline capture, active timestamp not before start
or after current monotonic time. The old invocation cannot be reused.
Every round reads selected systemd state, observes the sole selected
loopback listener held by MainPID, requests fixed HTTP GET /healthz
on 127.0.0.1:18080, and rechecks listener and state. Reuse
service_endpoint.snapshot (PID, process start ticks, network namespace,
socket inode) and H14 HTTP parser. Same manager identity and listener
tuple across all rounds. Three HTTP 200 responses separated by at least
five seconds between completed rounds (at least ten seconds observed
window). Non-200 yields functional_condition_not_met; malformed,
missing, changed or stale evidence yields unknown. No positive
classification on partial rounds or on a changed policy or hold.

Before and after the rounds compare the selected configuration and
fixture to baseline; recheck jobs, condition arrays and final instance
and listener. The ExecStart command shape must match the reviewed
profile, but dynamic execution fields are excluded from cross-start
configuration equality. Revalidate the common reservation before and
after each native query, endpoint snapshot and HTTP read. No attempt
is reserved or completed by this module. Integration will be separate.

## Limits and meaning

Baseline observation budget 30 seconds; maximum age at verify start
120 seconds; postcheck budget 120 seconds (optional tighter internal
outer deadline), individual native reads at most eight seconds.
Existing H14 parser and proc limits apply. Cooperative deadlines do
not hard-preempt kernel I/O or all output capture. No general resource
or dependency health probe, systemwide listener scan, packet capture,
arbitrary endpoint or PID from a user. Socket evidence is selected
and not exclusive ownership attestation. PID/network/time namespace
and boot checks cannot prove absence of all competing actors.

selected_conditions_observed is not proof of causal repair, full
configuration or dependency integrity, or continuous availability.
verification_passed remains null; approval, apply, repair attribution,
exclusive endpoint ownership, dependency verification and continuous
availability remain false. Private process/socket identifiers and
attempt IDs are never emitted. No new native action.

Reference for the systemd monotonic microsecond timestamp contract:
https://www.freedesktop.org/software/systemd/man/252/org.freedesktop.systemd1.html

Tests substitute native observations and policy/ledger evidence;
existing H14 parsers and selected classification are exercised.
No real target, systemd job, HTTP request or VM acceptance.
Next: integrate both scenarios under the common lock and reservation
with bounded simulated operations and a laboratory acceptance matrix.
