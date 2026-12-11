# RPM cache integration and lab acceptance boundary (0.35.5)

Current internal development block complete; implemented-unverified.
No native cleanup command, installer, sudo change, new public
maintenance-check/postcheck or apply route. The delegated RPM helper
remains 0.35.3; its bundled modules are unchanged. Existing APT
and H14 helper code is unchanged. No actual target contacted.

## Shared durable one-shot storage

Extract the storage-only implementation from H15 into one_shot_ledger.
H15 keeps its original fixed unit, directory, schema and public
internal wrapper methods. The RPM wrapper uses a separate host-local
fixed directory /var/lib/sasd-maintenance/rpm-cache (root 0700)
and preprovisioned empty .recovery.lock (root 0600). The common
implementation reuses the established H14 trusted directory, nonblocking
flock, bounded parser and clock primitives. No automatic provisioning,
reset, rotation, deletion or refund is provided.

Both RPM providers share the same one-shot budget on one host. A
reservation.json or completion.json name, even malformed, partial
or symlinked, blocks subsequent attempts. Reservation records are
created exclusively, mode 0600, synced with the directory under
the lock. Completion is a separate exclusive record bound to the
exact provider, private attempt ID, same boot and nondecreasing
clocks. Outcomes: selected_conditions_observed, unknown,
not_dispatched. None means verified recovery. Reserve before the
simulated request. A failed fsync or interrupted operation does
not allow another attempt. A failed reserve can leave a partial
record; an unsuccessful return is not proof of a free budget.
Power-loss durability depends on storage and administrator
preservation of the state; VM rollback or external root actions can
invalidate it. This lock does not coordinate APT, H14, H15 or native
RPM clients. Native lock acquisition and the cross-operation policy
are still open.

## Internal integration rehearsal

No public entry point and no native dispatch adapter. Only trusted
internal test seams are used to exercise the sequence. Review
booleans and controller observation are placeholders/review inputs,
not administrator authorization tokens. Do not execute a
user-writable checkout as root. The root-context model requires:

1. Exact provider and all internal review fields; held scenario lock.
2. Current independent target grant, caller identity and constraints.
3. Strict provider precheck decode and review_candidate_only.
4. Unspent host RPM budget and absence of selected lock hints. No
   selected hint observed is NOT proof of native exclusive access.
5. Fresh independent root snapshot with space pressure and nonzero
   visible allocation; count/allocation consistent with precheck.
6. Revalidated policy, identical selected hints, matching boot and
   adequate remaining time. Durable reservation.
7. Fresh root snapshot, unchanged provider, filesystem identity,
   packages and selected protected metadata. Recheck pressure,
   policy, lock hints and remaining time.
8. Test-substituted simulation only; no package-manager operation.
9. Independent two-round postcheck, exact selected conditions,
   policy/lock revalidation and durable outcome.

Total monotonic budget 150 seconds; retain at least 60 seconds
for postcheck. This is not a hard outer deadline and cannot
preempt arbitrary test callbacks or kernel I/O. Abort, unknown
evidence and partial outcomes never trigger retries. No positive
approval or verification flag is set. Manual review remains
required after every outcome. Native apply unconditionally denies.

## Lab acceptance work order

First preserve a clean disposable VM snapshot; record actual OS,
kernel, Python, provider and library versions, mount layout,
configured cache roots, RPM DB location/aliases, helper digest
and commit. Use only a confirmed non-production single target and
an explicit review/approval of the check-only installation. No
credentials, real host inventory or private native output in Git.
Reproduce the existing Debian Bookworm suite before new providers;
then Debian 13 regression; then Rocky 8/9/10 and openSUSE Leap
15.6/16.0 as available. An untested profile remains unaccepted.
No need to migrate filesystems or disable plugins to pass the lab.

### Stage A: check-only acceptance

Use the prior policy and helper documentation. Independently
review exact installed artifact, ownership, no general Python
or sudo permission, and matching controller/target grants.
Pin the host key through a trusted channel. On an explicitly
confirmed lab host with the required policy and inventory:

    playbookctl precheck maintain/filesystem/dnf-cache-cleanup lab01 -g --source-root . --confirm-precheck
    playbookctl privileged-precheck maintain/filesystem/dnf-cache-cleanup lab01 -g --source-root . --confirm-privileged-precheck

Use the exact zypper-cache-cleanup ID on the corresponding lab.
Expected privileged result remains blocked/7 even if no selected
hint is observed; no cleanup. A wrong provider, absent grant,
wrong account, host key mismatch, tampered helper, extra argument
or unsupported command must deny. Capture private before/after
evidence of config, RPM DB, caches and provider side effects;
document any unexpected writes or library behavior.

### Stage B: provider semantics to establish independently

Review DNF4 vs DNF5 launcher/library, actual root configuration,
plugins, repositories, package retention and native lock lifetime.
Review Zypper/libzypp version, vendor/system/drop-in precedence,
root/user/CLI environment, repository-specific paths, services,
retention marker, native lock root and actual package-only scope.
Observe concurrent native package managers and alternate RPM
clients without attempting to remove their locks. Confirm complete
operation locking semantics, including start/finish/crash boundaries,
before proposing an actual native adapter. Review common RPM DB
symlinks, Btrfs/subvolumes, separate /var and any excluded metadata
or vendor-config locations. A static metadata comparison is not
byte integrity or full transaction verification. Installed software
and offline recovery material require independent protection.
No native apply test through SASD exists in this release.

### Stage C: accounting and fault acceptance

Exercise the internal rehearsal only in a controlled test harness
with synthetic observations and disposable state directories.
Confirm exclusive create, cross-provider budget, concurrent
lock denial, interrupted reservation, fsync/disk-full errors,
reboot, backward clock, wrong completion identity, stale baseline,
changed policy/lock/cache/protected state, insufficient time and
postcondition failure. Reproduce storage durability on a disposable
VM before any release decision. A test callback is not a native
dispatch interface.

Record expected and observed result, pass/fail/not tested, private
evidence reference, commit, OS/provider/kernel versions and
reviewer. Do not count mocks or CI as VM acceptance. Use
[lab matrix](../lab/rpm-cache/acceptance-matrix.md).

## Outstanding release gates

Actual Rocky/openSUSE acceptance; effective root provider and
repository settings; native lock acquisition across the actual
operation; explicit retention and offline recovery review;
trusted packaging; native package-only side-effect verification;
outer execution deadline and crash/concurrency acceptance; complete
protected-scope review and independent postcheck integration.
No native cleanup authorization in this version. Move independent
development to the next registered service/network scenario,
while keeping H05/H06/H14/H15 and RPM lab gates visible.
