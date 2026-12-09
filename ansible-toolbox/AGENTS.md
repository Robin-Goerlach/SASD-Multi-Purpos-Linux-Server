# Toolbox development instructions

Read the root AGENTS.md first. This subtree is a toolbox, not a monitoring system. Do not deploy or run against real hosts without an explicit request and confirmed target. Keep host-specific inventory, credentials, SSH keys and captured output outside Git. Keep every operation individually callable, single-target, with no scheduler or event router.

New playbooks: one narrowly scoped problem per file, FQCN Ansible modules, no arbitrary shell/command from caller, fixed argv with timeouts for probes, bounded diagnostic output where feasible, no implicit escalation for diagnostics, clear failure reporting, explicit non-changing prechecks and postchecks for changes, no mutation in check mode. Document prerequisites, privileges, supported distributions, side effects, reversibility, failure conditions and required approval. Register each implemented playbook in catalog.json; mark planned scenarios separately. Do not claim testing until observed.

Prioritize safe diagnostic coverage before maintenance. Never automatically remove logs or evidence, user data, backups, containers/volumes, database files, partitions, network/firewall rules, or kill arbitrary processes. Never reset integrity baselines. Do not bypass repository console-only rules for network changes. No unrestricted sudo via Ansible for automated execution. Check-mode is not a security sandbox.

Test syntax against a non-production inventory; integration tests use disposable VMs and negative cases (wrong host, wrong OS, missing command, permission denied, timeout, check mode, absent opt-in, no effect, unexpected mount/symlink). Test Bookworm first, then Debian 13, Rocky and openSUSE. The root repository's existing tests must continue passing.
