# Toolbox development instructions

> **Archived development snapshot — 12 December 2026.** This branch is retained for historical reference only. The controlled remediation research continues independently at [SASD Controlled Remediation](https://github.com/Robin-Goerlach/SASD-Controlled-Remediation). The active Ansible Operations Toolbox follows its separate original scope in [main](https://github.com/Robin-Goerlach/SASD-Multi-Purpos-Linux-Server/tree/main/ansible-toolbox) after integration. Do not merge this archive into the active toolbox or deploy its experimental recovery code. The original, unchanged archive snapshot is [aaf377e01926](https://github.com/Robin-Goerlach/SASD-Multi-Purpos-Linux-Server/commit/aaf377e019269fb50cc4716478d80d42eef205bc).


Read the root AGENTS.md first. This subtree is a toolbox, not a monitoring system. Do not deploy or run against real hosts without an explicit request and confirmed target. Keep host-specific inventory, credentials, SSH keys and captured output outside Git. Keep every operation individually callable, single-target, with no scheduler or event router.

## Owner decision: return to the original Ansible toolbox scope (2026-12-11)

The owner has directed us to retain the existing implementation in place
and resume the original plan. The controlled-remediation/runtime
experiments are frozen at the stabilized 0.36.5 source commit
`cfbd2274ced3f23b44df0934cb0fc9e0363080d2` (all six CI runs passed).
Do not delete, relocate, rewrite, release or expand those experiments.
Necessary narrowly scoped regression/security fixes are allowed; record
them separately. In particular do not continue the deferred common
service integration or add new policy/ledger/dispatcher/helper
frameworks as a prerequisite to ordinary playbooks. Their extraction
and completion in a separate repository are deferred until explicitly
requested. The earlier product-boundary proposal is not an approved
migration.

Development priority: 1) retain the existing inventory and ad-hoc
commands; fix defects without general scope expansion; 2) complete
the original individually callable Ansible playbook backlog; 3) test
the playbooks on disposable hosts, with existing safety gates intact.
Use existing documented primitives or FQCN Ansible modules. Keep
each new playbook directly callable without installing or extending
the experimental remediation runtime. Use the existing catalog,
runner and tests where compatible; do not make a new global engine
necessary to add an incident playbook. Do not weaken existing blocked
maintenance paths or privileged-access requirements. Where a safe
bounded maintenance action cannot be implemented within these rules,
deliver read-only diagnosis or a documented manual procedure and
leave mutation explicitly pending.

Before new work, map it to CATALOG.md and the original G/H hitlists
and record which scenario it covers. Prefer useful coverage of the
remaining Phase A and then Phase B–D scenarios over deeper simulations
of a single recovery path. Exact H-package mapping beyond the
repository's documented mapping must be checked against the original
hitlist, not invented. Monitoring chooses when to call the tools;
no event router or decision engine in this repository. See
docs/ORIGINAL-SCOPE-RETURN.md for the decision and the next work order.

New playbooks: one narrowly scoped problem per file, FQCN Ansible modules, no arbitrary shell/command from caller, fixed argv with timeouts for probes, bounded diagnostic output where feasible, no implicit escalation for diagnostics, clear failure reporting, explicit non-changing prechecks and postchecks for changes, no mutation in check mode. Document prerequisites, privileges, supported distributions, side effects, reversibility, failure conditions and required approval. Register each implemented playbook in catalog.json; mark planned scenarios separately. Do not claim testing until observed.

Prioritize safe diagnostic coverage before maintenance. Never automatically remove logs or evidence, user data, backups, containers/volumes, database files, partitions, network/firewall rules, or kill arbitrary processes. Never reset integrity baselines. Do not bypass repository console-only rules for network changes. No unrestricted sudo via Ansible for automated execution. Check-mode is not a security sandbox.

Test syntax against a non-production inventory; integration tests use disposable VMs and negative cases (wrong host, wrong OS, missing command, permission denied, timeout, check mode, absent opt-in, no effect, unexpected mount/symlink). Test Bookworm first, then Debian 13, Rocky and openSUSE. The root repository's existing tests must continue passing.
