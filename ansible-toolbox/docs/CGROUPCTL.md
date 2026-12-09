# cgroupctl 0.23.0 – cgroup v2 and lightweight resource sampling

    cgroupctl info -g lab01
    cgroupctl tree -g lab01
    cgroupctl cpu -g lab01 --group /system.slice/example.service
    cgroupctl memory -g lab01 --group /system.slice/example.service
    cgroupctl limits -g lab01 --group /system.slice/example.service
    cgroupctl pressure -g lab01 --group /system.slice/example.service
    cgroupctl oom -g lab01 --group /system.slice/example.service
    cpuctl sample -g lab01 --format json

11 cgroup commands: info, list, tree, cpu, memory, io, pids, limits,
pressure, events, oom. One explicit inventory target, fixed Ansible
command with target Python stdlib, no additional package. Default group
is the visible root. Exact conventional path components only, no arbitrary
file names or traversal. No symlink directories or final file symlinks.
Standard cgroup2 mount at /sys/fs/cgroup required, checked via mountinfo.
Only the caller's visible namespace is observed; no v1/hybrid alternative
mount discovery. Trust the target kernel and directory layout; checks are
not an atomic race-proof filesystem boundary against privileged changes.

List/tree bounded to 256 groups and depth 8; unsupported names or truncation
return incomplete (7). No process enumeration or per-process argument reads.
Attribute reads bounded to 16 KiB each. Missing optional fields are null
and individually listed; all absent returns 5. Permission/format errors
fail. CPU quota and period use microseconds; max means unlimited at this
level, not unlimited effective resources. Ancestor limits not evaluated.
Memory sizes are bytes; pids counts tasks, not necessarily processes.
CPU accounting and memory events are cumulative, possibly hierarchical.
OOM events do not prove a current OOM; compare samples and scope.
PSI and I/O fields retain native text/units; no false normalized rates.
No controller activation, task moves, kills, resource-limit writes,
systemd configuration or automatic repair.

cpuctl sample is a one-second interval from /proc/stat and /proc/vmstat,
with measured monotonic elapsed time. Eight mutually exclusive CPU
accounting categories (guest already included in user/nice); no double
count. Invalid/decreasing CPU counters fail rather than clamp. Iowait
is approximate. Context switches, interrupts, process creations, swap
pages and major faults are rates per second; missing/reset counters null.
Runnable and blocked tasks are instantaneous endpoint observations.
No disk-specific interval utilization or automatic thresholds; existing
cpuctl io-statistics (optional sysstat), pressure probes and svcctl
resources remain available. Procfs and cgroup views may differ in containers.
Sampling has overhead; no permanent agent or scheduler.

Tests use synthetic cgroup trees, mount detection, symlink/traversal refusal,
counter fixtures, native local host sample and local Ansible callback.
Actual target cgroup v2, older kernel, systemd/SSH and performance acceptance
remain outstanding.

References:
https://docs.kernel.org/admin-guide/cgroup-v2.html
https://docs.kernel.org/filesystems/proc.html
