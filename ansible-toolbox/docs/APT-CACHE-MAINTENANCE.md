# H05 — APT cache maintenance, 0.31.0 (preflight candidate)

This milestone implements a policy-gated read-only preflight, not
a privileged cleanup. The historical APT playbook has been replaced
by a safe disabled-apply candidate: even native Ansible outside check
mode fails its assertion. No sudoers rule, package installation, cache deletion, or production
rollout is enabled. 0.31.1 adds a standalone root-side check-only
helper; see [APT-TARGET-HELPER.md](APT-TARGET-HELPER.md).

## Sequence

    playbookctl show maintain/filesystem/apt-cache-cleanup --source-root .
    playbookctl policy-validate --source-root .
    playbookctl policy-check maintain/filesystem/apt-cache-cleanup lab01 \
        -i /absolute/private/hosts.yml --source-root .
    playbookctl precheck maintain/filesystem/apt-cache-cleanup lab01 \
        -i /absolute/private/hosts.yml --source-root . --confirm-precheck --format json

Examples are only for a separately confirmed disposable lab target.
The APT playbook SHA-256 changes in 0.31.0; an old policy grant
must fail validation and must not be automatically updated. The
administrator reviews the new file and explicitly reissues the grant
if appropriate. See MAINTENANCE-POLICY.md. No policy is created by
the toolbox. precheck requires the active inventory host in sasd_targets,
local policy match, explicit flag and existing authorized non-root
SSH access with strict known_hosts checking. No apply command exists.

The probe uses a fixed native Ansible ad-hoc command, target Python
stdlib and apt-config. It reads /etc/os-release, /proc/self/mountinfo,
statvfs and bounded cache directory metadata. apt-config reads the
effective non-root configuration with a minimal environment, and
its exact returned assignment is compared, never evaluated as shell.
A configured path other than /var/cache/apt/archives blocks the
candidate. Only Debian 12/13 and ext4/XFS root mounts are initially
supported. RAID/LVM backing those filesystems is fine in principle,
but needs lab verification. Btrfs, overlay, derivatives, alternate
mounts and nonstandard cache configurations are deliberately not
eligible in this version. Same st_dev alone is insufficient:
ancestor, cache and nested mount targets (including bind mounts)
are rejected, and both root VFS and superblock flags must show rw.
Directories must be root-owned and non-group/world-writable, not
symlinks. The namespace and trusted kernel remain assumptions.

Nonrecursive inspection counts only visible singly-linked root-owned
regular .deb files, on the root device and without group/world write.
It excludes lock and partial directory entries, and treats other
unexpected entries as blockers. It reports count and allocated
bytes (st_blocks * 512), not names or contents. At most 4096 entries,
512 KiB mountinfo, 16 KiB os-release and 4 KiB apt-config output;
fixed outer remote timeout 20 seconds and controller timeout 30
(default, configurable 1..120). Missing, denied, oversized or malformed
evidence fails or remains unknown. Partial directory is intentionally
not traversed (normally private to _apt); its contents and package
manager concurrency are not checked. Mount and filesystem observations
are non-atomic and may change. The non-root apt-config result does not
establish root-side effective configuration or privileges.

## Result meanings

| decision | Meaning | exit |
| --- | --- | --- |
| candidate | observed root available <= policy trigger, compatible visible path/mount, packages observed | 0/planned |
| not_needed | observed free bytes above trigger, compatible path/mount | 0/not_needed |
| blocked | incompatible or unsafe observation | 7/blocked |
| no_visible_reclaimable_packages | no observed allocated top-level package bytes | 7/blocked |
| unknown | unsupported/unavailable or probe failure | 5 or backend failure |

Both successful observations are not an authorization or verification.
Always check exact host, policy and playbook SHA-256, execution_mode,
status and decision, not just exit code. approval_granted,
preconditions_verified, privileges_verified and execution_enabled
remain false; verification_passed null. No target action follows.
Allocated bytes are not guaranteed reclaimable: open files, concurrent
activity, sharing and filesystem behavior affect actual results.
The separate pure postcondition classifier is prepared and unit-tested,
but not invoked as a proof of an executed maintenance operation.
For independent post-measurement use the existing verifyctl filesystem
with the exact policy minimum and root mount. Never infer causality
from changed free bytes alone.

## Target-side privilege design and remaining implementation

Do not grant generic Ansible become, arbitrary command execution,
Python interpreters or an unrestricted apt-get sudo rule. The future
target component must be a fixed, root-owned, separately installed
operation-specific helper, with no arbitrary command/path/config
arguments, a trusted target-side policy bound to the maintenance account,
local time validity and thresholds, and independent local enforcement.
Install and review only on a disposable VM at its console before
exposing a narrow invocation to the controller. No helper installation
or privilege grant is supplied in this release.

The helper must repeat all relevant observations under its actual
effective identity with a sanitized environment and trusted APT
configuration. It must reject unsafe cache entries including partial
contents, check exact mount identity, acquire a dedicated maintenance
lock, respect native APT locking (never disable locking or remove lock
files), recheck the trigger immediately before action and use only
the native fixed apt-get clean operation. APT clean removes cached
download files in archives and partial, not installed packages; it
may compromise offline reinstall capability. APT configuration
hooks and effective directory overrides require explicit review.
No autoremove, update, upgrade, package installation/removal, forced
lock removal, log deletion, or arbitrary cleanup. No real execute
until the root helper and policy are implemented and accepted. The
controller must also bind the grant to the actual verified SSH host
key (not merely IP), re-read policy before dispatch, and record
failure, unknown completion and independent verification separately.
No retries, scheduler or monitoring decision engine.

## Laboratory acceptance before enabling apply

- Debian 12 disposable VM, ext4 or XFS, ordinary authorized account.
- Exercise no policy, stale digest, wrong host/UID/key, invalid/expired
  grant, missing apt-config, redirected archives, non-root cache
  ownership, symlink, same-device bind mount and nested mount.
- Compare precheck data with native df and apt-config at console;
  test above/below/equal trigger, empty cache and malformed output.
- After implementing the separate helper, test actual native lock
  contention, root config and partial contents, permission denial,
  concurrent request, interruption, successful and insufficient cleanup.
- Preserve installed packages, package database, logs, backups and
  unrelated data. Verify root available bytes independently with
  verifyctl and compare package state before/after. Record exact
  commit, policy, helper version, test observations and reviewer.
- Repeat on Debian 13; Raspberry Pi only after its own explicit
  authorization and review. No production fault injection.

Reference: https://manpages.debian.org/bookworm/apt/apt-get.8.en.html
Reference: https://manpages.debian.org/bookworm/apt/apt-config.8.en.html

0.31.1 implements the target-side check, not the actual cleanup. It adds a separate default-deny root policy, local account validation, native lock checks and empty partial validation. The controller's remote precheck remains unprivileged; root helper invocation is deliberately not exposed to it yet.

0.31.2 adds mandatory controller-side SSH host-key pinning and policy revalidation for precheck. Review and migrate policy to schema 2 at the controller console before using it. See [MAINTENANCE-SSH-TRUST.md](MAINTENANCE-SSH-TRUST.md). Actual privileged dispatch and apply remain disabled.

0.31.4 supersedes the earlier proposed apt-get clean implementation with a narrower archive-only unlink candidate under held native locks. See [APT-CLEANUP-CANDIDATE.md](APT-CLEANUP-CANDIDATE.md) for the actual implementation, independent pinned postcheck and release gate. No apply entry point is enabled.
