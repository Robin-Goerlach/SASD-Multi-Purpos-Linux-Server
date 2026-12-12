# Diagnostic safety and reusable observations

Version 0.30.0. No production or native target acceptance.

## Transport

The standard diagnostic transport requires a trusted static inventory,
exact non-root account and strict OpenSSH host-key checking. The optional
playbookctl run --host-key argument pins the canonical Ed25519 key obtained
at an independently verified console. Validate the target address/port
and key out of band. Never derive trust from incoming events. The pin
is scoped to a private per-run temporary known-hosts file with a fixed
alias, disables other known-host sources, DNS verification, proxy and
connection multiplexing, and never modifies the user's known_hosts.
Invalid input fails before dispatch. No automatic key rotation or
fallback. It is not a credential or permission to operate. The existing
ad-hoc commands continue to use ordinary strict known-host checking.
The tests cover parser, private file, native ssh -G configuration and
runner wiring; actual target handshake and key mismatch remain lab work.

## Selected systemd relationship observations

service_graph.py is a pure bounded analysis primitive (no native adapter,
CLI, privilege or service mutation). It accepts a trusted internal
reader of exact systemd properties and re-reads observed units.
Limits: 64 referenced units, 256 edges, 12 expansion depth, 16 KiB raw
per observation. Pull-in, prerequisite, ordering, conflict and
side-effect relationships are distinct. Ordering references are counted
without expansion; conflict and Requisite references are observed but
not expanded solely for that relation. Cycles, inactive prerequisites,
conflicts and side-effect hints are observations, not proof of failure,
permission or complete transaction simulation. Unsupported escaping,
missing/duplicate properties, changed snapshots and exhausted limits
fail closed. The future svcctl adapter must enforce a total cooperative
deadline, native output/privacy bounds and exact selected unit identity.
No raw graph unit names in public results by default.

## Maintenance boundaries and future diagnostics

The catalog identifies seven planned maintenance entries. Their YAML
is a guard/placeholder only, never actual evidence or corrective action.
They deny apply even with opt-in. The tmpfiles example disables automatic
age-based cleaning. Keep the 24 hash-pinned diagnostic playbooks and
their existing runner independent. Future diagnostic extensions should
reuse existing commands and report what is observed versus unknown:
package cache sizes and mount identity, selected native configuration,
lock hints (not lock acquisition), deleted-open files with inode
deduplication and process visibility limits, exact service state and
selected functional observations. No automatic deletion, signal,
service start, policy engine, attempt ledger or generic privileged
helper. Verify each new operation in a disposable lab separately.
