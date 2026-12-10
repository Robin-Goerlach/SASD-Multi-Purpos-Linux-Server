# APT target helper — local root safety check, apply disabled

This is a standalone target-side Python standard-library component,
not a new controller CLI or automatic installation. The existing
controller precheck embeds only the shared observation section of
src/sasd_admin/apt_target.py. The separately reviewed target file
adds a local root-side check. No command in this release removes
packages, deletes cache files, invokes apt-get clean, creates native
lock files or installs sudoers configuration.

## Local console preparation (disposable Debian 12/13 VM only)

Review the exact source at the committed revision and record its SHA-256.
At the VM console, a root administrator may copy the reviewed file
to a private root-owned directory (e.g. /usr/local/libexec/sasd, no
group/world write), with root ownership and mode 0644. Check every
ancestor directory and the Python executable for trusted ownership.
Never run a user-writable checkout or a user-controlled virtual
environment as root. No automated installer is supplied. The following
is the intended local invocation of that reviewed installed copy:

    /usr/bin/python3 -I -S /usr/local/libexec/sasd/apt-cache-check.py --check

This is not a sudo command for the monitoring account. Do not expose
it via sudo, SSH forced command or Ansible become yet. The code checks
real/effective UID 0, isolated interpreter mode and no site processing.
Those checks do not prove physical console presence or the original
invoking account; the lab operator enforces the console restriction.

The target policy is separate from the controller policy and is
read only from /etc/sasd-maintenance/apt-cache.json, mode 0600,
root-owned, no links and no group/world-writable ancestor directories.
No path override or writer. The example policy has grant=null and
therefore denies by default. An administrator may review and create
the fixed file locally; do not overwrite existing configuration.

Illustrative structure (not a deployable grant):

    {
      "schema_version": 1,
      "grant": {
        "account": "ops",
        "uid": 1001,
        "not_before_utc": "2026-12-10T00:00:00Z",
        "expires_at_utc": "2026-12-11T00:00:00Z",
        "trigger_max_available_bytes": 1073741824,
        "required_min_available_bytes": 2147483648
      }
    }

The intended non-root target account and numeric UID must match one
unambiguous local /etc/passwd entry; _apt must also exist. Local file
accounts only, not LDAP/NSS accounts. Root and _apt cannot be the
maintenance account. Maximum validity 30 days, UTC [start,end), exact
integer thresholds, root mount only. The policy proves neither the
current caller identity nor remote authorization. The future dispatch
must bind the actual invoking account and exact approved host/key and
intersect controller and target constraints; neither may extend the other.
No approval token, remote mutation or reusable lease is emitted.

## What the helper actually checks

1. Root-side policy and local account consistency.
2. Effective standard APT cache path under a minimal environment,
   supported Debian release, ext4/XFS, writable root mount, no separate
   cache/ancestor/submount, expected root-owned directory chain and
   no unexpected visible top-level cache entries. This reuses the
   controller preflight observation logic; no duplicate implementation.
3. Debug::NoLocking absent or explicitly false. Other values block.
4. Try to acquire nonblocking POSIX record locks on existing standard
   dpkg frontend, dpkg database, APT lists and archive lock files.
   Open existing files without create, truncate or symlink follow,
   verify regular root-owned single-link inode, detect replacement
   at open and reject duplicate inodes. All four locks are held while
   checking the observations; descriptors close on normal or error exit.
   Missing or busy files block, no lock file is created or removed.
5. Repeat the cache observation while the locks are held and inspect
   partial. The partial directory must be same-device, mode 0700,
   owned by root or the local _apt UID, and empty. Even a legitimate
   partial download blocks this initial candidate; nothing is deleted.
6. Classify candidate/not_needed/no_visible_reclaimable_packages from
   observed available bytes and the target policy.

The helper has a 20-second ordinary deadline and each apt-config
query has a five-second/4 KiB capture limit. Directory/file bounds
and nofollow checks reduce risk, not guarantee against an uninterruptible
kernel wait, concurrent administrator changes, mount namespaces or
a compromised privileged host. Lock acquisition temporarily interferes
with other package processes and is therefore not a routine polling
operation. It is an explicit check, not a pure zero-side-effect probe.
Once released, a different process can acquire a lock immediately.
Lock availability at check time is not a reservation for a future
apt-get invocation; native apt-get must acquire its own lock. The
fixed standard paths are deliberately conservative and not proof
that all APT configuration/lock paths and hooks are standard.
The current helper does not establish dedicated maintenance serialization
or the complete configuration-hook trust boundary.

## Result contract

Successful checks are status planned (candidate) or not_needed,
exit 0; no visible reclaimable package bytes are blocked/7.
Invalid or unsafe policy/layout, lock contention or nonempty partial
are blocked/7, missing or unavailable local evidence error/5, ordinary
deadline error/6, unsupported arguments blocked/3. Native errors and
paths are not echoed. Every response reports changed=false,
apply_enabled=false, approval_granted=false, caller_identity_verified=false,
verification_passed=null. On a completed observation, the helper reports
that the native locks were held and partial was empty during the check;
these are historical observations, not current guarantees.

No actual target helper invocation occurred during development. CI
tests policy/account parsing, disposable fixture files, a real two-process
POSIX lock conflict, lock release, symlink/missing lock rejection,
shared observation code and denial of apply. The actual Debian native
lock layout, APT behavior, target privileges and filesystem still need
the disposable-VM console acceptance described in APT-CACHE-MAINTENANCE.md.

## Before implementing actual apply

Review effective APT configuration and hooks, exact native paths and
package-manager concurrency, target caller identity, SSH host-key
binding, immutable installed code, dedicated per-host operation lock,
and a strictly limited target privilege invocation. Recheck all
conditions immediately before mutation; never carry forward a prior
check as approval. Native apt-get clean manages its own archive lock;
do not hold conflicting POSIX locks across spawning the command, and
never disable native locking. Preserve installed packages, package
database, unrelated data and logs. Independently verify free bytes
afterward. No unrestricted sudo or general interpreter permissions.
Only after disposable-VM acceptance may a separately reviewed apply
path be enabled.

References:
https://manpages.debian.org/bookworm/apt/apt-get.8
https://manpages.debian.org/testing/apt/apt.conf.5.en.html
https://sources.debian.org/src/apt/3.3.8/apt-pkg/contrib/fileutl.cc

0.31.3 adds a separate delegated check-only entry point, installed executable path and caller identity validation. The historical console procedure above remains valid for --check; delegated use requires the separate reviewed privilege boundary in [APT-DELEGATED-CHECK.md](APT-DELEGATED-CHECK.md). No apply is enabled.
