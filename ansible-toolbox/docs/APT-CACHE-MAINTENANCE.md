# H05 — obsolete APT download archives (0.31.4)

Implementation candidate, not an accepted or production-released operation.
One disposable Debian 12 (Bookworm), APT 2.6.x VM only. No playbookctl apply.
No broad privilege grant, automatic execution or deployment.

## Scope and rationale

Use native apt-get autoclean rather than apt-get clean: the Bookworm
2.6.1 source shows clean also touches lists/partial and binary caches.
Autoclean acquires the native download archive lock and removes cached
archives judged no longer downloadable by the locally available metadata.
APT::Clean-Installed=false further protects archives of installed versions.
No package install/removal, metadata refresh, forced lock removal, service
changes or manual rm. Binary cache filenames are explicitly empty to avoid
requesting generated binary caches. APT configuration, metadata and local
binaries must be trusted, standard and reviewed by the lab operator,
including Binary::apt-get overrides and native lock behavior.

References:
- https://manpages.debian.org/bookworm/apt/apt-get.8.en.html
- https://manpages.debian.org/bookworm/apt/apt.conf.5.en.html
- https://github.com/Debian/apt/blob/2.6.1/apt-private/private-download.cc

Autoclean may reclaim nothing. Cached packages may be valuable for offline
reinstallation, rollback or evidence; do not run on an isolated host, a
cache containing irreplaceable downloads, or stale/unreviewed metadata.
No rollback of deleted archives is possible unless separately backed up.
Confirm disposability and a viable re-download or restore path explicitly.
The target must be quiescent: no concurrent APT/dpkg, download, configuration,
mount or cache-directory changes; do not stop services automatically.
Prechecks are observational and cannot eliminate TOCTOU or privileged
races. Native locking is not a substitute for this maintenance window.
This is not a security sandbox or an operation-specific sudo boundary.

## Manual lab use

From a trusted matching checkout, select one independently verified VM
in sasd_targets; take a restorable snapshot. Use an already authorized
operator with a separate approved root execution context (e.g. interactive
become only on that disposable VM). No new sudoers entries. Never use
alert-supplied variables, arbitrary tags, start-at-task, or skip-tasks.
Use a private JSON file outside Git; illustrative values only:

    {
      "sasd_allow_apt_cache_cleanup": true,
      "sasd_apt_disposable_lab": true,
      "sasd_apt_cache_disposable": true,
      "sasd_apt_lab_host": "lab01",
      "sasd_apt_expected_mount": "/",
      "sasd_apt_min_available_bytes": 1073741824
    }

Booleans and byte threshold must be JSON booleans/integer, not strings.
The path must be the exact observed mount, not an assumed /.
The approval variables are mistake prevention, not authorization.
Never set them globally for all hosts.

First inspect with existing pkgctl cache-size and diskctl usage/mounts.
For the authorized disposable VM only, native check mode:

    ansible-playbook -i /secure/lab.yml playbooks/maintain/filesystem/apt-cache-cleanup.yml --limit lab01 --become --ask-become-pass -e @/secure/apt-lab.json --check

Check mode performs only the listed prechecks and initial measurements;
no APT cleanup or APT simulation, no mutation task, no success verdict.
After review, repeat without --check only for the separately approved
disposable lab experiment. Do not make a blanket sudo grant; do not use
these commands against production or inf01.

The native play requires an exact single host and mount, positive capacity
target, root context, Debian 12 and APT 2.6.x. It checks conventional cache
configuration, root-owned non-writable-by-group/other directory chain,
non-symlink directories, no nested cache mounts, only root-owned
single-link .deb files/lock and an empty partial directory. It rejects
custom layouts and unsupported names rather than guessing. Checks are
not an atomic proof; no configuration or path changes are permitted
during the experiment. No arbitrary path is used by the cleanup command.
Per-probe timeout 20 s, native autoclean 60 s; termination/failure may
leave a partially changed cache. No retry. Ordinary root Ansible temp
files/logs and query side effects are possible.

If observed available bytes already meet the requested threshold, skip
cleanup. Otherwise attempt autoclean once; the native task marks changed
conservatively if invoked, not as proof of bytes reclaimed. Re-observe
mount, df and du after attempted cleanup even on native nonzero exit,
where the target remains reachable. Report native rc, before/after bytes
and capacity condition separately; require both command success (if
attempted) and threshold met. No success claim if postcheck is missing.
Concurrent allocations can affect df; an observed delta is not attribution.

Finally verify from a separate existing non-root diagnostic inventory
on the same confirmed host, substituting the same exact mount and threshold:

    verifyctl filesystem -g lab01 --mount / --min-available-bytes 1073741824 --format json

Require exit zero AND explicit data.verification_passed=true. This
separate observation is not automatically dispatched by the playbook.

## Lab acceptance matrix — not yet executed

| Case | Expected outcome |
| --- | --- |
| Missing opt-in, wrong host, wrong OS/version, unapproved root | Reject before action |
| Unexpected cache path, symlink, nested mount, nonempty partial | Reject before action |
| Check mode with valid inputs | Observations only, cache unchanged |
| Capacity threshold already met | No native cleanup |
| Obsolete archive in disposable cache, threshold achievable | Native cleanup, verify actual bytes independently |
| No obsolete archives or insufficient gain | No false capacity success |
| Native archive lock held | Native failure; no forced unlock or retry |
| Native timeout or nonzero status | Postcheck where possible; failure, partial change possible |
| Mount identity or postcheck changes/unavailable | Fail/unknown, no retry |
| Installed package database and non-cache sentinel files | Compare independent before/after evidence; unchanged |

Use snapshots and a deliberately staged disposable APT cache with
controlled metadata, not real cached data. Do not create or delete lock
files to test contention; hold a real native lock in a disposable fixture.
Record exact commit, versions, before/after package database, list metadata,
cache file inventory, native result, independent verification and all
failures. Restore snapshot between cases. No acceptance claim from syntax
or static tests. DNF/Zypper and broader Debian versions remain separate.

## 0.31.11 reviewed mount and action evidence

Check mode now reports mount_identity (mount ID, major:minor, target).
Before apply add sasd_apt_expected_mount_identity as the exact JSON string
from the independently reviewed preview. This is required even if the
capacity goal is already met. Apply compares the full observation and
rechecks it immediately before the action, then after. A matching mount
name alone is insufficient. These are namespace-local observations, not
an atomic lock or protection against remount races; the maintenance window
remains mandatory. A skipped cleanup is accepted only when the initial
capacity condition was already met. An expected action must have run and
returned zero. The actual final capacity condition is still required.
Group/other-writable archive files are now rejected.\n