# svcctl 0.8.0 – M09 read-only service diagnostics

This CLI uses the shared single-host executor and inventory. No new Python
dependencies; target systemd, Python and GNU timeout/env are required.
No service state changes, daemon-reload, package installation, privilege
escalation, scheduler or monitoring integration.

Examples for an existing authorized test host:

    svcctl list -g lab01
    svcctl -g failed lab01
    svcctl status lab01 -g --unit ssh.service
    svcctl resources -g lab01 --unit ssh.service --format json
    svcctl verify --profile rnd lab01 --unit ssh.service

Use the actual unit name on the selected distribution (e.g. ssh.service on
Debian, sshd.service on many other distributions). No alias guesses.

| Command | Backend / scope |
| --- | --- |
| list | systemctl list-units --type=service --all: loaded service units |
| status | systemctl show: state, unit file state, main PID, last execution result, selected relationships and condition/assertion results |
| failed | systemctl list-units --state=failed: all failed unit types |
| enabled | systemctl list-unit-files --type=service --state=enabled,enabled-runtime |
| timers | systemctl list-timers --all |
| dependencies | systemctl list-dependencies --all for one service; manager view, not complete dependency audit |
| sockets | systemctl list-sockets --all |
| resources | selected CPU, memory, task and I/O accounting properties |
| restart-count | NRestarts: automatic restart counter, not lifetime starts |
| verify | explicit loaded-and-active assertion, not application health |

The five detail commands (status, dependencies, resources, restart-count,
verify) require --unit NAME.service. Only conventional ASCII names and
explicit instances (e.g. worker@lab-01.service) are accepted. Globs, paths,
unit templates, other suffixes and arbitrary flags are refused. No arbitrary
property lists, ExecStart contents, environment variables or journal retrieval.

All queries are bounded by a 20-second remote command timeout and the usual
controller deadline (default 30 seconds; --timeout 1–120). Output and exit
codes follow the shared schema. Listings/dependencies retain native text;
show results include selected key/value properties. Resource counters are
numeric where available; null means unsupported, unset, unlimited or sentinel
value, never zero. CPUUsageNSec is cumulative CPU time in nanoseconds.
Accounting availability depends on systemd version, kernel, cgroup and unit
settings; a query does not enable accounting. A successful status query may
observe an inactive or failed service and still exit 0. A native query failure
stays an error (including failures for a nonexistent unit); it is not silently
converted into a successful diagnosis. Verify returns 7 with
verification_failed if a completed query observes other than loaded+active.
An inactive oneshot can be normal; use verify only for units expected to remain
active. Application-specific functional checks (HTTP/DNS/database etc.) are
separate existing verifyctl operations; see VERIFYCTL.md. NRestarts unavailable returns 7, not a fictitious zero.

Existing failed-units and timers playbooks are retained. The primitive
commands can be reused in later consolidation. start/stop/restart/reload
are deliberately deferred to controlled maintenance playbooks with explicit
authorization, preconditions and independent verification. Never provide
blanket sudo for this tool. Diagnostic descriptions, dependency names and
resource data may be sensitive; keep results private.

CI runs mocked negative and positive tests and, when a systemd manager is
accessible, actual read-only native Ansible commands on the disposable local
runner. A skipped manager test is not a successful systemd integration test.
Real SSH, Debian Bookworm, Rocky and openSUSE acceptance remain outstanding.

References:
- https://www.freedesktop.org/software/systemd/man/latest/systemctl.html
- https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html
- https://www.freedesktop.org/software/systemd/man/latest/systemd.resource-control.html


## 0.31.3 exact service relationship evidence

`status` adds Requires, Wants, Requisite, BindsTo, After, Before, PartOf,
Conflicts, ConditionResult and AssertResult to the fixed property list.
These are raw manager properties, not a causal graph. Empty and absent
fields differ; no traversal or action is performed. Output remains subject
to the existing shared limits and may contain private unit names. See
[Phase A service evidence](PHASE-A-SERVICE-VERIFICATION.md).
