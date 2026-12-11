# Controlled inactive service activation review (0.36.0)

Development candidate, not operational approval. No start, restart,
stop, enable, disable, mask, unmask, reset-failed, daemon-reload,
dependency operation or privileged helper is provided. No real host
contacted. H14 failed-service recovery and existing helper artifacts
remain unchanged.

## Intent versus manager state

systemd ActiveState/SubState describe runtime, whereas UnitFileState
describes installation/enablement. Enablement is neither a runtime
health assertion nor authorization to start a service. See the systemd
252 unit and D-Bus references (Bookworm baseline):
- https://www.freedesktop.org/software/systemd/man/252/systemd.unit.html
- https://www.freedesktop.org/software/systemd/man/252/org.freedesktop.systemd1.html
- https://www.freedesktop.org/software/systemd/man/latest/systemctl.html

A new exact catalog ID maintain/services/inactive-service-activation
uses schema-2 controller policy with explicit constraints:

    {"unit":"sasd-recovery-lab.service","action":"review-activation","desired_state":"running"}

The only allowed unit is the existing synthetic H14 fixture. There
is no production allowlist expansion. Desired state must be running,
stopped or on-demand. No inference from enablement, process absence,
monitor alerts or historical behavior. Policy represents declared
intent for review only, not verified authorization to change state.
Never start a service merely because it is enabled or inactive.

## Fixed observation

Reuse the H14 property model, strict decoding and fixed systemctl show
command, add Job, TriggeredBy and StopWhenUnneeded. The parser accepts
a null-job representation of empty or zero; any other representation
blocks a candidate. Actual systemd version output needs VM acceptance.
Only hint booleans are exported for job and trigger names. These do not
prove absence of dependencies, jobs or other activation sources.
One bounded native read (20-second timeout), pinned SSH, policy and
inventory revalidation before/after dispatch. Native stderr, malformed
schema, alias, missing or excessive evidence fail closed.

## Decision matrix

Require loaded/unmasked unit, no observed transition/pending job and
no daemon reload requirement. Failed states require separate H14
review; no automatic fallback. Accept stable active/running with
positive PID as observed runtime state, or inactive/dead with PID 0
and Result=success as selected inactive state. Unknown/exited/oneshot
states are not inferred healthy. Explicit stopped intent with a
running service yields unexpected_running_review, never stop.
On-demand intent yields on_demand_no_action for supported stable
states, not functional readiness. Running intent already active
yields desired_state_observed, not a health or boot policy claim.

Only explicit running intent with selected inactive state can yield
review_candidate_only. Also require UnitFileState=enabled, CanStart=yes,
RefuseManualStart=no, Restart=no, NRestarts=0, Type=simple or exec,
no TriggeredBy hint and StopWhenUnneeded=no. Disabled/static/indirect/
runtime-enabled configurations do not become activation candidates.
A clean inactive state may still be the result of a deliberate stop,
incident response, condition skip, dependency failure or operator
intervention; this classifier cannot establish their absence.

Always false: approval_granted, execution_enabled, apply_enabled,
preconditions_verified, privileges_verified, dependencies_verified
and administrator_intent_verified. verification_passed remains null.
No public privileged-precheck, maintenance-check, postcheck or run
for this maintenance ID. Direct YAML denies application. Only
existing policy and explicit precheck confirmation are accepted.

Example on a confirmed disposable target with matching private
controller grant and existing lab fixture:

    playbookctl precheck maintain/services/inactive-service-activation lab01 -g --source-root . --confirm-precheck

## Remaining gates and next steps

Use H14 as reference but do not modify frozen helper/model bytes or
reuse its failed-state authorization for inactive state. A future
separate target policy must bind account, exact intended state,
maintenance window, incident/maintenance hold and explicit stop
disposition. Verify effective configuration, conditions/assertions,
dependency/trigger graph, concurrent jobs and independent functional
readiness. Because the fixture is shared with H14, coordinate both
scenarios through an explicit shared service-operation boundary
before any dispatch. Separate cooldown/attempt policy and no automatic
retry. No boot-policy change even if runtime differs. Lab on
Bookworm first; then Debian 13, Rocky and openSUSE. Tests here are
synthetic controller/model/policy/CLI only, no systemd host acceptance.

## 0.36.1 follow-up

Independent target grant and mandatory explicit administrative hold are now available via exact delegated privileged-precheck. See [SERVICE-ACTIVATION-INTENT.md](SERVICE-ACTIVATION-INTENT.md). The earlier precheck-only restriction applies to 0.36.0. H14 does not yet consume this hold; neither scenario permits native start.

## 0.36.2 follow-up

Internal selected manager/graph review now reuses H14 profile and graph checks, binds the inactive root and observes empty Conditions/Asserts arrays, runtime and administrative intent twice. See [SERVICE-ACTIVATION-GRAPH.md](SERVICE-ACTIVATION-GRAPH.md). No public route, native start or shared operation lock.

## 0.36.3 follow-up

Internal common service-operation lock and durable one-shot records now cover the new failed-recovery and inactive-activation scenario paths. Both require positive administrative intent and hold review. Legacy H14 history blocks new reservation; old H14 check/rehearsal is unchanged and must not be used as a fallback. See [SERVICE-OPERATION-BOUNDARY.md](SERVICE-OPERATION-BOUNDARY.md). Native apply remains denied.

## 0.36.4 follow-up

Internal attempt-bound independent functional/stability observation is implemented for both lab start scenarios. See [SERVICE-OPERATION-POSTCHECK.md](SERVICE-OPERATION-POSTCHECK.md). No public postcheck route or native activation.
