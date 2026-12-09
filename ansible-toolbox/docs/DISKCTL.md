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
| mounts | findmnt JSON, mounted targets, filesystem types and per-mount VFS flags only |
| readonly | same probe; filter exact per-mount ro flag; absence does not prove writable filesystem |
| top | du -x -B1 -d1 /, unsorted directory totals, can generate significant I/O and miss unreadable paths; -x does not exclude same-device bind mounts |
| tmp-usage | df for the filesystems containing /, /tmp, /var/tmp; not actual directory sizes; may show same filesystem repeatedly |
| open-deleted | lsof -nP +L1; restricted by account visibility, rc 1 ambiguous (no visible matches or error), not proof of absence |

df and du are retained as native stdout, not parsed by splitting whitespace
(which can corrupt mount/file names). devices returns a parsed collection;
mounts and readonly return normalized records without raw stdout. Since
0.26.0 the options field contains only VFS flags; source and filesystem-
specific options are no longer collected. This is a pre-1.0 output change. Command return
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


## Optional hardware health (0.7.0)

    diskctl health -g lab01 --device /dev/sda
    diskctl nvme -g lab01 --device /dev/nvme0

The first command runs `smartctl -j -H`; the second reads the NVMe SMART log with `nvme smart-log --output-format=json`. Only explicit conventional whole-disk/NVMe names are accepted; no partitions, device-mapper paths, arbitrary device flags or scans. Device identity must be checked separately. No self-tests, writes, configuration or package installation. The existing remote account must already have the required device access; do not grant broad sudo or device-group access merely to make probes succeed. A read may wake a sleeping drive. SMART native exit bits and JSON are retained; nonzero is not silently converted to success. NVMe command success is not a health guarantee; the critical warning field is reported separately. JSON may contain serial numbers; keep results private. Physical hardware and actual permissions are not tested by CI; tests simulate SMART/NVMe status and exercise validation.

References: https://manpages.debian.org/bookworm/smartmontools/smartctl.8.en.html and https://manpages.opensuse.org/Leap-15.6/nvme-cli/nvme-smart-log.1.en.html
