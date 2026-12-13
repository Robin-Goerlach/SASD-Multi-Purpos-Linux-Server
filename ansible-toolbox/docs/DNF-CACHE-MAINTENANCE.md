# H05 — DNF package download cache (0.31.5)

Unaccepted implementation candidate for disposable Rocky Linux 9 VMs with
DNF 4.14.x. No production execution, no playbookctl apply, no sudoers grant.
Debian Bookworm acceptance remains the first lab gate.

DNF clean packages removes cached package archives, including potentially
still downloadable and installed-version RPMs. Unlike APT autoclean it does
not select only obsolete downloads. Never use on offline hosts, recovery
caches or irreplaceable archives. Confirm disposability and take a snapshot.
No uninstall, clean all, metadata refresh, manual rm or automatic retry.
Upstream DNF 4.14 clean.py selects package filename patterns and acquires
metadata, download and RPM database locks. Distribution patches and actual
lock behavior require lab testing. Fixed cachedir/persistdir, cache-only
mode, disabled plugins and exit_on_lock are not a sandbox. Normal logs,
locks and persistence data may be written. Review trusted DNF configuration,
repository config, binaries, lock paths and conventional cache layout
separately. The cache override is not a test of original configuration.
No competing DNF/RPM or mount/configuration changes; quiescent VM only.
Prechecks cannot eliminate privileged races.

References:
- https://dnf.readthedocs.io/en/latest/command_ref.html
- https://github.com/rpm-software-management/dnf/blob/4.14.0/dnf/cli/commands/clean.py
- https://github.com/rpm-software-management/dnf/blob/4.14.0/dnf/repo.py

## Manual lab procedure

Trusted checkout, verified exact disposable host, separate approved root
context, snapshot and private JSON outside Git. Example only:

    {
      "sasd_allow_dnf_cache_cleanup": true,
      "sasd_dnf_disposable_lab": true,
      "sasd_dnf_cache_disposable": true,
      "sasd_dnf_lab_host": "lab01",
      "sasd_dnf_expected_mount": "/",
      "sasd_dnf_min_available_bytes": 1073741824
    }

Confirm actual mount and threshold. Do not set approvals globally or
override internal variables, skip tasks or use alert-supplied values.
First use existing pkgctl cache-size and diskctl usage/mounts.
For the authorized disposable VM only:

    ansible-playbook -i /secure/lab.yml playbooks/maintain/filesystem/dnf-cache-cleanup.yml --limit lab01 --become --ask-become-pass -e @/secure/dnf-lab.json --check

Check mode observes OS, installed RPM version, directory chains, cache tree,
mount and df/du; no DNF invocation or native lock acquisition. The tree
check rejects non-root ownership, writable-by-group/other entries, symlinks,
special files and hardlinked regular files. Legitimate unusual layouts may
be rejected. No automatic permission changes. Probes 20s, action 60s.
After independent review and separate authorization only, repeat without
--check on the disposable VM. Skip if capacity target already met. Report
native status and before/after capacity independently. Attempted does not
prove changed bytes; mount target is not a full mount identity guarantee.
Timeout or failure may leave partial changes. No rollback except snapshot
or separate backup. Verify separately on same confirmed host:

    verifyctl filesystem -g lab01 --mount / --min-available-bytes 1073741824 --format json

Require exit zero AND explicit data.verification_passed=true. Missing
postcheck is unknown. Delta may reflect other activity.

## Lab acceptance (not executed)

| Case | Expected |
| --- | --- |
| Missing approval, wrong target, OS, version or account | Reject |
| Symlink, nested mount, hardlink, unexpected owner | Reject |
| Valid check mode | No DNF invocation |
| Threshold already met | No cleanup |
| Disposable cached RPMs | Native package-only removal and independent capacity goal |
| Empty cache or inadequate gain | No false success |
| Real native lock held | Fail, no forced unlock |
| Native timeout or failure | Postcheck where reachable, failure/unknown |
| Changed mount or absent postcheck | Fail/unknown |
| Installed RPM database, metadata, unrelated files | Independent before/after comparison |

Record exact versions, cache file inventory, native rc, capacity, metadata
and package state. Restore snapshot between cases. No cleanup run in CI.
AlmaLinux, other DNF versions and Zypper remain separate validation targets.

## 0.31.11 reviewed mount and action evidence

Check mode now reports mount_identity (mount ID, major:minor, target).
Before apply add sasd_dnf_expected_mount_identity as the exact JSON string
from the independently reviewed preview. This is required even if the
capacity goal is already met. Apply compares the full observation and
rechecks it immediately before the action, then after. A matching mount
name alone is insufficient. These are namespace-local observations, not
an atomic lock or protection against remount races; the maintenance window
remains mandatory. A skipped cleanup is accepted only when the initial
capacity condition was already met. An expected action must have run and
returned zero. The actual final capacity condition is still required.
