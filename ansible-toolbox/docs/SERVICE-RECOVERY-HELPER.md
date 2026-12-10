# H14 delegated check-only helper (0.33.2)

The fixed target helper and controller report validation are implemented.
The internal start candidate remains gated off. No deploy, sudo installation,
service start or production acceptance is part of this release.

## Build and trust boundary

From a reviewed checkout, as an unprivileged user in ansible-toolbox:

    PYTHONPATH=src python3 -m sasd_admin.service_bundle /absolute/private/service-recovery-check

The deterministic stdlib-only zipapp contains the shared observation model,
target policy/ledger and check entry point; no controller Ansible/PyYAML
dependencies and no service_apply module. The builder uses exclusive file
creation and prints SHA-256. The future administrator must review and install
the identical bytes at /usr/local/libexec/sasd/service-recovery-check,
root-owned 0755, with trusted parent directories. The fixed interpreter
shebang uses Python isolated/no-site mode. No installer is shipped.
The target-side policy and pre-provisioned persistent ledger described in
SERVICE-RECOVERY-TARGET.md must exist. Never run a user-writable checkout as root.

Only after local lab review, an administrator may authorize exactly
the executable and --check-delegated argument for the one approved account
via visudo, with no SETENV, wildcard, shell, Python interpreter, or arbitrary
systemctl permission. No sudoers file is supplied or installed. The helper
checks real/effective root UID, isolated/no-site flags, exact installed path,
trusted file digest, sudo identity, local account and current root-owned
policy. The root-controlled interpreter, libraries, filesystem, sudo,
systemd and kernel remain trusted. Self-reported digest is version evidence,
not remote attestation against a compromised target/root.

## Delegated observation

For an explicitly authorized disposable target, once the check-only
helper and narrow privilege boundary have been reviewed:

    playbookctl privileged-precheck maintain/services/failed-service-recovery lab01 -g --source-root . --confirm-privileged-precheck --format json

No unit argument passes through sudo: the root-owned local policy chooses
one exact unit. Controller policy must match that exact unit/action before
the returned report is accepted; the approval references remain independent.
Controller policy and inventory are re-read before dispatch and after the
report. SSH pins the exact policy Ed25519 host key. The helper holds the
host lock across policy revalidation, bounded native systemctl show and
read-only attempt eligibility. It does not reserve, reset or modify the
ledger. Normal process/SSH/manager logs are possible.

The controller accepts only strict schema/version/digest/caller/target unit
and action, recomputes the manager decision using the same stdlib-only
state model, and checks the budget fields and their consistency.
Candidate requires an observed eligible failed service and remaining
attempt budget. A running service is not_needed even if a future attempt
would be blocked. Completed negative observations return blocked/7 at the
controller; missing, malformed or stale evidence is an error. A helper
native exit 0 only means a structured observation completed.
Configuration_verified, dependencies_verified, approval_granted,
preconditions_verified, privileges_verified and apply_enabled remain false.
The host lock is released after checking; this is not a reservation or
proof of the state at a later invocation.

## Internal native start candidate (not released)

service_apply.py is deliberately excluded from the zipapp, CLI and remote
registry. A compile-time false gate blocks the fixed native start function.
The internal sequencing is fixture-tested with substituted callbacks:
review configuration/dependencies, observe failed state, durably reserve,
revalidate policy and state, perform at most one dispatch. A changed state
after reservation consumes the attempt and blocks dispatch. Nonzero native
result records failed; a timeout or interrupted outcome records unknown
where possible or leaves a reserved record. No retry, reset-failed,
restart, enable, daemon-reload, rollback or conflicting job replacement.
The planned native argv uses --job-mode=fail and only the fixed lab unit.
A successful return leaves the ledger reserved and the result awaiting
independent verification; the next increment must integrate trusted
functional and stability checks and completion under the same lock.
There is no public token or apply route. Real unit configuration,
dependencies, pending jobs and external actor races remain review gates.

## Acceptance

Automated tests cover deterministic zipapp bytes and isolated rejection of
apply/extra args, shared parser, strict report and budget validation,
unit mismatch, identity/digest mismatch, missing pin, native errors,
read-only lock/ledger observation and mocked dispatch sequencing.
Still required: native Bookworm systemd observation and actual sudo/SSH
boundary in disposable VM, then Debian 13, Rocky and openSUSE; reviewed
unit/dependency/incident and configuration evidence, independent pinned
functional verification, stability window, power-loss and concurrent
process tests before releasing a real apply operation.

## 0.33.3 follow-up

Independent pinned lab functional/stability observation is now implemented separately. It is not yet attempt-bound completion. See [SERVICE-RECOVERY-POSTCHECK.md](SERVICE-RECOVERY-POSTCHECK.md). The check bundle and disabled native start boundary are unchanged.
