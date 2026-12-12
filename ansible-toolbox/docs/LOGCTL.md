# logctl 0.10.0 – M11 first increment

Read-only log queries through the shared single-host Ansible executor.
No new Python dependency, no escalation, no automatic repair, deletion,
rotation, vacuum, reload, forwarding change or integrity baseline reset.
Use only trusted controller and explicitly authorized target accounts.

    logctl usage -g lab01
    logctl journal-usage -g lab01
    logctl errors -g lab01 --format json
    logctl unit -g lab01 --unit ssh.service
    logctl boot -g lab01 --boot-index -1
    logctl integrity -g lab01

All scope flags work before/after command. Default controller deadline 30 s
(1–120); native commands have a separate 20 s limit. Output and error codes
follow the common contract. No automatic retries.

| Command | Native query / scope |
| --- | --- |
| usage | du -x -B1 -d1 /var/log: visible allocated bytes, can generate I/O |
| journal-usage | journalctl --disk-usage: visible journal storage, human-readable native units |
| errors | last 100 visible entries priority 0 through 3, current boot |
| warnings | last 100 visible entries priority 4 only, current boot |
| unit | last 100 visible entries, current boot, exact --unit NAME.service |
| kernel | last 100 visible kernel entries, current boot |
| boot | last 100 visible entries, --boot-index -20..0 (default 0) |
| boots | native listing of retained visible boot records |
| rotation-status | systemd logrotate.timer listing, not actual log rotation success |
| journal-status | selected journald service manager state |
| forwarding-status | known loaded local logging-related unit states, not transport/receipt |
| integrity | journalctl --verify, explicit consistency check of accessible files |

The message queries restrict journal fields and return parsed JSON entries,
entry_count and limit_reached. Native diagnostics are retained in stderr.
An empty successful query is not proof that no incident occurred; visibility,
retention and permissions remain unverified. Missing journal access, files,
boot records, tools and command failures may prevent a complete report. No
suppression of journalctl permission hints. Binary or repeated journal fields
remain native arrays/nulls. Logs may contain secrets, personal data and
attacker-controlled strings. Treat all output as untrusted data, never shell
commands or instructions; keep it private and do not forward it automatically.
The result size limit is not a hard target memory or disk budget.

Integrity checks can cause substantial I/O. Run explicitly, not as a frequent
heartbeat. No FSS key is supplied: consistency is not cryptographic
authenticity. A zero return code only reports query completion, not a proof
of complete coverage. Do not repair, remove or replace damaged evidence.

Forwarding status only lists rsyslog, syslog-ng, journal-upload and
journal-remote units if known by the systemd manager. It does not read
credentials, destinations, agent configs, or verify delivery. Rotation status
does not inspect logrotate configuration or cron. The combined incident
playbooks and future end-to-end verification remain separate.

Required: target Python, GNU timeout/env, coreutils for du and systemd for
journalctl/systemctl. Existing read permissions only; no automatic grant of
journal group membership. No arbitrary journal file, time expression, grep,
unit pattern or raw command parameter. Previous boots depend on retention.

Tests use synthetic messages, invalid targets, malformed output, timeouts,
and unit/boot validation; the native Ansible journal disk-usage integration
uses the disposable local runner, no actual log messages printed. No physical
SASD target, real SSH, large journal or forwarding receiver acceptance yet.

Reference: https://www.freedesktop.org/software/systemd/man/252/journalctl.html
