# diskctl 0.6.0 – M07 first increment

Small, independent read-only probes using the common single-target Ansible
executor. Install the same package as inventory and hostctl. No additional
Python dependency, no escalation, no scheduler or monitoring integration.

Examples (choose an existing authorized test host):

    diskctl usage -g lab01
    diskctl -g inodes lab01
    diskctl devices lab01 -g --format json
    diskctl mounts --profile lab lab01
    diskctl top -H lab01
    diskctl tmp-usage -g lab01
    diskctl open-deleted -g lab01
    diskctl readonly -g lab01

All scope flags, timeout and exit codes follow hostctl. One exact active
inventory host only; SSH host key verification and non-root account required.
Commands require target Python, GNU timeout and env, plus coreutils/util-linux
or optional lsof. Nothing is installed automatically. Target commands have a
20-second deadline; controller timeout defaults to 30 seconds.

| Command | Meaning and limitations |
| --- | --- |
| usage | df local filesystems, POSIX layout, byte units; excludes remote filesystem types as identified by df |
| inodes | df local inode usage; some filesystems lack conventional inode accounting |
| devices | lsblk JSON, flat device list, byte size; not a SMART health test |
| mounts | findmnt JSON, flat mount list, including options |
| readonly | same findmnt probe; filter exact ro option locally, not errors=remount-ro |
| top | du -x -B1 -d1 /, unsorted directory totals, can generate significant I/O and miss unreadable paths; -x does not exclude same-device bind mounts |
| tmp-usage | df for the filesystems containing /, /tmp, /var/tmp; not actual directory sizes; may show same filesystem repeatedly |
| open-deleted | lsof -nP +L1; restricted by account visibility, rc 1 ambiguous (no visible matches or error), not proof of absence |

df and du are retained as native stdout, not parsed by splitting whitespace
(which can corrupt mount/file names). devices/mounts return additional parsed
JSON collections, readonly returns only filtered records. Command return
codes and stderr remain available. Remote timeout rc 124 maps to toolbox 6.
Partial results remain failures; no automatic retry or cleanup. Successful
execution is not a statement that capacity or mount state is healthy.
Mount options, device names, file paths and process names can be sensitive;
protect results and do not send them to public logs.

## Relation to existing playbooks

- disk.usage and disk.inodes are individual primitives; filesystem/disk-usage.yml
  remains a combined incident diagnosis including mount information.
- disk.top is a single directory breakdown; filesystem/root-breakdown.yml
  combines root capacity and breakdown.
- disk.tmp-usage is intentionally cheap filesystem capacity only;
  filesystem/tmp-usage.yml also probes directory sizes.
- disk.devices, disk.mounts and disk.open-deleted provide individual
  alternatives to the existing multi-step/block-device/deleted-file playbooks.

No existing playbook is removed. Reuse these fixed command definitions when
consolidating playbook implementations after functional acceptance.
SMART/NVMe health, RAID/LVM, recursive inode analysis, per-device permission
model, actual tmp directory size and verified cleanup remain follow-up work.
No unrestricted sudo, no general disk cleanup, no fsck or mount changes.

CI exercises the native callback and inexpensive commands using a disposable
local test inventory, not production SSH. du/lsof are unit-tested as fixed
commands and failure handling only. Debian/Rocky/openSUSE SSH acceptance and
resource limits under adverse conditions are still required.

