# H14 target-side recovery policy and durable attempts (0.33.1)

Internal development core only: no installed helper, sudo rule, privileged
entry point, remote mutation or service start. The existing 0.33.0
playbookctl precheck remains unchanged. This module is not intended to
be run from an administrator's user-writable checkout as root.

## Separate target policy

Fixed path on the future target: /etc/sasd-maintenance/service-recovery.json,
root-owned single-link regular file, mode 0600. All parent directories must
be root-owned, not symlinks and not group/world writable. The empty example
has grant=null and denies all operations. No policy writer or automatic
provisioning. Illustrative grant (not a deployable policy):

    {
      "schema_version": 1,
      "grant": {
        "account": "ops",
        "uid": 1001,
        "unit": "sasd-recovery-lab.service",
        "action": "start-failed",
        "approval_ref": "H14-LAB-01",
        "not_before_utc": "2026-12-10T00:00:00Z",
        "expires_at_utc": "2026-12-11T00:00:00Z",
        "max_attempts": 2,
        "cooldown_seconds": 300
      }
    }

One exact unit per target grant, selected from the existing supported
service names. No alias, generic command, restart, stop or network-service
exception. UID and local account must agree with the future trusted
delegated identity (not arbitrary caller input). Controller intent must
match unit and action exactly. Validity is [start,end) in UTC, at most
30 days. Re-read the same target policy and account before dispatch;
changed bytes or identity deny. Controller policy and target policy are
independent, neither grants sudo or proves unit/configuration safety.
The sample is intentionally empty; do not install a grant automatically.

## Persistent host-local attempt state

Fixed root-owned directory /var/lib/sasd-maintenance/service-recovery,
mode 0700, with a pre-provisioned empty regular .recovery.lock (0600)
and a pre-provisioned file per reviewed unit, e.g.
sasd-recovery-lab.service.json (0600). Initial file schema, for a new
unit only after explicit console review of existing history:

    {"schema_version":1,"unit":"sasd-recovery-lab.service","count":0,"last":null}

No automatic creation, reset, rotation, deletion or renewal of attempt
history. Missing, malformed, symlink, hardlink, unsafe mode or changed
state blocks. The future administrator must preserve the state across
reboots, restores and policy renewal; restoring stale snapshots or
manual edits can defeat the budget, so this is not tamper-proof against
root, disk rollback or a compromised kernel. Use a local filesystem
with working flock, atomic rename, fsync and durable storage. Do not
put this state on NFS, ephemeral filesystems or shared cluster volumes.
Actual filesystem/power-loss acceptance is still required.

One nonblocking host-local flock serializes all H14 units, including
different controllers targeting the same host. The lock is held from
inspection through future reservation, dispatch and completion; never
replace its inode. This does not exclude external systemd actors, native
automatic restarts or manual administrator actions. No distributed HA
lock is claimed.

Attempt limits: 1–3 total attempts per unit until administrator review;
renewing a grant or changing its approval reference does not reset
the count. Cooldown: 300–86400 seconds, applied after verified completion.
A policy may tighten or loosen the limit within that range; count
does not reset. Reservations consume an attempt before dispatch,
with atomic file replacement and fsync of file and directory. A failed
write or uncertain durability is never permission to dispatch. After
a crash, interrupted/unknown/failed attempts block further automation
even after cooldown. Only verified completion is eligible for a later
attempt, subject to remaining budget and cooldown. No automatic refund.

Both UTC wall clock and Linux CLOCK_BOOTTIME are checked. Same boot:
require both deltas; across boot IDs require the full cooldown in the
current boot uptime as well as elapsed wall time. Backward clock
observations block. This is conservative, not a trusted external clock
or proof against deliberate clock/snapshot manipulation. The policy
window still depends on accurate target UTC.

## Future helper protocol (not exposed)

Under one host lock: load/revalidate the exact target policy, establish
unit/configuration/dependency evidence, check attempt eligibility,
durably reserve, recheck policy/state, perform one narrowly scoped
start (not yet implemented), observe independent state and functional
stability, then record verified/failed/unknown for the exact reservation.
If the process dies or evidence is incomplete, leave the attempt
reserved or unknown. The internal finish method is not a verifier;
a future trusted workflow must establish completion before using it.
No command-line or remote caller can invoke these state transitions
through the toolbox in this release.

## Acceptance

Automated tests use disposable directories, real flock, atomic rename
and fsync; root ownership checks alone are substituted for non-root CI.
Test cases cover strict grant schema, policy/caller mismatch, expiry,
no automatic initialization, unsafe links/modes, lock replacement,
cross-unit contention, persisted budget, renewal, cooldown boundaries,
reboot, backward/forward clock jumps, failed/unknown/reserved attempts
and simulated fsync failure before/after rename. Still required:
real root-owned fixture, concurrent processes/controllers, process kill
at each transition, crash/reboot and storage durability, sudo boundary,
unit/dependency/config review and independent functional verification.
No production acceptance or service execution.

## 0.33.2 follow-up

The standalone check-only helper now reads policy and attempt eligibility under the host lock. It does not mutate the ledger. The internal start sequence remains gated off. See [SERVICE-RECOVERY-HELPER.md](SERVICE-RECOVERY-HELPER.md).
