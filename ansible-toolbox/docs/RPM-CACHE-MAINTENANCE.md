# DNF and Zypper cache maintenance foundation (0.35.0)

Read-only candidate observation; no native package-manager invocation,
sudo, deletion, installation, refresh, metadata change, or apply.

APT remains unchanged, including its existing policy, helper artifacts,
lock and cleanup boundaries. DNF and Zypper share a new RPM observation
implementation and controller result model, and reuse the existing
schema-2 maintenance policy, playbook catalog, fixed SSH pin and
pre/post policy revalidation. Do not equate RPM format with identical
package-manager semantics. Future providers may share safety primitives
but must establish their own effective configuration and native locking.

## Initial fixed observation scopes

| Provider | OS ID and version family | Fixed observation path |
| --- | --- | --- |
| DNF | rocky 8/9/10 | /var/cache/dnf, repo/packages subtrees |
| Zypper | opensuse-leap 15.6/16.0 | /var/cache/zypp/packages |

These are proposed OS/profile selectors, not tested compatibility
claims. DNF4/DNF5, plugins, per-user cache, installroot, custom
repositories and cache path overrides require further provider review.
Other OS IDs and releases are unsupported in this initial observation.
Tumbleweed, Fedora, AlmaLinux and SLE are not silently inferred.
Read os-release without sourcing it. No provider auto-fallback.

For native package managers, consult:
- https://dnf.readthedocs.io/en/latest/conf_ref.html
- https://dnf.readthedocs.io/en/latest/command_ref.html
- https://manpages.opensuse.org/Leap-15.6/zypper/zypper.8.en.html
- https://manpages.opensuse.org/Leap-16.0/zypper/zypper.8.en.html

The DNF reference documents configurable/per-user caches and package-only
cleanup. Zypper distinguishes package and metadata caches and supports
custom package cache paths. This probe cannot establish those effective
settings. Never derive cleanup commands from the observation.

## Shared observation

The fixed target probe counts visible regular singly-linked root-owned
files with .rpm suffix, using allocation st_blocks * 512 rather than
logical file length. This does not authenticate RPM contents or prove
that each file is disposable. DNF metadata outside selected packages
subtrees is excluded. Zypper uses the selected package directory only.
No payload read, package command, recursive general filesystem scan
or raw name/path export. Directory-relative no-follow opens, root-owned
non-group/world-writable directories, fixed root device, rejection of
nested/ancestor mountpoints (including bind mounts), two unchanged
selected file snapshots, filesystem ID/geometry and root available
blocks. Missing permissions, missing path, inconsistent snapshots,
unexpected format or resource limit are unknown; observed unsafe entries
inside selected scope block a candidate. Ignored entries outside the
selected DNF package scope are not validated.

Limits per pass: 4096 entries, depth 5. Two passes share 12 seconds
monotonic; fixed native command timeout 20 seconds. No hard preemption
of kernel I/O. No native lock acquired. Reports never claim effective
configuration, native locking, reclaimable space or approval.
Same-device matching is not a proof of all mount races or trust in
root-controlled filesystem, ACL, mount namespace and kernel.

Initial planning gate accepts ext4/xfs only. Btrfs allocation and common
openSUSE subvolume layouts need separate review; a blocked/unknown
observation is preferable to broad cleanup. Do not change filesystem
or mount layout to satisfy this development probe.

## Controller route

Register two maintenance IDs with separate exact playbook hashes:
maintain/filesystem/dnf-cache-cleanup and
maintain/filesystem/zypper-cache-cleanup. The same schema-2 root-mount
threshold constraints used by APT are required. Provider derives from
the exact playbook ID, never a caller path or command. Example for a
reviewed isolated target with a private matching grant:

    playbookctl precheck maintain/filesystem/dnf-cache-cleanup lab01 -g --source-root . --confirm-precheck --format json

For Zypper use the exact corresponding ID. Only precheck is available;
privileged-precheck, maintenance-check and postcheck are rejected.
Direct YAML execution denies apply. Review candidate only is a
space-pressure and visible allocation classification; not authorization
or proof that a future cleanup will meet its threshold.

## Next stages

1. Native effective DNF configuration and Zypper libzypp configuration
   review, actual installed provider/version and plugin effects.
2. Dedicated check-only privilege/lock boundaries, independently pinned
   observations, safe package-only scope; no package or metadata removal
   until reviewed.
3. Independent postcondition, filesystem identity and durable execution
   boundary; actual Rocky and openSUSE disposable VM tests.

Tests use synthetic metadata, local temporary trees, policy and mocked
dispatch. Actual host/provider tests and all cleanup actions remain open.
No production deployment.

## 0.35.1 follow-up

DNF adds selected unprivileged DNF4 Conf.read, launcher and API version review. Unknown configuration, nonstandard settings or enabled plugins block the candidate. See [DNF-CACHE-CONFIGURATION.md](DNF-CACHE-CONFIGURATION.md). Effective privileged CLI and repo configuration remain unverified. Zypper and APT unchanged.

## 0.35.2 follow-up

Zypper adds selected static system/vendor configuration evidence, separate package/raw/solver paths, conservative drop-in/client/environment and retention-marker blockers. See [ZYPPER-CACHE-CONFIGURATION.md](ZYPPER-CACHE-CONFIGURATION.md). No native Zypper/libzypp invocation, native version verification or cleanup. DNF and APT behavior unchanged.

## 0.35.3 follow-up

Both RPM IDs now support exact delegated privileged-precheck for selected lock hints. No lock acquisition or release. See [RPM-CACHE-LOCKS.md](RPM-CACHE-LOCKS.md). The earlier precheck-only restriction applies to versions 0.35.0–0.35.2. No maintenance-check/postcheck/apply.

## 0.35.4 follow-up

Internal package-only profiles and independent selected protected metadata/package subset/space postconditions are implemented. See [RPM-CACHE-POSTCHECK.md](RPM-CACHE-POSTCHECK.md). No native command dispatch, public postcheck or apply.

## 0.35.5 follow-up

Current internal RPM candidate development block is complete, not accepted. Shared H15/RPM durable one-shot storage and internal integration rehearsal are implemented, outside the delegated check-only bundle. See [RPM-CACHE-RELEASE-GATE.md](RPM-CACHE-RELEASE-GATE.md) and [lab matrix](../lab/rpm-cache/acceptance-matrix.md). No native cleanup release.
