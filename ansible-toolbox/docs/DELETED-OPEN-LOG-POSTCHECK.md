# H15 independent baseline and selected postconditions (0.34.4)

Internal development snapshot. The root-console observation module is
not installed, exposed by a CLI, bundled into the delegated helper or
connected to native dispatch. No signal is sent, no log changed and
no durable attempt completed. H15 remains implemented-unverified.

## Separate observed conditions

A successful reopen request or journal message is insufficient. Verify
the same running service instance, new linked log inode, expected
synthetic replacement payload and writable descriptors, and absence
of the old selected process references. Measure filesystem availability
independently. These are separate observations, not proof of causal
repair or all kernel references.

## Baseline (internal capture)

From the reviewed trusted root-console context only, use the internal
capture function before a future reviewed attempt. It checks exact
on-disk fixture bytes; current boot ID; static service account and
process real/effective/saved/filesystem UIDs; exact manager invocation
and PID start time; mount namespace and root device; and private
0700 service-owned directory through trusted root-owned parents.
No arbitrary path, unit, PID, imported receipt or external approval.

Require exactly one old unlinked 64 KiB inode with two main-process
descriptors and positive observed allocation; require the replacement
name absent. Two bounded selected FD/maps scans must agree, show no
additional holders or mappings, and be bracketed by the same main
process/inode evidence. Capture the old inode identity, directory
identity, boot/instance identity, filesystem ID/block geometry and
available bytes (f_bavail * f_frsize) in a frozen in-memory Baseline.
This is not a reservation, persistent ledger or signed receipt.

## Postcheck

The same internal context may subsequently call verify on its fresh
Baseline. Start within 120 seconds of baseline capture. No exported
baseline is accepted through a public interface. The module requires:

- Same boot, static service UID, active/running manager invocation,
  process start time, mount namespace, root device and directory inode.
- No current matching deleted log in the main-process observation.
- A distinct linked regular replacement inode at the exact fixture
  path, mode 0600, service-owned, fixed 64 KiB size and same device.
- Exactly two observed writable main-process descriptors referring to
  the new inode, with expected final file position, checked twice.
- Exact synthetic reopen payload: read at most 64 KiB + 1 via the
  fixed directory FD, O_NOFOLLOW and O_NONBLOCK, after verifying file
  identity. Recheck identity after reading. Never read old deleted
  log content, other process content or arbitrary log paths; no raw
  content is returned. This is intentionally a special lab-only
  exception to the metadata-only check helper.
- Search for the OLD captured device/inode in two fresh selected
  process-leader FD/maps scans, even when no path or matching main
  descriptor remains. Require unchanged scans with no old selected
  reference. This reuses the 0.34.2 bounded scan implementation.
- Recheck service and replacement evidence; unchanged root filesystem
  ID and geometry. Two complete rounds, at least two seconds between
  completed samples and the next sample. Require the same replacement
  inode/metadata across rounds.

Baseline budget 30 seconds; two-round observation budget 60 seconds,
including bounded native manager reads and process scans. Monotonic
checks cannot preempt arbitrary kernel I/O; no outer privileged
execution deadline is released yet. Missing, changed, inaccessible,
oversized or timed-out evidence leaves the result unknown. Existing
scan limits remain. A busy host can fail strict consistency.

## Result contract

selected_conditions_observed is true only after both rounds. Report
only boolean conditions, sample count, old/new allocated bytes,
available before/after and signed available delta, and space_increased.
No raw PID, inode, path, boot ID, namespace, payload or descriptor
number is exported. A decrease, no change or increase in available
bytes is an observation, not automatically a failure/success:
the replacement consumes storage and other concurrent filesystem
activity may change availability.

verification_passed stays null; all_holders_verified,
reclaimable_bytes_verified, repair_attributed, approval_granted and
apply_enabled stay false. PID namespace visibility, hidden threads,
kernel-only references, shared extents, snapshots, inode reuse,
mount races and events between samples are not exhaustively proven.
Matching the synthetic payload and FD positions is evidence of a
prepared replacement, not continuous logging or the identity of
the writer. The fixture intentionally has no recurring log writes
or separate application endpoint.

## Acceptance and integration

Tests use mocked native observations and actual temporary synthetic
replacement/descriptor checks. No target contacted, no service
signal sent. Actual Bookworm lab acceptance must verify proc visibility,
effective fixture configuration, stable instance, replacement payload,
old selected references, filesystem baseline, negative/zero/positive
delta, missing or wrong replacement, stale baseline, restart/reboot,
remaining holders, timeout and concurrent actor changes.

Next increment: explicit H15 integration/release boundary and durable
attempt accounting design; retain the postcheck outside the check-only
bundle until reviewed packaging, evidence disposition, outer deadline
and actual lab acceptance are established. Do not treat this observation
as a release authorization or import a caller-supplied baseline.

## 0.34.5 follow-up

Internal one-shot reservation/completion and substituted integration rehearsal are implemented, outside the check-only bundle. See [DELETED-OPEN-LOG-RELEASE-GATE.md](DELETED-OPEN-LOG-RELEASE-GATE.md). No native signal dispatch or released postcheck.
