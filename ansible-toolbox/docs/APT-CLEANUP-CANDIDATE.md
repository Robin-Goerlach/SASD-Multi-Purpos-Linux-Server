# H05 APT archive cleanup candidate — 0.31.4

The actual file removal algorithm and an independent pinned postcheck are
implemented as internal components. This release intentionally does not
expose an apply command, install a privileged helper, or authorize real
cache removal. The existing check-only installed helper remains 0.31.3;
its bytes and digest are unchanged. Controller toolbox version is 0.31.4.
The new candidate is not imported by the standalone root check helper.
APPLY_ENABLED is a code-level false release gate, not a configurable
option. Do not patch this gate on a live system.

## Deliberate narrower design

Instead of calling apt-get clean, the candidate removes only individually
checked, top-level standard archive .deb files using directory-relative
unlink. This avoids launching a privileged APT cleanup command, invoking
its configuration hooks, or releasing the native locks before launching
a separate cleanup process. It is not identical to native APT clean.
Partial files, lock files and any unexpected entries are not removed.
The existing nonempty partial blocker remains. Offline reinstall
capability may be lost for the removed cached downloads.

The future orchestration is fixed to /var/cache/apt/archives on the
supported writable ext4/XFS root filesystem of Debian 12/13. It reads
the target grant and matches the actual intended account, intersects
controller and target thresholds, observes the layout, checks native
locking and holds all four existing native record locks throughout
the candidate operation. The archive lock also serializes cooperating
instances of this candidate. This is not a guarantee against software
that ignores locks or a privileged actor changing configuration.

Before any removal the complete nonrecursive archive directory is
scanned under its trusted directory descriptor. It must contain
a regular native lock, a partial directory and only conventional
ASCII-named root-owned, singly-linked, non-group/world-writable regular
.deb files on the root device. Symlinks, hardlinks, subdirectories,
unexpected files and more than 4096 entries block the plan. The
observed package count and allocated bytes must match the plan.
Every selected file's inode and metadata fingerprint is rechecked
immediately before unlink relative to that same directory descriptor.
The guard checks current root/cache identity and mount layout, target
policy bytes and validity, empty partial, and a monotonic 30-second
ordinary deadline during the cleanup loop. This is not an atomic
check-and-unlink kernel primitive; trusted directory ownership and
cooperating package locks are necessary assumptions. A privileged
actor or uninterruptible kernel wait remains outside this guarantee.

Largest allocated files are selected first; stop when the measured
required free-space minimum is reached. If the trigger is no longer
met before beginning, no removal. No arbitrary path/command, recursion,
wildcards, package installation/removal, log deletion, or retries.
No filename output. A failed/interrupted syscall yields unknown if
any removal was attempted, with confirmed count and allocated bytes
separate. These bytes are not guaranteed reclaimed space. There is
no rollback of removed cache files and no assumption that a failed
response proves no change.

## Independent observation

The future runner can call apt_postcheck.run separately over the
same pinned host key, using an unprivileged fixed df invocation for
the exact root mount. It reuses verifyctl.filesystem_bytes and requires
the combined minimum. Missing/malformed results and stderr warnings
never pass. A positive measured condition is distinct from evidence
that the cleanup completed or caused the improvement. The internal
classifier preserves unknown operation outcomes even if the later
measurement meets the threshold. Neither component is an exposed
apply or postcheck CLI in this release.

## Tests and release acceptance

CI uses actual unlink only on temporary fixture files, without sudo
or remote connections. Tests cover goal-based stopping, no need,
unexpected entries, changed inode/metadata, a failure after one
confirmed removal, no improvement, and independent postcheck failure.
Test ownership substitution is limited to disposable fixtures.
No production cache is touched. Actual APT lock path compatibility,
configuration trust, root-side policy/caller integration and native
Debian filesystem behavior remain unaccepted.

Before enabling a real apply entry point:
- complete the existing SSH and exact sudo check-only lab gates;
- review native APT configuration/lock paths and package manager
  concurrency, and integrate the candidate into a reviewed standalone
  helper, with no arbitrary controller arguments or trust expansion;
- design the exact trusted request/effective-constraint contract,
  re-read both grants before dispatch, and enforce target-side policy;
- on disposable Debian 12 then 13 VMs, verify native contention,
  safe cache ownership, actual .deb fixtures, partial/lock preservation,
  unchanged installed package state, interruption and low/no reclaim;
- independently check root free bytes with the pinned df path and
  verifyctl, record exact versions, policy digests and evidence;
- retain unknown/partial result semantics, no automatic retry,
  and obtain explicit administrative acceptance before release.

No deployment, production permission, monitoring scheduler or
automatic recovery decision is supplied.

0.31.5 composes the readiness chain and adds strict completion evidence validation. See [APT-WORKFLOW-ACCEPTANCE.md](APT-WORKFLOW-ACCEPTANCE.md). No apply entry point or integrated privileged mutation helper is released.
