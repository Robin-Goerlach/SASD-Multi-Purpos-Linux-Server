# raidctl 0.21.0 – Linux MD software RAID via Ansible ad-hoc

    raidctl list -g lab01
    raidctl status -g lab01 --array md0
    raidctl degraded -g lab01 --format json
    raidctl rebuild -g lab01 --array md0
    raidctl errors -g lab01 --array md0

| Command | Observation |
| --- | --- |
| list | visible array names, levels and states |
| status | selected array attributes and member records |
| members | visible member names, states, slots, read-error counters |
| degraded | kernel-reported missing member counts |
| rebuild | current sync action and progress, including recovery |
| sync | sync action, progress, speed and mismatch counter |
| errors | reported member read errors and mismatch sectors |
| capacity | exported block-device size, 512-byte sectors and bytes |

All commands use one fixed Ansible command probe with Python standard
library on the selected host, reading /proc/mdstat and selected /sys/block
MD attributes. No additional Python library or mdadm executable required.
--array filters an exact observed kernel name (md0, md127, etc.) on the
controller; no arbitrary device paths, patterns or remote file arguments.
Without --array all visible arrays are reported; list always lists all.
No block device opens, ioctl, metadata scans, array assembly, fail/remove/add,
rebuild or check initiation, repair, reshape, writes or automatic elevation.
This covers Linux MD only, not hardware RAID, ZFS, Btrfs RAID, unassembled
arrays or all firmware/controller layouts.

The report is not atomic. MD names are compared before/after with sysfs
observations; detectable differences or read/format errors return 7.
Missing /proc/mdstat returns 5; a consistent empty visible list is not proof
that no storage redundancy exists. Missing attributes remain null (e.g.
nonredundant arrays may not expose degraded or sync attributes). Geometry
with old/new reshape values is not silently interpreted as a single number.
A disappearing array may still race with a read; matching names do not prove
a stable complete snapshot. The kernel is trusted. No array-health verdict.
A degraded array can be successfully observed (exit 0); inspect missing_members,
state and availability. Unknown is not healthy. sync progress is the native
sector fraction; idle/none does not imply a verified clean array. sync speed
uses KiB/s; mismatch counts represent sectors, not necessarily unique bad
sectors; member errors are the kernel MD member read-error counters, not
physical SMART or total I/O error counts. Capacity is exported logical block
size, not filesystem free space. Existing diskctl remains responsible for
filesystems and SMART/NVMe. No sum of member sizes is treated as usable capacity.

Bounded reads, 64 arrays, 256 total members, fixed path and output schema.
Default controller 30 s, remote deadline 20 s. No privilege expansion to
read unavailable attributes. Operational device names and states are private.
Tests cover synthetic sysfs/mdstat, missing and changing evidence, exact array
selection, native local Ansible callback using disposable files and installation
lifecycle. No real MD assembly, failure injection, recovery or physical SSH
acceptance performed. See Linux kernel MD documentation:
https://docs.kernel.org/admin-guide/md.html
