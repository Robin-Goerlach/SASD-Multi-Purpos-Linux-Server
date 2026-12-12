# Phase A: package and storage diagnostics (H16/H17)

Development 0.31.1 — implementation, not target acceptance.

Run examples from the trusted ansible-toolbox checkout, with a matching installed
toolbox version and an explicitly authorized disposable test target. Replace
lab01 and example device/array names with verified inventory values. Commands
are independent; the administrator or a separate caller chooses the next
observation. No scheduler, new dependency or automatic remediation.

## H16 — package and reboot state

    playbookctl run diagnose/packages/reboot-hints lab01 -g --source-root . --confirm-diagnostic --format json
    pkgctl manager -g lab01 --format json
    pkgctl broken -g lab01 --format json
    pkgctl updates -g lab01 --format json
    hostctl uptime -g lab01 --format json

The playbook observes uname -r, /etc/os-release (not sourced), the names and
types of two fixed /run reboot markers, and immediate real directory names
under /lib/modules. The optional module directory probe follows only the
starting path if it is a symbolic link; it does not follow child symlinks,
read module files or traverse their contents. An absent directory or denied
read is partial evidence. Module directories can be stale, incomplete or
unrelated to installed or bootable kernels; no version ordering or boot
selection is inferred. The reboot marker convention is Debian/Ubuntu-specific.
On other providers, absent markers give no reboot guidance. Even on Debian,
an absent marker does not establish that no reboot is required. Existing
pkgctl queries use provider-specific native metadata; updates may be stale
and broken is unsupported on Zypper. Native query tools may create ordinary
logs/locks/caches. No package refresh, upgrade, lock deletion or reboot.

## H17 — storage health

    playbookctl run diagnose/hardware/raid-status lab01 -g --source-root . --confirm-diagnostic --format json
    raidctl status -g lab01 --array md0 --format json
    diskctl devices -g lab01 --format json
    diskctl health -g lab01 --device /dev/sda --format json
    diskctl nvme -g lab01 --device /dev/nvme0 --format json
    playbookctl run diagnose/hardware/kernel-errors lab01 -g --source-root . --confirm-diagnostic --format json

The RAID playbook queries Linux MD status and optional lsblk NAME,TYPE,SIZE,
RO,TRAN,ROTA columns. Transport and rotation are kernel/udev hints, not a
device identity, physical health, redundancy or SSD proof. Values may be
empty or misleading on virtual devices, bridges and controllers. No serial
number column is requested. Missing /proc/mdstat is a required-probe failure,
not evidence of no RAID. lsblk failure is partial. Linux MD is not hardware
RAID, ZFS or Btrfs RAID. Do not select devices automatically from the output.
Explicit SMART/NVMe queries already exist in diskctl and must use verified
whole-device names and pre-existing appropriate access. Reads may wake a
disk and expose serial numbers. Do not scan devices, run self-tests, grant
broad sudo, assemble/rebuild arrays, clear errors or repair filesystems.
Inspect native SMART status bits, health and NVMe critical warning alongside
the command result; successful collection is not a health guarantee.

## Lab acceptance matrix (not yet executed)

| Case | Expected observation |
| --- | --- |
| Debian 12/13; markers present/absent | exact names/types only; no reboot verdict |
| Other distribution or no marker package | OS context present; absent marker not reboot clearance |
| Module directory missing, inaccessible or containing symlinks | partial for failed probe; no child traversal or bootability claim |
| Linux MD present, degraded, or empty visible list | native status only; no array action |
| Missing /proc/mdstat, optional lsblk unavailable | required failure or partial respectively |
| SMART/NVMe device absent, access denied, warning, timeout | failure/unknown/warning evidence; no automatic retry |
| Unavailable or unknown transport/rotation | no automatic device inference |
| Wrong SSH host key/target; modified YAML | existing runner rejects dispatch or result |
| Check mode, optional probe failure | no managed-state mutation; partial is not success |

Keep results private. The existing runner supplies 20-second per-probe
timeouts and bounded controller evidence, not target-side output bounds.
The new probes have no implicit privilege escalation; read operations may
still incur I/O. Verify actual SSH, permissions, distribution and physical
storage behavior separately. Original H16/H17 acceptance remains open.
