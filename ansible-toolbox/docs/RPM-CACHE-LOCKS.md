# RPM cache privilege and selected native lock evidence (0.35.3)

Read-only development increment. Native lock acquisition, package
manager invocation and cache cleanup are not implemented. Existing
APT, H14, H15 and scratch helper artifacts are unchanged.

## Why native locking cannot be generalized

DNF4 uses several PID-file protocols and, in newer implementations,
a separate clean-command lock. Its short flock while examining a PID
file does not represent the entire operation lifetime. libzypp uses
a global lock whose root can be overridden. Package hold definitions
in /etc/zypp/locks are not a transaction mutex. APT's POSIX lock
implementation must not simply be reused for RPM providers.

References:
- https://github.com/rpm-software-management/dnf/blob/master/dnf/lock.py
- https://github.com/rpm-software-management/dnf/blob/master/etc/tmpfiles.d/dnf.conf
- https://github.com/rpm-software-management/dnf/blob/master/doc/release_notes.rst
- https://opensuse.github.io/libzypp/zypp-envars.html
- https://github.com/openSUSE/zypper/blob/master/src/Zypper.cc

Selected marker paths (not a complete version-specific lock inventory):
DNF4 download_lock.pid, metadata_lock.pid and clean_command.lock
under /var/cache/dnf; rpmdb_lock.pid under /var/lib/dnf;
log_lock.pid under /var/log. Zypper /run/zypp.pid. Custom cache,
persistent/log directories, installroot, DNF5, direct RPM clients,
PackageKit, alternate lock roots and namespaces remain unverified.

## Observation only

Fixed parent directory descriptors, trusted root-owned regular
single-link marker metadata, no symlink following. No marker payload
read, PID interpretation, lock acquisition, creation, deletion,
truncation, process signalling, or stale lock repair. Missing parent
is unknown. Any existing marker (even empty) requires review.
Read at most 512 KiB and 8192 rows of /proc/locks, identify selected
device/inode matches including waiters, compare two observations
within 8 seconds. No raw PID, path, inode or kernel row is exported.
Malformed/changed/unavailable/oversized evidence fails closed.
No selected hint observed is NOT proof of exclusive access or that
the provider is idle; kernel lock views can be namespace-dependent,
PID protocols outlive kernel locks, and new activity can start
immediately after a snapshot. All positive lock/exclusivity flags
remain false. The root helper is limited to this observation and
does not run the DNF library or Zypper.

## Shared check-only boundary

Reuse apt_target trusted directory/file access, local account
resolution, UTC grant validation, delegated identity and timeout
primitives. One reproducible stdlib zipapp, separate exact provider
arguments --check-dnf and --check-zypper. No arbitrary paths or
commands. Build with rpm_cache_bundle as non-root; never install
or run a user-writable checkout as root. The intended installed
artifact is /usr/local/libexec/sasd/rpm-cache-check, root-owned
0755. Independent root-owned 0600 policy at
/etc/sasd-maintenance/rpm-cache.json, one exact provider/account/
UID, root mount, increasing byte thresholds, validity window
maximum 30 days. Null example grant denies all. Fixed trusted
/usr/lib/os-release restricts distribution profile; actual native
provider version remains unverified. Revalidate target grant and
OS evidence around the observation. 15-second helper alarm and
20-second remote timeout; kernel waits are not hard-preempted.

Controller selects provider only by exact registered playbook ID,
uses existing schema-2 controller policy, host key pin and
revalidation. privileged-precheck calls only the matching fixed
sudo command with noninteractive flag. Strictly verify report
schema, caller, helper version and expected artifact digest,
provider, target thresholds and policy evidence. No automatic
installation or sudoers modification. Configure exact reviewed
sudo rules only on disposable lab targets after independent
review. No general sudo or Python permission. Both successful
hint classifications are returned as blocked/7; this is intentional.
privileged_check_completed is not native_lock_verified or approval.
Unprivileged precheck remains unchanged. No maintenance-check,
postcheck or apply route is released for either RPM provider.

## Acceptance

Tests exercise bounded kernel rows, waiter matching, absent/present
markers, changed observations, permission denial, deadlines,
temporary files, policy, helper artifact and pinned report/route
validation. Actual Rocky/openSUSE VM acceptance remains open:
validate installed version-specific lock protocol, concurrent
package-manager actors, no side effects, effective root config,
repo and preservation settings, exact sudo delegation and
SSH pin. Before any future dispatch, establish native acquisition
semantics across the entire operation, not a check-then-clean gap.
Do not acquire APT locks for RPM managers or invent a replacement
lock for other applications. A private SASD lock only coordinates
SASD operations. Next: package-only strategy and independent
postcheck model, no cleanup release.
