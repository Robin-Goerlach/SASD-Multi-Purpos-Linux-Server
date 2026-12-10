# H14 — controlled failed-service recovery (0.33.0)

This release is the first H14 increment, not a production recovery implementation.
The existing svcctl and verifyctl remain read-only. No scheduler, retry loop,
sudo, changes to units, or deployment. The registered maintenance YAML rejects
normal application even if invoked outside playbookctl; check mode is descriptive.

## Policy and observation

Use the existing root-owned schema 2 controller policy with independently
verified SSH host key, non-root controller UID/SSH account, exact host and
playbook digest, approval reference and validity interval. Replace only the
constraints object with the following illustration:

    {"unit":"sasd-recovery-lab.service","action":"start-failed"}

Only one exact unit per host/operation/controller grant. Supported names:
sasd-recovery-lab.service, apache2.service, httpd.service, nginx.service,
mariadb.service. No defaults or distro alias guessing. PostgreSQL aggregate
and cluster units, Pi-hole, SSH, DHCP, routing, firewall and other services
are deferred until explicit dependency/management-path review. A grant is
not permission to apply and never installs a target-side policy.

For an explicitly authorized disposable lab host, after installing a reviewed
controller policy and independently checking its identity:

    playbookctl policy-check maintain/services/failed-service-recovery lab01 -g --source-root . --format json
    playbookctl precheck maintain/services/failed-service-recovery lab01 -g --source-root . --confirm-precheck --format json

No separate unit argument: the exact name comes from the grant. Policy and
target are revalidated before the existing pinned SSH dispatch. The bounded
systemctl show query is unprivileged and returns a fixed property set.
A missing/duplicate property, wrong canonical Id, warning, native failure
or timeout never yields a candidate. No logs, unit contents or environment
are requested. Normal SSH/manager activity can generate ordinary logs.
Systemd state is not application health.

| Observation | Result |
| --- | --- |
| loaded, persistently enabled, failed/failed, exit-code, PID 0, supported long-running type, CanStart=yes, no pending daemon reload, manual start allowed, Restart=no, NRestarts=0 | candidate |
| same static checks, active/running and nonzero PID | not_needed |
| disabled/static/masked, inactive, transitional, unsupported type, auto-restart configured or seen, start limit/OOM/signal/core dump or inconsistent state | blocked |
| missing, malformed, failed or unavailable observation | error / unknown |

Candidate is an observation only. approval_granted, execution_enabled,
preconditions_verified and privileges_verified stay false. No result grants
a right to run systemctl. NRestarts counts automatic restarts, not all manual
attempts; zero does not establish a safe retry budget. This deliberately
conservative first scope also blocks many legitimate service configurations.

## Future recovery contract and remaining gates

Use start for an actually failed service rather than restarting a recovered
running process. Do not reset-failed, enable, daemon-reload, stop or restart
an active service; do not override systemd start limits or queue conflicting
jobs. A start can pull in dependencies and trigger unit actions. Before any
apply, require all of the following:

- Exact target-side root-owned policy and reviewed unit/dependency and
  configuration checks, including administrator confirmation of no incident
  evidence or intentional shutdown. No generic sudo systemctl or Ansible become.
- Durable host/unit attempt reservation and cooldown across controller
  processes/reboots, host-local lock, immediate state/identity recheck,
  one narrowly scoped start invocation and bounded wait; ambiguous outcome
  consumes the attempt and requires observation/manual review, never blind retry.
- Independent pinned state and stability observation, plus an explicitly
  authorized functional endpoint/condition (e.g. verifyctl HTTP/TLS or
  database readiness). A successful start and loaded/active alone are not
  successful recovery; no automatic rollback.
- Review dependencies, security incidents, storage/resource failures and
  console-only requirements. No production rollout or default enablement.

The pure postcondition classifier requires confirmed native completion,
loaded/active/running with nonzero PID, and explicit independent functional
success. A missing result remains unknown, even if another check succeeded.
It is not yet a live workflow; binding to fresh evidence/endpoint and stability
are mandatory before apply.

## Lab acceptance

Use Bookworm first, then Debian 13, Rocky and openSUSE in disposable VMs.
No real service may be modified by this release. Verify absent grant, stale
hash/host key, wrong account/host, alias, missing unit, malformed properties,
intentionally inactive unit, failed long-running fixture, recovery by other
actor, auto-restart counter, start limit, timeout, warning, direct apply
rejection and unchanged service state in check mode. Positive and negative
tests use synthetic manager reports; CI success is not SSH/sudo or systemd
acceptance. Test actual property availability and output on each supported
systemd version before implementing the target helper.

References: systemctl(1), systemd.unit(5), systemd.service(5);
https://www.freedesktop.org/software/systemd/man/latest/systemctl.html

## 0.33.1 target-side foundations

The internal target policy, host lock and durable attempt ledger now exist. No helper is installed or callable, and no service action is enabled. See [SERVICE-RECOVERY-TARGET.md](SERVICE-RECOVERY-TARGET.md) for the contract and remaining acceptance gates.

## 0.33.2 delegated check-only helper

The standalone helper and pinned controller report validation now exist, with an internal gated lab start candidate excluded from the bundle. No apply. See [SERVICE-RECOVERY-HELPER.md](SERVICE-RECOVERY-HELPER.md).

## 0.33.3 independent verification

A separately invoked pinned lab postcheck now observes three state/HTTP/state rounds and validates stable invocation identity. No mutation or attempt completion. See [SERVICE-RECOVERY-POSTCHECK.md](SERVICE-RECOVERY-POSTCHECK.md).

## 0.33.4 integration

Combined readiness, fixture-tested internal completion under the same attempt lock, fixed lab fixture and disk-content review now exist. No native apply. See [SERVICE-RECOVERY-LAB.md](SERVICE-RECOVERY-LAB.md).

## 0.33.5 effective manager review

Internal lab-only selected effective property, direct dependency/conflict and job checks plus fixed native postcheck adapter. No apply. See [SERVICE-RECOVERY-MANAGER-REVIEW.md](SERVICE-RECOVERY-MANAGER-REVIEW.md).

## 0.33.6 indirect relationship review

Internal selected transitive graph, cycle/conflict analysis and shared elapsed attempt budget. No released apply. See [SERVICE-RECOVERY-GRAPH.md](SERVICE-RECOVERY-GRAPH.md).

## 0.33.7 release boundary

Internal bounded listener evidence and explicit native-start denial; H14 remains implemented-unverified while H15 development can proceed independently. See [SERVICE-RECOVERY-RELEASE-GATE.md](SERVICE-RECOVERY-RELEASE-GATE.md).
