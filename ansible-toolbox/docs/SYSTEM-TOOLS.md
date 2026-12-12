# CPU, memory and process tools – M08 / 0.7.0

All use the existing single-host inventory, direct SSH/Ansible executor,
non-root account, no privilege escalation, fixed commands and common result
schema. Scope switches before/after command, --format json and --timeout
(1–120 s, default 30) follow hostctl. Target commands have a 20 s limit.

| Tool | Command | Backend / limitation |
|---|---|---|
| cpuctl | info | lscpu --json, parsed collection |
| cpuctl | load | /proc/loadavg, structured 1/5/15-minute values |
| cpuctl | usage | vmstat 1 2; first sample since boot, second one-second interval |
| cpuctl | pressure | /proc/pressure/cpu, PSI support required |
| cpuctl | io-pressure | /proc/pressure/io |
| cpuctl | io-statistics | iostat -xz -y 1 1, optional sysstat |
| cpuctl | top | ps sorted by lifetime-average CPU percentage, not interval CPU |
| memctl | usage | free -b |
| memctl | info | /proc/meminfo |
| memctl | swap | swapon --show --bytes |
| memctl | top | ps sorted by RSS (KiB), not proportional shared memory |
| memctl | pressure | /proc/pressure/memory |
| memctl | oom | up to 100 matching current-boot kernel journal messages, visibility limited |
| procctl | list | ps fixed columns; no full arguments or environment |
| procctl | count | number of visible PIDs |
| procctl | zombies | visible process rows with Z state, parsed |
| procctl | threads | process thread counts, sorted |
| procctl | limits | system-wide pid_max, threads-max, file-max, file-nr; not per-process limits |

Examples (authorized existing lab host only):

    cpuctl load -g lab01 --format json
    cpuctl -g usage lab01
    memctl usage --profile rnd lab01
    memctl oom -g lab01
    procctl zombies -g lab01
    procctl limits -g lab01

All require target Python, GNU timeout and env, plus installed standard Linux
utilities (procps, util-linux, systemd journal as applicable). sysstat is
optional. Missing tools, unsupported kernel files, denied access and timeouts
remain errors. No auto-installation, sudo, process signals, limits changes or
cache dropping. Raw outputs can contain process names/usernames, mount or
kernel data; protect them. PSI and process visibility vary by namespaces,
kernel and permissions. Successful execution is not a health verdict.
Memory/journal probes do not prove absence of OOM; no full command lines are
requested by process tools, but names and kernel messages may be sensitive.
Top lists are sorted, not truncated to a fixed number of rows; the shared
result size limit applies. No arbitrary PID/path arguments in this increment.

Existing CPU/load, process, memory and pressure playbooks remain combined
diagnostic workflows. The command registry can be reused during later
consolidation rather than rewriting the logic. No monitoring orchestration.
Native local CI tests exercise selected inexpensive commands with Ansible;
other commands are registry/unit tested, physical disks and actual SSH
acceptance are outstanding. Debian Bookworm, Rocky and openSUSE remain
target-lab acceptance tasks.

