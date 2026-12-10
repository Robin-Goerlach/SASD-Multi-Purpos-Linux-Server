# H14 independent functional and stability postcheck (0.33.3)

Read-only verification, independent of the delegated helper or native start.
No apply, ledger mutation, privileged command or claim that SASD repaired a
service. Only the exact reviewed lab unit is supported.

## Invocation

From a reviewed controller checkout with matching current controller
maintenance policy for the selected disposable lab host and lab unit:

    playbookctl postcheck maintain/services/failed-service-recovery lab01 -g --source-root . --confirm-postcheck --format json

The controller policy schema and helper bundle bytes are unchanged.
No caller-supplied endpoint, port, path, service name or command is allowed.
No target-side sudo or target grant is needed for this read-only observation;
the controller policy, inventory and exact pinned SSH host key are required.
Policy/inventory are revalidated before and after each probe and at the end.
The target probe uses the same fixed HTTP backend as verifyctl, executed
from the target perspective, not the controller network. Destination is
127.0.0.1:18080, path /healthz, expected HTTP 200. No redirects, TLS,
authentication, body or arbitrary URLs. The lab fixture must provide this
endpoint on loopback; it is not installed or started by this release.

## Observation contract

One shared monotonic controller deadline, configurable 30–120 seconds
(default 120). Three rounds, each:

1. Fresh pinned systemctl show (fixed exact lab unit).
2. Fresh pinned target-loopback HTTP GET.
3. Fresh pinned systemctl show for the same unit.

Wait at least five seconds between the previous completed round and the
next round; at least ten seconds between first and last completed round.
No retry after failure; timeout or incomplete evidence is unknown.
Native state uses the existing strict H14 properties plus InvocationID,
ActiveEnterTimestampMonotonic and ExecMainStartTimestampMonotonic.
All six state observations must describe an enabled, loaded, active/running
service with successful Result, positive PID, supported type, no configured
automatic restart, zero NRestarts and the existing conservative state
preconditions. The nonzero invocation ID, PID, both monotonic timestamps
and restart counter must match throughout; timestamps must be nonzero and
consistent. Missing/invalid fields, alias, native warning or malformed
evidence never qualifies.

Result:
- condition_observed / 0: all three HTTP checks return exactly 200, all six
  systemd states agree and stability window established.
- verification_failed / 7: observed unexpected HTTP status, unhealthy state
  or different service instance.
- unknown / nonzero: missing or malformed evidence, connection/transport
  failure, timeout, early wakeup or other incomplete observation.
- policy_or_inventory_changed / 3: invalidated controller authorization.

verification_passed is true/false/null respectively. Individual component
flags stay null when a complete successful component was not established.
Sample summaries are bounded and contain HTTP status and instance agreement,
not raw native stdout, journal, HTTP body or invocation ID. Elapsed window
reports completed successful rounds; not a continuous trace. No attempt is
recorded or finalized. Native start was not attempted and repair_attributed
is always false. A prior operation cannot claim causality from this report.

## Scope and limitations

A loopback HTTP 200 proves only the chosen status endpoint responded.
It does not prove which process owned the socket, external availability,
authentication, database consistency or a complete transaction. A second
listener, a compromised target/root or a transient issue between samples
can defeat or escape observation. The lab configuration must establish
exclusive endpoint ownership and expected service behavior. Invocation ID
and monotonic timestamps are instance evidence, not cryptographic
attestation. The controller checks the SSH identity, not application TLS
identity. GET is intended to be read-only; routine access logs and runtime
effects remain possible. No supported Apache/nginx/MariaDB functional
profile is implied. Their approved endpoint/credentials/config/dependency
design is deliberately deferred rather than guessing service-specific checks.

## Acceptance matrix

Automated fixtures exercise healthy rounds, HTTP mismatch, failed manager
state, PID/invocation/timestamp changes within or between rounds, malformed
evidence, missing SSH pin, wrong unit, unsupported timeout, policy changes,
transport timeout, early wake and strict old postcondition validation.
Real disposable Debian 12 lab must verify exact systemd properties and
endpoint behavior, successful observation, delayed exit, instance switch,
HTTP 503 and unreachable HTTP, policy expiry mid-window, no state changes
or attempt accounting, and actual bounded SSH behavior. Repeat on Debian 13,
Rocky, openSUSE after initial acceptance. The independent verification still
needs binding to the same reserved attempt under a reviewed completion
protocol; controller observations cannot directly write root-owned ledger.
Do not enable service_apply until that, actual unit/config/dependency review,
privilege boundary, concurrent actor and crash tests are accepted.
