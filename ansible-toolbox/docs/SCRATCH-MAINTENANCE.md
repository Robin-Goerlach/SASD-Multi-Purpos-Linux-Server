# H06 — dedicated disposable scratch candidate (0.32.0)

This release implements an internal preflight and cleanup candidate,
not a public privileged command, installed helper, producer utility
or remote dispatch. Only disposable fixture files are removed by
the tests. APPLY_ENABLED is false. No actual /tmp cleanup is enabled.

## Scope and producer contract

The fixed directory remains /tmp/sasd-remediation. It is not a general
temporary-file directory: only trusted root-side SASD producers may
write explicitly disposable, reproducible scratch data here. Never
store logs, evidence, backups, user data, application state, sockets,
database files or other necessary information. The ordinary /tmp and
/var/tmp trees and other users' files are completely out of scope.
The root-owned 0700 workspace must be on the writable ext4/XFS root
mount, with a root-owned sticky 1777 /tmp and no separate or nested
mounts, even same-device binds. No directory recursion.

The future administrator creates two permanent root-owned 0600
single-link regular files in the workspace: .sasd-disposable-v1
with exactly "SASD disposable scratch v1\n" and .sasd.lock (empty).
No automatic adoption or creation. Existing contents must be reviewed.
Every producer and the cleanup helper must cooperate using an exclusive
flock on the same persistent lock inode before opening or modifying
workspace data. Producers write work-IDENTIFIER.tmp; when genuinely
finished and safe to discard, close all file handles, rename to
discard-IDENTIFIER.tmp while holding the lock, and never subsequently
use the disposable file as input. A name alone cannot prove lifecycle
semantics; the producer contract is required. No application producer integration
has been accepted yet; 0.32.1 supplies the local API. A noncooperating root process
or external cleanup policy defeats the assumptions.

Only plain root-owned 0600 single-link regular files, on the root
device, with conventional ASCII names are accepted. work- files are
always preserved. discard- files qualify only when their atime, mtime
and ctime are all at least seven days old. Future timestamps cannot
qualify. ctime means the rename or metadata change resets the waiting
period; it is not creation time. Timestamp precision, relatime/noatime,
wall clock accuracy and open file descriptors limit what age proves.
Unknown files, links, directories or unsafe modes block the entire plan.
Maximum 4096 entries; no file content or names reported. The marker
and lock are never deletion candidates.

The historical tmpfiles example is changed to directory creation
without an age parameter; the historical apply YAML is now blocked
outside Ansible check mode and has no become tasks. Neither change
affects any already deployed file or timer. Before accepting the new
contract, review all effective tmpfiles and other /tmp cleanup rules
including inherited parent-directory rules; ensure none can touch
this workspace independently, or do not use it. Merely changing the
example to '-' does not exempt it from other cleanup policies.
Do not install or overwrite configuration automatically. The scratch
playbook digest changed; existing grants fail validation and require
explicit review/reapproval.

## Internal policy, planning and execution

Reuse controller schema 2 with the exact scratch playbook ID/digest,
host, Ed25519 pin, account, time validity and byte thresholds.
The future target policy lives at /etc/sasd-maintenance/scratch.json
(root-owned 0600, trusted ancestors). It uses the existing local
target grant schema: exact non-root account/UID, UTC validity max
30 days, low trigger and greater required minimum. Shipped example
grant=null. The internal root candidate reuses target-side trust,
policy/account validation and the shared available-space function;
no callable sudo/SSH interface is supplied. The supplied caller
tuple is not identity attestation; a future reviewed privilege
boundary must establish it. Effective trigger is min of both,
effective minimum is max of both.

The candidate verifies mount identity, workspace and parent inode
identity, marker, lock, target policy and validity while holding the
cooperative lock. It scans metadata, reports active/recent/eligible
counts, eligible allocated bytes, root available bytes and decision.
No target-side approval is emitted. A 30-second monotonic ordinary
deadline is checked at guard points, not a hard kernel deadline.

Internal execute_plan rechecks the guard and each candidate's
inode/metadata including atime and age, uses directory-relative
unlink, largest allocated files first, and stops when the measured
minimum is achieved. It never follows symlinks or removes directories.
The root candidate's apply gate cannot be enabled by policy or CLI.
The fixture tests call execute_plan directly only with temporary
descriptors. No real privileged apply path is exposed. Locks and
checks are not an atomic kernel transaction; concurrent privileged
changes, noncooperating producers, clock jumps and uninterruptible
I/O remain limitations. Deleted scratch files are not reversible.
Allocated bytes are not guaranteed reclaimed bytes. Results reuse
the APT cleanup completion field contract, preserving unknown/partial
outcomes; independent pinned root measurement integration for H06
remains to be implemented.

## Acceptance and next work

- Verify disposable VM, exact root and scratch mount, root owner/modes,
  marker, no existing foreign contents or effective automated cleanup.
- Implement/review cooperating producer lifecycle; test real locks,
  readers, recent discard, active work, clock skew and wrong files.
- Test missing/unsafe marker, policy expiration, wrong UID/key, symlinks,
  hardlinks, separate/bind/nested mounts, partial failure, no improvement
  and independent postcondition. Preserve unrelated files.
- Build a separately reviewed standalone target helper and fixed
  check-only transport using the existing APT trust model; no generic
  become or broad sudo rule. Integrate the independent pinned postcheck.
- Review actual apply and run native lab acceptance on Debian 12/13
  before enabling any real operation. No production fault injection.

H05 APT laboratory/privileged apply gates remain open in parallel.
No automatic scheduler, retry, repair decision or production deployment.

0.32.1 adds the explicit work_file/release API and standalone reproducible check-only bundle. See [SCRATCH-PRODUCER-API.md](SCRATCH-PRODUCER-API.md). Remote dispatch and apply remain disabled.

0.32.2 integrates the scratch helper into pinned delegated and combined readiness checks, with independent root baseline measurements. See [SCRATCH-WORKFLOW-ACCEPTANCE.md](SCRATCH-WORKFLOW-ACCEPTANCE.md). Actual privileged apply and laboratory acceptance remain open.
