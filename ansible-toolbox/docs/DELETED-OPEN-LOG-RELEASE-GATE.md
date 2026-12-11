# H15 integration and lab release boundary (0.34.5)

Development block complete for the current internal candidate, not lab
acceptance. No released native apply, signal dispatcher, postcheck CLI,
new sudo permission or automatic installation. The existing H15
check-only artifact remains version 0.34.3, with unchanged bytes.

## Internal durable one-shot boundary

Reuse H14's trusted-directory, stable nonblocking flock, bounded JSON,
file trust and clock primitives. H15 deliberately uses a separate fixed
state directory /var/lib/sasd-maintenance/log-reopen and preprovisioned
empty .recovery.lock, root-owned mode 0700 and 0600 respectively.
No provisioning/reset command. No cross-scenario global lock is implied.

A future reviewed root context may reserve exactly one attempt in that
directory. Use exclusive creation of reservation.json, mode 0600,
validate file identity, sync the record and directory under the lock.
The reservation records a private attempt ID, exact unit, target policy
digest and wall/boot clock evidence. Any existing reservation or
completion name blocks another attempt, even if malformed, incomplete,
unreadable or a symlink. No retry after reboot or after successful
selected observation; no refund/reset/automatic deletion. An uncertain
write or sync blocks the caller; a partial record is preserved. The
boundary relies on the trusted local filesystem honoring fsync and
administrator preservation of state. Storage faults, crash before
durability, snapshot rollback and external root changes are not proven.

Completion is a separate exclusive synced record bound to the exact
reservation and same boot with nondecreasing clocks. Outcomes:
selected_conditions_observed, unknown or not_dispatched. None means
verified repair. A failed completion never refunds the attempt.
Private state stays on the target, not in Git or controller output.

## Integration rehearsal

log_reopen_integration.py combines the local grant/caller checks,
locked eligibility, independent baseline, exact fixture strategy and
internal evidence-review placeholders. A planning call is read-only.
The rehearsal takes a substituted test callback, not a native dispatch
adapter, and is not exposed by any CLI, bundle or remote operation.
It must hold the H15 lock throughout. Reserve before the simulated
request, then recapture and compare exact boot/instance/directory/old
inode/filesystem identity. Refresh the baseline for postcheck; allow
free-space variation, not inode metadata variation. Recheck policy,
lock and allocation threshold before the callback and policy/lock
afterward. The 150-second orchestration budget requires 60 seconds
left for independent two-round observation. The budget is not hard
preemption of filesystem/kernel calls or arbitrary test callbacks.
No native signal is implemented. Native apply always calls the
existing deny-only gate.

Only complete selected postconditions may record
selected_conditions_observed; verification_passed remains null.
Unknown or interrupted result consumes the reservation. An exception
before the callback may record not_dispatched. A partial reserve is
not proof of a reusable budget. Tests use disposable state directories
and substituted observations only.

## Remaining release gates

- Actual Bookworm VM acceptance of installation, SSH pin, delegated
  check-only helper, process visibility, fixture and postconditions.
- Effective manager profile, privilege boundary, independent review
  of all reference limitations and actual service identity.
- Evidence disposition, retention and incident review; never close
  the final reference to real log evidence without approved disposition.
- Trusted privileged packaging, attempt-bound native dispatch design,
  outer execution deadline and reviewed postcheck completion contract.
- Concurrent actor, interrupted reservation/dispatch, disk-full and
  power-loss acceptance. No claim that a private flock controls
  external administrators, systemd or other maintenance scenarios.
- Independent verification of selected conditions and filesystem
  availability; no causal attribution or continuous logging proof.

Use the existing disposable fixture and previous H15 lab documents.
Record commit, helper digest, OS/kernel/systemd version, test case,
expected/observed result, private evidence reference and pass/fail/not
tested. Never mark CI or mock execution as VM acceptance. Do not
exercise native apply: the operation is not released. The next
independent development block is provider-specific package cache
maintenance (DNF/Zypper); H15 remains implemented-unverified.
