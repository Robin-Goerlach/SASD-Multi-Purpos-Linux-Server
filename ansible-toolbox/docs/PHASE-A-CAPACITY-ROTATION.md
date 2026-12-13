# Phase A: temporary capacity, rotation and resource ceilings

0.31.2 — diagnostic implementation, not target acceptance.

Run from a trusted checkout on an explicitly authorized disposable test host.
Replace lab01 with the confirmed inventory name. The existing single-target
runner is unchanged; no implicit privilege, new runtime dependencies or
automatic decisions. Each probe has a 20-second GNU timeout; the overall
controller deadline and output limits remain applicable. Target/internal
output is not hard-bounded by the controller limits.

## H04 — temporary paths and inode exhaustion

    playbookctl run diagnose/filesystem/tmp-usage lab01 -g --source-root . --confirm-diagnostic --format json

The existing df byte query, optional du -x -B1 -d1 directory summaries
and their output contract remain; a required df -Pi query adds inode capacity
for /, /tmp and /var/tmp. These can be on the same filesystem; do not sum
their df values. Some filesystems lack conventional inode accounting.
df measures the filesystem, not the directory. du reports visible allocated
bytes, not total logical size, unlinked open data or all private mount
namespaces. A partial du result, permission error or timeout is not zero
usage. du may incur significant I/O and -x does not exclude same-device bind
mounts. No deletion, mount traversal guarantee or scratch authorization.

H03: use diskctl open-deleted and diagnose/filesystem/deleted-open-files
for visible unlinked open files. lsof rc 1 is ambiguous; repeated rows can
refer to the same inode, and size is not reclaimable allocated space.
Do not sum lsof rows or signal a process.
H08: combine diskctl readonly, diagnose/filesystem/disk-usage and
diagnose/hardware/kernel-errors with explicitly selected storage checks.
No automatic remount, fsck or disk repair.

## H07 — logrotate execution clues

    playbookctl run diagnose/logging/rotation-status lab01 -g --source-root . --confirm-diagnostic --format json
    logctl journal-usage -g lab01
    logctl unit -g lab01 --unit logrotate.service --format json

Two fixed systemctl show queries inspect the conventional logrotate.timer
and logrotate.service. Selected fields cover unit load, activation, timer
scheduling, result, execution status and timestamps. No journal content,
command-line arguments, configuration file contents or status file
contents are requested by the new playbook. Both queries are optional:
missing systemd or failed queries are partial, not success. A zero-exit
query may still report LoadState=not-found or empty properties. An inactive
oneshot service is normal after a successful run. Result=success or
ExecMainStatus=0 alone does not establish that a rotation ran, much less
that all files rotated. Check timestamp and activation context. Cron-based,
custom and non-systemd log rotation is outside this playbook. No forced or
debug rotation, no configuration execution, no retention changes or
journal vacuum. Existing logctl provides additional explicitly requested
journal observations, subject to permissions and privacy.

## H11 — global process and file-handle ceilings

    playbookctl run diagnose/system/process-limits lab01 -g --source-root . --confirm-diagnostic --format json
    procctl count -g lab01
    procctl threads -g lab01
    procctl limits -g lab01

Three required fixed procfs reads: file-nr (allocated, unused, maximum
file handles; modern Linux normally reports zero unused), threads-max
(system task ceiling), pid_max (PID allocation upper bound, not the number
of currently usable/free PIDs). The readings are not an atomic snapshot.
File handles are not the sum of process file descriptors. Per-process
RLIMIT_NOFILE, per-user RLIMIT_NPROC, systemd TasksMax, cgroup pids.max,
namespaces and actual task counts require distinct observations. Do not
derive available PIDs or declare health from these three numbers alone.
Requires readable Linux procfs. Missing/denied required files cause failure.
No arbitrary process inspection, signals, sysctl writes or limit changes.

## Lab acceptance (not executed yet)

| Scenario | Expected behavior |
| --- | --- |
| /tmp separate mount or same filesystem as / | Report paths independently; no double counting |
| Inodes exhausted while bytes remain | Native inode report exposes condition |
| Optional du inaccessible or timeout | Partial/failure, no zero-usage inference |
| Logrotate timer/service present, failed or never invoked | Preserve selected state and timestamp fields; no rotation verdict |
| Logrotate missing or cron-based | Missing/unknown/partial, not healthy |
| Procfs unavailable or read denied | Required failure, not zero counters |
| High file-handle use or small PID ceiling | Native evidence, no automatic threshold or action |
| Wrong target, altered reviewed bytes, check mode | Existing runner gates and zero managed-state changes |

No practical SSH or hardware acceptance yet. Keep native evidence private,
especially existing journal and lsof reports. H03, H04, H07, H08 and H11
are not declared fully accepted by this increment.
