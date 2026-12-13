# H05 — Zypper package download cache (0.31.6)

Unaccepted implementation candidate for one disposable openSUSE Leap 16.0
VM with exactly Zypper 1.14.93 (documented baseline, not a recommendation
to downgrade). Other versions and libzypp distribution patches need review.
No production execution, no playbookctl apply, no sudoers grant.
Debian Bookworm acceptance remains first.

## Scope

The native clean default targets package caches, not the metadata options
-m, -M or -a. Cached RPMs may include still downloadable or installed
versions. Explicitly confirm that all repository cache contents in scope
are disposable, no offline/recovery dependency, and snapshot the VM.
Unlike APT autoclean, no obsolete-only guarantee. Zypper may also clean
separate install/download-only files in /var/cache/zypper/RPMS; this
candidate refuses any entries there, checks its parent and directory type
and ownership, and rejects mounts in the separate area. It may remove an
empty directory. The standard package cache tree must contain only
root-owned directories and single-link regular *.rpm files, with no
group/other writable entries or symlinks. Non-RPM files including
.keep_packages and .no_auto_prune are rejected, not removed.
Do not defeat retention markers to run this candidate.
Nested package-cache mounts are rejected. The fixed package-cache
override is not a validation of every configured cache or repository.
Review trusted zypp configuration, repo aliases, installed binaries,
lock handling and paths manually, including custom/temporary locations.
Require quiescent VM: no concurrent package operation, mount, directory
or configuration changes. Native Zypper/libzypp synchronization is used
without bypass; actual lock contention and timeout behavior remain lab
tests. No manual unlock, metadata refresh, install, removal, or retries.
No network sandbox; ordinary native logs, locks and derived data may
be written. Observational guards do not eliminate races.

References:
- https://manpages.opensuse.org/Leap-16.0/zypper/zypper.8.en.html
- https://github.com/openSUSE/zypper/blob/master/src/commands/repos/clean.cc
The upstream master command source is supplementary, not proof of the
exact installed release's libzypp behavior.

## Manual lab use

Trusted checkout, exact independently verified disposable inventory
host, separately authorized root context, snapshot and private JSON.
Example only:

    {
      "sasd_allow_zypper_cache_cleanup": true,
      "sasd_zypper_disposable_lab": true,
      "sasd_zypper_cache_disposable": true,
      "sasd_zypper_lab_host": "lab01",
      "sasd_zypper_expected_mount": "/",
      "sasd_zypper_min_available_bytes": 1073741824
    }

Confirm actual mount and threshold. No global approval, alert-supplied
values, internal variable overrides or skipped tasks. First use existing
pkgctl cache-size and diskctl usage/mounts. For the disposable VM only:

    ansible-playbook -i /secure/lab.yml playbooks/maintain/filesystem/zypper-cache-cleanup.yml --limit lab01 --become --ask-become-pass -e @/secure/zypper-lab.json --check

Check mode observes OS and installed RPM version, paths and contents,
mounts, df/du; no Zypper invocation or lock acquisition. Each command
probe 20s; native cleanup 60s. The action is fixed Zypper non-interactive,
no-refresh, no-cd, explicit standard pkg-cache-dir, clean. Only repeat
without --check after independent review and separate authorization
on this disposable VM. Skip cleanup if goal already met. Report native
status and before/after capacity independently. Attempted does not
prove reclaimed bytes; delta may reflect other activity. Mount target
alone is not full filesystem identity. Nonzero exit or missing evidence
fails; partial changes possible on timeout. Restore from snapshot or
backup only. No automatic retry.

Independently verify using the same actual mount and capacity goal:

    verifyctl filesystem -g lab01 --mount / --min-available-bytes 1073741824 --format json

Require exit zero AND explicit data.verification_passed=true.

## Lab acceptance (not executed)

| Case | Expected |
| --- | --- |
| Missing approval, wrong target, OS, version or account | Reject |
| Symlink, nested mount, hardlink, unexpected owner | Reject |
| Retention marker or non-RPM file | Reject; preserve file |
| Separate RPMS directory populated or unsafe | Reject; preserve downloads |
| Valid check mode | No Zypper invocation |
| Threshold already met | No cleanup |
| Disposable repository RPMs | Native package-only removal; independently verified capacity |
| Empty cache or inadequate gain | No false capacity success |
| Real native lock held | Fail/timeout without forced unlock |
| Native failure/timeout or unavailable postcheck | Failure/unknown; no retry |
| Installed RPM database, raw/solv metadata and unrelated files | Independent before/after comparison |

Record exact versions, native result, capacity and file inventory,
metadata and installed package state. Restore snapshot between cases.
No actual cleanup in CI, no acceptance of Leap 15.x/Tumbleweed or
other versions. Native path/lock behavior and real SSH remain open.

## 0.31.11 reviewed mount and action evidence

Check mode now reports mount_identity (mount ID, major:minor, target).
Before apply add sasd_zypper_expected_mount_identity as the exact JSON string
from the independently reviewed preview. This is required even if the
capacity goal is already met. Apply compares the full observation and
rechecks it immediately before the action, then after. A matching mount
name alone is insufficient. These are namespace-local observations, not
an atomic lock or protection against remount races; the maintenance window
remains mandatory. A skipped cleanup is accepted only when the initial
capacity condition was already met. An expected action must have run and
returned zero. The actual final capacity condition is still required.
