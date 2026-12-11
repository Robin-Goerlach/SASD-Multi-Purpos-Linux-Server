# Common service-operation coordination (0.36.3)

Internal development only. No start, restart, stop, isolation,
enablement change, new public command, sudo permission or installer.
Neither H14 nor inactive activation has native apply released.
Existing installed check-only artifacts remain byte-identical.

## Shared lock and attempt scope

Reuse the H14 root-owned 0700 directory
/var/lib/sasd-maintenance/service-recovery and its existing
root-owned 0600 empty .recovery.lock. Both new scenario wrappers
(failed-recovery and inactive-activation) enter the same lock
through service_operation.locked. The original H14 lock and this
new lock compete for the same inode, including between scenarios.
No second independent lock domain, automatic creation, deletion
or rotation. The exact lab unit remains sasd-recovery-lab.service;
no generic allowlist or production service support.

The common one-shot storage adds reservation.json and completion.json
to that directory, using the existing OneShotLedger (exclusive
creation, sync file and directory, preserve partial records).
Do not conflate this new host-local budget with H14's legacy
per-unit count and cooldown. Before reservation/revalidation the
existing sasd-recovery-lab.service.json must be valid, trusted,
and have count=0 and last=null. Missing, malformed, symlinked,
changed or nonempty legacy history blocks. No automatic migration,
reset, conversion or refund. Any legacy history, including verified
history past its cooldown, needs explicit later design/review.
This deliberately more restrictive rule avoids combining two
incompatible attempt-accounting semantics without acceptance.

The two new scenario paths share exactly one reservation;
provider/scenario changes, reboot, an unsuccessful or successful
selected result, missing completion or an expired grant do not
replenish it. Both completion and reservation names alone block
another reserve even if malformed. Reservation includes fixed
unit, scenario, random private attempt identity, policy and hold
digests, same-boot and wall/boot clocks. Completion is a separate
exclusive record of selected_conditions_observed, unknown or
not_dispatched, bound to exact scenario/id/boot and nondecreasing
clocks. No claim of verified repair. File/dir sync error and
uncertain partial write prohibit dispatch and may consume the
budget. Power loss, rollback, external root and storage behavior
require actual durability acceptance.

## Administrative coordination

Both scenarios require current independently stored activation
intent (running and reviewed-restart-permitted) and explicit
current clear hold with matching review reference. A non-clear,
expired, missing or malformed hold never authorizes either new
scenario. Failed-recovery additionally requires its original H14
target grant, same delegated local account and same review reference.
The activation grant is not a substitute for H14 permission.
This is a deliberately conservative intersection of policies,
not a new authority or administrator-facing policy schema.

Observe policy/hold and legacy state twice, with the held lock,
same boot and nondecreasing wall/boot clocks. Recheck the common
reservation budget and record before returning a private token.
After writing, reread and revalidate policy, hold, reservation
and legacy evidence. A failed post-write check leaves the attempt
spent/uncertain. Before any future simulated action, call revalidate
again under the same lock. Accounting for an unknown or not-dispatched
outcome can finish even if policy was revoked; no service operation
is authorized by finish. The selected outcome must be established
by the future trusted integration, not supplied by an external
caller. No positive approval or verification flags.

## Explicit compatibility and remaining gates

H14's existing delegated check and internal legacy rehearsal
remain unchanged. They do NOT read the new reservation or hold,
and the legacy check can still report a candidate. The existing
H14 native gate is still unconditionally denied. The shared lock
prevents concurrent access while held; it does not by itself
make old H14 code honor a persisted common reservation after
release. Both future native paths MUST consume the new common
boundary exclusively; do not call the legacy dispatcher as a
fallback or enable it independently. This increment does not
replace the old H14 rehearsal or release its attempt semantics.

Native systemd jobs and administrators do not take SASD flock.
An administrative hold writer/operation protocol and final
policy/manager revalidation are required before actual dispatch;
an observed clear hold is not a guarantee of no concurrent change.
No automatic hold updates. Do not execute a user-writable checkout
as root. Root directory replacement or external state tampering
is outside the current trust model. No lab provisioning or test
on real machines in this increment.

Tests use actual temporary lock/ledger files, synthetic policy,
and existing H14 clock and state model. Cover both lock directions,
both scenario orders, legacy history, missing/invalid state,
revocation, partial fsync, completion identity/boot/time and
unconditional release denial. Next: activation-specific independent
functional/stability observations, then integrate the common
boundary in test-substituted sequences and prepare VM acceptance.

## 0.36.4 follow-up

Both scenarios now have a common internal reservation-bound pre-action baseline and independent selected new invocation/listener/HTTP postcheck. See [SERVICE-OPERATION-POSTCHECK.md](SERVICE-OPERATION-POSTCHECK.md). No completion or native action by the postcheck; integration remains open.
