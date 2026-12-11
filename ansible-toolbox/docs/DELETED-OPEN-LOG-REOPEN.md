# H15 fixture-specific reopen semantics (0.34.3)

Implementation snapshot. Only the disposable lab application now knows
how to reopen its own synthetic log. No native dispatch in the toolbox,
no sudo permission for sending signals, no production service changes.

## Why reopen is provider-specific

A reload and a log reopen are not interchangeable. The meaning of a
signal depends on the application and its effective configuration;
sending SIGHUP to an unsupported process can terminate it. Workers
may retain old references even when the main process changes log files.
Do not infer a production strategy from this lab implementation.

| Profile | Status |
| --- | --- |
| sasd-log-reopen-lab.service | implemented fixture-specific one-shot request |
| Apache, nginx, rsyslog, MariaDB and other real services | unsupported; future version-specific research and acceptance required |
| generic SIGHUP, SIGUSR1, reload, restart or kill | not supported |

There is no signal dispatch builder, arbitrary PID or signal argument,
or maintenance action enabled by this release. The fixture's own
SIGHUP handler records only a pending request, not file operations.
The lab operator would request it manually only after the isolated
fixture and evidence disposition have been reviewed. The helper
continues to accept exactly --check-delegated, never an apply command.

## One-shot fixture contract

The static non-root lab account exclusively creates a 64 KiB synthetic
file and holds two descriptors to its inode. Once the operator has
confirmed that the synthetic inode is unlinked, the fixture can consume
one reopen request per process lifetime, even if preparation fails.

1. Verify both existing descriptors describe the same unlinked,
   regular, 0600, service-owned 64 KiB inode on the expected device.
2. Exclusively create a new file in the pinned private directory,
   with O_EXCL and O_NOFOLLOW. Refuse an existing file or symlink.
3. Write only the fixed synthetic reopen marker payload (64 KiB),
   sync, duplicate the new descriptor, check its identity and link
   count, and sync the directory.
4. Recheck that the old descriptors still point to the same unlinked
   inode and that the new linked inode is different.
5. Only after successful preparation, swap the descriptor pair and
   close the old handles. Continue the same service main loop.
   A fixed journal message is diagnostic, not independent proof.

On preparation error the old handles remain open and any partially
created new artifact is preserved. No retry, cleanup, truncate, unlink,
overwrite or rollback of a newly created file. A subsequent request
is ignored by the same instance. An interrupted or failed close is
not proof of recovery. No claims of exclusive reference ownership,
crash durability beyond the explicit syncs, or guaranteed net freed
bytes. Recreating the synthetic file itself consumes space, so even
a successful fixture reopen need not improve df.

The fixture code is intended for the disposable VM, not production
deployment. Unit file is unchanged, reviewed program bytes changed.
The H15 helper and reproducible bundle version/digest are updated to
0.34.3; older versions are rejected by the controller. No automatic
installation. Other check-only bundles are unchanged.

## Internal strategy and evidence review

log_reopen_strategy.py is an internal pure planning model excluded
from the delegated bundle. One exact lab unit/profile only. It
requires explicit review of synthetic origin, effective configuration,
service identity, evidence retention disposition, cleared security
incident, administrator intent, independent baseline and attempt
boundary. All missing items block the candidate. A single inode,
exactly two main descriptors, no other observed descriptors or
mappings and consistent selected holder evidence are required.

Review booleans are internal placeholders for future trustworthy
evidence producers. They are NOT externally accepted authorizations.
Even with every item marked true, the result is review_candidate_only
with approval_granted=false and apply_enabled=false. A separate
deny-only release gate cannot be opened by flipping a boolean.
The pure strategy does not call native operations or send signals.

Before releasing any real service reopen, explicitly establish whether
deleted log data may be released, including backup/retention and any
incident investigation. Closing the final reference can make evidence
unavailable. The current check helper reads no content and creates
no backup; it cannot establish that retention obligations are met.

## Tests and next increment

Tests exercise the actual fixture preparation functions against small
temporary files, not service logs: distinct inode, retained old handles,
existing file/symlink, linked old file, sync failure, one consumed
request and fixed strategy denial. No signal is sent in tests.
Actual Bookworm service invocation, manual lab request, real proc
evidence and SSH/sudo acceptance remain open.

Next: independent baseline and postcheck for stable service instance,
new inode and writes, disappearance of the prior selected references,
and filesystem allocation delta. Distinguish observed conditions
from causal recovery and require a durable attempt boundary before
any future native dispatch. No automatic retry.

## 0.34.4 follow-up

Internal fresh baseline and independent two-round selected postcheck are implemented, including old inode reference scans and separate signed filesystem delta. See [DELETED-OPEN-LOG-POSTCHECK.md](DELETED-OPEN-LOG-POSTCHECK.md). No native dispatch, durable completion or release.
