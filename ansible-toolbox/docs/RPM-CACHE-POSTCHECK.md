# RPM package-only strategy and independent selected postcheck (0.35.4)

Internal development model. No native command dispatch, new privilege
rule, helper bundle entry, CLI, automatic cleanup or application to a
real target. Existing APT/RPM delegated helper artifacts are unchanged.

## Native command profiles (documentation, not an execution adapter)

The DNF4 reference describes clean packages as cached package removal.
The openSUSE Leap Zypper manual describes clean without options as
downloaded-package cache cleanup, distinct from metadata/all options.

- https://dnf.readthedocs.io/en/stable/command_ref.html
- https://manpages.opensuse.org/Leap-15.6/zypper/zypper.8.en.html
- https://manpages.opensuse.org/Leap-16.0/zypper/zypper.8.en.html

The two internal strategy descriptions identify these commands only.
They are not executable argv. Never infer scope from the command name
alone: version, repository retention rules, plugin effects, effective
privileged configuration, lock lifetime, and native side effects require
actual provider acceptance. No broad clean all, metadata expiration,
database repair, package removal, arbitrary path or fallback command.
Even full internal review booleans only yield review_candidate_only.
There is an unconditional deny-only native release boundary.

Review must establish recoverability of downloads, including offline
hosts, unavailable repositories, retention policies and incident/evidence
preservation. Downloaded packages are not universally disposable.

## Independent observation

The root-context internal module captures an in-memory Snapshot,
not an importable receipt. Never run a user-writable checkout as root.
No external API or installer invokes this module. It observes the fixed
standard package tree via the existing bounded metadata scan and the
following protected scopes:

| Provider | Selected protected metadata |
| --- | --- |
| DNF | /var/cache/dnf except exact repo/packages subtrees; /etc/dnf; /etc/yum.repos.d |
| Zypper | /var/cache/zypp except exact packages subtree; /etc/zypp |
| Both | exactly one direct trusted RPM DB directory: /var/lib/rpm or /usr/lib/sysimage/rpm |

A legacy symlink, additional mount, missing protected root, untrusted
ownership/mode, hardlinked file, unknown file type or oversized scan
blocks evidence. Common RPM DB aliases and openSUSE symlink/subvolume
layouts therefore need review; do not change production layouts to
satisfy this implementation. The scope does not include every possible
configuration override, installed file, external database, user config,
log, or protected path.

Compare directory identities, ownership, modes and selected regular
file fingerprints (inode, size, timestamps, allocation, owner/mode,
link count) and group IDs. Read no protected file content or package
payload. Directory mtime/size may change when a package subtree is
removed, so cross-attempt directory comparisons retain identity and
mode/owner/group, while each single scan checks full directory
metadata stability. This is selected metadata equality, not proof of
byte-for-byte preservation or database integrity. A protected state
change blocks positive evidence even if it is benign or concurrent.

Same boot, trusted vendor OS release, root mountinfo, root device,
filesystem ID/geometry, package directory identity and database
location are required. No extra mounts in selected scopes; ext4/xfs
only. Two complete snapshots must agree except free-space measurement
and capture time. Private identifiers, names and metadata never appear
in the result. Per snapshot: existing package scan limits and 8192
protected entries total, depth 8. Capture budget 25 seconds; baseline
age at verification start at most 120 seconds; postcheck budget 60
seconds with two complete captures separated by at least 2 seconds.
Monotonic guards cannot preempt arbitrary kernel I/O.

## Result contract

The remaining observed packages must be a strict subset (for positive
progress) of original inode/metadata records; new/modified packages
invalidate the scope. Require positive reduction in both count and
allocated bytes, unchanged selected protected metadata and the
specified minimum root available bytes. Reuse APT's pure numerical
space-condition calculation, not APT native lock or dispatch semantics.
Free-space delta is signed and independent of package reduction;
other actors or storage behavior can change it. Even satisfying the
minimum with a negative delta is possible. No assertion that a native
command ran, that all caches were emptied or that space was causally
reclaimed. Partial progress or no progress is reported distinctly.

selected_conditions_observed can become true; verification_passed
remains null. all_protected_state_verified, repair_attributed,
reclaimable_bytes_verified, native_lock_verified, approval_granted and
apply_enabled remain false. Missing/changed observations or deadline
violation result in unknown/blocked selected conditions. No cleanup
or retry is triggered.

## Acceptance and next step

Tests cover profile/review denial, actual temporary-tree exclusion and
metadata changes, symlink/limit denial, snapshot consistency, package
subset/metadata protection, signed deltas, stale or unavailable
evidence and root boundary. No native operation or actual VM test.
Next: internal attempt-bound integration and durable one-shot
accounting, lab acceptance checklist, and remaining native lock,
scope, configuration and packaging gates. Do not release cleanup.

## 0.35.5 follow-up

The selected postcheck is connected to an internal test-substituted rehearsal with durable reservation/completion and policy/lock revalidation. See [RPM-CACHE-RELEASE-GATE.md](RPM-CACHE-RELEASE-GATE.md). No native adapter, released CLI or apply.
