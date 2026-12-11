# H15 delegated check-only helper and disposable fixture (0.34.1)

Implementation snapshot, not VM acceptance. No signal, log reopening,
restart, file deletion, truncation, automatic installation or apply.
The unprivileged 0.34.0 precheck remains available. No change to other
installed helper bundles or policy schemas.

## Disposable Bookworm lab only

Use a snapshot-capable isolated VM, with systemd, Python 3 and SSH/sudo.
Do not use the infrastructure gateway or real logging services.
Review the commit and use a dedicated non-root SSH account. On the local
console, provision a separate static service user/group sasd-log-lab
(no login shell, no SSH or sudo). Confirm the fixture unit and all paths
are unused. Install the two reviewed lab/h15 files, root-owned mode 0644:
- sasd-log-reopen-lab.service at /etc/systemd/system/sasd-log-reopen-lab.service
- log-reopen-lab.py at /usr/local/libexec/sasd/log-reopen-lab.py

Do not install over existing files. Inspect effective systemd
configuration, permissions, mount namespace and root filesystem first.
The unit's LogsDirectory=sasd-reopen-lab and LogsDirectoryMode=0700
provide a private log directory for the static service user. No dynamic
user or explicit mount sandbox, since the current observation requires
matching mount namespaces. This intentionally narrow fixture is not a
production service hardening profile.

On that console only, reload systemd and manually start the exact
fixture. The fixture refuses root, checks its own directory's owner and
mode, and exclusively creates test.log, never overwriting an existing
file. It writes and syncs 64 KiB synthetic data once, then holds two
descriptors open and sleeps. There is no ongoing log growth, network
listener, signal handler, reopen action or automatic unlink. Allocation
may differ from logical size (compression and filesystem behavior).
Before generating the fault, inspect the synthetic path and process;
never remove real log files. Manually unlink ONLY the confirmed new
synthetic test.log on the disposable VM to create the scenario.
The process retains two descriptors to the one unlinked inode. A
manual fixture stop later releases both; that is lab cleanup, not
toolbox recovery. Preserve evidence and revert the disposable VM
snapshot for another independent test case, rather than overwriting
or deleting pre-existing files.

## Build and install check-only artifact

Build from a reviewed checkout as a non-root user:

    PYTHONPATH=src python3 -m sasd_admin.log_reopen_bundle /absolute/private/log-reopen-check

The deterministic Python zipapp contains a fixed module list with
the reused target trust primitives, stdlib-only observation and
H15 check entry. It requires no Ansible/PyYAML on the target. It
creates the output exclusively and prints SHA256; does not install.
After reviewing contents and digest, install identical bytes at
/usr/local/libexec/sasd/log-reopen-check as root-owned 0755, with
trusted root-owned parent directories. Never execute a user-writable
checkout as root.

Only after console review may the administrator use visudo to authorize
the one approved SSH account for precisely that executable with the
--check-delegated argument. No wildcard, SETENV, interpreter, generic
systemctl, shell or unrestricted sudo authorization. No sudoers file
or installation is provided. The helper requires real/effective root,
isolated/no-site interpreter, exact installed path and trusted digest,
sudo-provided identity and matching local accounts. Root, sudo, systemd,
kernel, interpreter and installed dependencies remain trusted.
Self-reported digest is version evidence, not remote attestation.

## Independent target policy

Fixed /etc/sasd-maintenance/log-reopen.json, root-owned 0600, trusted
parents, no symlinks. The lab example contains a null grant and denies
observation. Create a private policy manually after local review.
Schema 1 has one grant containing these exact keys:

    {"schema_version":1,"grant":{"account":"ops","uid":1001,
      "unit":"sasd-log-reopen-lab.service","action":"reopen-log",
      "minimum_allocated_bytes":4096,"approval_ref":"H15-LAB",
      "not_before_utc":"2026-12-10T00:00:00Z",
      "expires_at_utc":"2026-12-11T00:00:00Z"}}

Example only; replace account, UID, dates and approval reference with
confirmed lab data. Maximum validity 30 days. The account must match
the actual local passwd record and sudo caller, must not be the service
user, root or _apt. The static service account must exist.
No host data, grant or captured evidence belongs in Git.

The controller's schema-2 policy must independently match exact host,
SSH account/key, operation hash and current validity. Target and
controller must agree on exact unit, action and allocation threshold.
Separate approval references are allowed. The helper does not accept
controller arguments, path, PID, threshold or arbitrary unit via sudo.

## Read-only delegated precheck

    playbookctl privileged-precheck maintain/logging/deleted-open-log lab01 -g --source-root . --confirm-privileged-precheck --format json

The target re-reads policy and exact root-owned on-disk fixture bytes
before and after the existing shared double observation. A policy
change, expiry, altered bytes, unexpected manager output, permission
error, race or timeout denies a positive result. The bounded merged
systemctl output reader now has an 8 KiB limit and 5-second monotonic
deadline, also reused by unprivileged precheck. Target helper uses a
20-second alarm and fixed outer native timeout (25 seconds). The
controller revalidates policy/inventory before dispatch and after
response and requires the exact host-key pin. It checks the helper
digest, account, strict schema/version, policy constraints, unchanged
fixture evidence and recomputes the candidate using the same model.

No log contents, raw FD paths, inode or PID are returned. No attempt
reservation or state file exists yet. The on-disk comparison is not
proof of effective loaded configuration, service UID, all holders or
actual releasable space. No authorization or apply capability is
granted, even when candidate_only is returned. The helper does not
acquire a maintenance lock; this is an observation, not a reservation.
The alarm is not hard preemption of kernel I/O. Normal SSH/sudo and
systemd accounting/logging can occur.

## Acceptance matrix

| Case | Expected |
| --- | --- |
| New fixture running, linked log | no matching allocation observed |
| Confirmed synthetic log unlinked, two FDs held | one unique inode, two descriptors, allocation observed |
| Threshold exceeds observed allocated bytes | no candidate |
| Existing synthetic path when starting fixture | exclusive creation refuses; never overwrites |
| Wrong caller, UID or absent/expired grant | deny |
| Target/controller threshold mismatch | reject |
| Wrong host key or helper hash | reject |
| Alter unit/program bytes or change policy during check | deny |
| Unexpected systemd fields, warnings, timeout | unknown or denied |
| Missing proc access, namespace or device mismatch | unknown |
| Additional argv, apply attempt, unsupported unit | deny |
| Additional process retains inode | all-holders verification still false |

Test on actual Bookworm before later distributions. CI tests cover
synthetic policy, report, fixture bytes, bundle, parser and route
contracts; no real target acceptance. Next: bounded all-holder
observation, filesystem baseline and evidence retention; only then
review a service-specific reopen mechanism and independent postcheck.

## 0.34.2 follow-up

The delegated helper now adds bounded selected process-leader FD/mmap evidence and blocks candidates with additional references. Rebuild and review the new artifact; older digest/version is rejected. See [DELETED-OPEN-LOG-HOLDERS.md](DELETED-OPEN-LOG-HOLDERS.md). No apply or all-holder proof.

## 0.34.3 follow-up

The fixture application now implements a one-shot manual reopen request; the original description of no signal handler applies to 0.34.1 only. The delegated helper remains read-only. Rebuild and review the new digest/version. See [DELETED-OPEN-LOG-REOPEN.md](DELETED-OPEN-LOG-REOPEN.md). No native signal dispatch or apply.
