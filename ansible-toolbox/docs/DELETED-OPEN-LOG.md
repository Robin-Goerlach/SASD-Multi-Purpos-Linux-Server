# H15 deleted-open log observation (0.34.0)

First read-only candidate, not an automatic recovery or lab acceptance.
The existing diskctl open-deleted/lsof diagnostic is unchanged. This
registered maintenance precheck narrows scope to the exact lab unit
sasd-log-reopen-lab.service and exact path
/var/log/sasd-reopen-lab/test.log. Neither fixture is installed yet.

Controller policy schema 2 requires exact target, pinned SSH host key,
playbook SHA256, non-root controller and SSH user, current approval
reference and constraints:

    {"unit":"sasd-log-reopen-lab.service","action":"reopen-log","minimum_allocated_bytes":4096}

Invoke from reviewed checkout:

    playbookctl precheck maintain/logging/deleted-open-log lab01 -g --source-root . --confirm-precheck --format json

No sudo or apply route. The fixed target Python probe observes exact
systemd identity, MainPID and invocation, /proc/PID/stat starttime,
same mount namespace, and root filesystem device. Twice inspect up to
256 descriptors of that main process using readlink/stat only. Exact
deleted-path suffix and nlink=0, regular file, same root device and
consistent device/inode/size/block count are required. No file content
is opened or read. Deduplicate by device/inode, sum logical bytes and
allocated bytes (st_blocks * 512) separately. Require unchanged
observations and manager/process identity. The target command has a
20-second outer native timeout; permission/race/format failures mean
unknown. No raw FD path, PID, inode or log contents are returned.

candidate_only means at least one matched unlinked file and allocation
at or above the policy threshold. Zero or lower observed allocation is
not proof that no deleted-open log exists elsewhere. The report does
not establish all holders, child process descriptors, mmap retention,
filesystem shared extents, snapshots, quotas or actual reclaimable
bytes. Proc access by the unprivileged SSH user will commonly be denied,
particularly for DynamicUser/root services. Do not loosen permissions
or install broad sudo to make this work. Mount namespaces and proc
observations are not an atomic snapshot. Sparse files may have much
larger logical than allocated size. Actual freed bytes may differ.

Future stages: dedicated lab fixture, narrowly scoped check-only
helper with exact target policy, independent filesystem baseline,
holder enumeration/identity and evidence retention; review documented
service-specific reopen semantics (never generic HUP); persist
attempt and verify new log inode/writes, old inode release, service
function and filesystem delta. Never truncate /proc/PID/fd entries,
delete logs, send arbitrary signals, restart or kill a service.
Security incident or evidence retention requirements block remediation.

No actual native target was contacted in 0.34.0. Bookworm VM acceptance
must cover positive and negative observation, duplicate descriptors,
sparse files, wrong filesystem/namespace, missing privileges, PID
reuse, race, permission denial and deadline. Then review Rocky and
openSUSE. H14 remains implemented-unverified and native apply disabled.

## 0.34.1 follow-up

A disposable static-user fixture and check-only delegated helper now exist. No deployment or reopen action. See [DELETED-OPEN-LOG-HELPER.md](DELETED-OPEN-LOG-HELPER.md). The initial unprivileged path remains unchanged in scope; manager output is now streamed under explicit limits.

## 0.34.2 follow-up

Delegated precheck now includes bounded cross-process FD and mmap evidence. The unprivileged report is unchanged. See [DELETED-OPEN-LOG-HOLDERS.md](DELETED-OPEN-LOG-HOLDERS.md).

## 0.34.3 follow-up

The disposable fixture implements a one-shot reopen mechanism and a separate internal planning model reviews evidence disposition and exact strategy. No native dispatch is released. See [DELETED-OPEN-LOG-REOPEN.md](DELETED-OPEN-LOG-REOPEN.md).

## 0.34.4 follow-up

Independent internal baseline and selected postconditions for the synthetic replacement are implemented. See [DELETED-OPEN-LOG-POSTCHECK.md](DELETED-OPEN-LOG-POSTCHECK.md). No released postcheck CLI or apply.

## 0.34.5 follow-up

Current internal H15 candidate development block is complete, not accepted. See [release boundary](DELETED-OPEN-LOG-RELEASE-GATE.md). Durable one-shot attempt accounting and integration rehearsal are internal only; no native apply.
