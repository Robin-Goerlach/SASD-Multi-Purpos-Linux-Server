# H15 bounded cross-process inode reference observation (0.34.2)

Read-only development increment. No apply, signals, reopen, file deletion,
truncation, production deployment or real target acceptance.

The original unprivileged precheck remains limited to the main process
and retains its report schema. The delegated helper now reuses the same
internal exact main-process observation including device/inode keys and
process identity. Those internal keys never leave the target. When no
matching unlinked inode is seen, the cross-process scan is skipped.

## Selected observation scope

For already identified unlinked lab inodes, inspect the numeric visible
process leaders in /proc. This is intentionally not an unrestricted
diagnostic command; the fixed helper has no PID, inode or path arguments.
For each leader, compare process start time before and after the
observation, inspect open FD metadata via stat (never open the underlying
file) and parse maps metadata. Compare device/inode identity, not filename,
so additional references through other pathnames are considered.
For memory mappings, compare the kernel's device major/minor and inode.
Count matching mapping rows (VMAs), not unique mapped bytes or file size.
Even a mapping without an open user FD can retain the inode.

Take two bounded observations, require unchanged observed process roster,
start times and matching FD/mapping identities, bracketed by the exact
main-process observation. A missing process, denied proc access, malformed
output, limit, changed identity or timeout blocks positive evidence. If
additional FDs in other processes or any mappings are observed and the
allocation threshold is reached, the controller returns blocked/7 with
additional_references_observed instead of candidate_only. No automatic
removal of references or processes. If no additional reference is seen,
candidate_only is still only a candidate, never approval.

## Resource bounds

Per pass: 256 visible process leaders, 512 FDs per leader, 8192 total FDs,
512 KiB maps text per leader, 8 MiB total maps text, 32768 total map rows.
The two passes share a 12-second monotonic holder-observation budget
including the bracketing observations. Existing helper alarm (20 seconds)
and native timeout (25 seconds) remain. Proc reads and kernel waits are
not hard-preempted by the monotonic checks. Exceeding any limit fails
closed rather than returning a truncated successful report.

The report contains only counts, scope, scan status and snapshot status:
observed_process_count, holder_process_count, main_fd_count,
other_fd_count, main_mapping_count, other_mapping_count. No path, log
content, PID, file descriptor number, inode, address or process name
is exposed. Controller strictly validates cross-field consistency and
recomputes decision. The holder count counts leaders, not threads.
Allocated bytes continue to be deduplicated by inode, not by descriptor
or mapping.

## Remaining limitations

Scope is visible process leaders and their FD and maps observations,
not all task-specific FD tables, PID namespaces, hidden processes or
kernel-only references (e.g. queued SCM_RIGHTS, io_uring registered files).
An isolated process may have a different thread FD table. A stable
double observation is not an atomic kernel snapshot. Device/inode matches
do not establish exclusive ownership or actual free-space delta; shared
extents, snapshots and other filesystem effects remain outside proof.
A busy host may never satisfy the strict unchanged roster requirement.
We deliberately do not loosen these constraints to obtain a positive
result. all_holders_verified and reclaimable_bytes_verified stay false,
as do approval_granted and apply_enabled.

## Artifact and acceptance

The H15 helper bytes and report contract change to 0.34.2. Build the new
reviewed artifact using log_reopen_bundle; controller expects the new
digest/version and rejects the older helper rather than falling back.
No automatic installation/update. Other helper bundles are unchanged.
Existing target and controller grant schemas and fixed route remain.

Tests include malformed maps, alternate path, device mismatch, actual
small temporary mapped/unlinked file in the test process, extra FD and
mmap counts, changed snapshots, limit, permission denial, identity race,
no-inode skip and strict controller decision. Real Bookworm process
visibility and privilege acceptance are outstanding. In disposable lab
review positive fixture, additional holders, mmap-only retention,
permission restrictions, thread and namespace gaps, races and resource
limits. Do not send signals or attempt remediation. Next: reviewed
service-specific reopen semantics and evidence-retention gate, then
independent filesystem and functional verification.
