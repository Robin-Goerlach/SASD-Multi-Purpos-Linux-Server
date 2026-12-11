# Playbook development — first milestone 0.28

Ad-hoc implementation scope frozen at 201 diagnostic/verification commands;
lab acceptance and remaining remote resource/privacy review are still
release gates. The monitoring server remains a separate caller.

## Implementation stages

| Stage | Deliverable | Gate |
| --- | --- | --- |
| 0.28 | registered playbook discovery, local target validation, syntax | no remote dispatch |
| 0.29 | diagnostic-only native runner (implemented, CI passed) | one exact active host in sasd_targets, trusted reviewed code, isolated inventory/config, recap and bounded evidence, no implicit become |
| 0.30 | maintenance contract and local eligibility policy (implemented, CI passed) | separately approved host/operation, typed parameters, explicit apply, least privilege, check-mode and independent postcondition, no global sudo grant |
| 0.31 | APT policy-gated read-only preflight; legacy become apply disabled (implemented, CI passed) | native and synthetic precheck tests; target helper and actual apply still open |
| 0.31.1 | standalone root-side check helper; separate target policy, native lock checks (implemented, CI passed) | no apply, no sudoers; actual target lab and caller binding open |
| next | Phase A common incidents | review existing 24 diagnosis and 2 maintenance files first; use existing primitives |
| later | Phase B–D | network, security, backup/storage/application recovery, console boundaries |
| conditional | Phase E–F | provider-specific and high-risk/manual cases; not automatically runnable |

The diagnostic runner is designed to fail closed on missing/ambiguous recap, zero hosts,
unexpected host, skipped required precheck, timeout, output limit and
contradictory status. Check mode is not authorization or a sandbox.
No arbitrary shell, extra-vars passthrough, caller-supplied playbook
path, arbitrary become, automatic retry or state-based policy engine.
The strict existing inventory does not store maintenance opt-ins:
design a separate trusted host-specific policy rather than weaken it.
No remote network/firewall changes on inf01; local console rules remain.

## Initial Phase A mapping (planning, not acceptance)

The original 74-package / 163-scenario hitlist is the planning reference.
This initial mapping is reconstructed from the existing repository and
prior planning; verify against the complete original hitlist before
marking any package accepted. Reuse existing commands rather than copy
whole diagnostic implementations into recovery logic.

| Package | Existing diagnostic primitive(s) | Next decision/work |
| --- | --- | --- |
| H01 reachability | hostctl dns/tcp/ssh-check/ping | transport evidence; no blind retry |
| H02 disk/root/inodes | diskctl usage/inodes/top; diagnose/filesystem/disk-usage | distinguish filesystem vs inode vs mount |
| H03 deleted-open files | diskctl open-deleted; diagnose/filesystem/deleted-open-files | identify known service, preserve evidence |
| H04 temporary directories | diskctl tmp-usage; diagnose/filesystem/tmp-usage | measure designated scratch without unsafe traversal |
| H05 package caches | pkgctl cache-size; maintain/filesystem/apt-cache-cleanup | review Debian prechecks; DNF/Zypper later |
| H06 scratch cleanup | maintain/filesystem/tmp-scratch-cleanup | dedicated root-owned policy only; never generic /tmp |
| H07 journal/logrotate | logctl journal-usage/rotation-status | diagnose first; retention changes require approval |
| H08 read-only/I/O | diskctl readonly; hwctl; kernel logs | preserve evidence, escalate to manual recovery |
| H09 CPU/I/O load | cpuctl sample/load/pressure/io-pressure; diagnose/cpu/load | compare pressure and load, not arbitrary process kill |
| H10 memory/OOM/cgroup | memctl usage/pressure/oom; cgroupctl memory/oom/limits | scoped known service recovery, not global swap changes |
| H11 process limits | procctl list/threads/limits | distinguish task counts and limits |
| H12 systemd | svcctl failed/timers/status | confirm exact authorized service |
| H13 independent verify | verifyctl service/http/https/filesystem | explicit expected condition; no generic health claim |
| H14 unit changes | svcctl status/verify | design narrowly approved start/reload/restart; forbid SSH/network/core infrastructure by default |
| H15 log reopen | diskctl open-deleted; svcctl | only documented service-specific reopen mechanism |
| H16 package/reboot state | pkgctl manager/broken/updates; hostctl uptime | no automatic upgrades or reboot |
| H17 storage health | diskctl health/nvme; raidctl status | alert/manual hardware intervention; no drive repair |

First end-to-end maintenance acceptance candidate: Debian APT download
cache cleanup on a disposable VM, not production. Before enabling apply,
confirm actual affected filesystem, known cache ownership and scope,
precondition and explicit approval, no package removal, native locks,
post-measurement and independent verifyctl filesystem condition.
Failure or insufficient reclaimed bytes must remain distinguishable.
Follow with dedicated scratch policy and then individually approved
service recovery. Physical lab results must be recorded separately.

The 0.29 runner pins reviewed diagnostic bytes and validates the expected
four-task structure, per-probe evidence and native recap. Maintenance
is still disabled. Native local integration is covered by CI; actual SSH
and target resource/privacy acceptance remain open.

0.30 implements a fixed root-owned local policy reader and typed exact-host eligibility checks. Both maintenance playbooks remain non-runnable. Next: replace the broad become path for the APT-cache candidate with a scoped target-side privilege design, lab prechecks and post-verification; no blanket sudo. See MAINTENANCE-POLICY.md.

0.31 introduces precheck and postcondition classification for H05, but no actual privileged action. Follow APT-CACHE-MAINTENANCE.md to complete host-key binding, target-side privilege enforcement, native lock checks and disposable-VM acceptance before enabling apply.

0.31.1 adds the check-only target helper; apply remains disabled. See APT-TARGET-HELPER.md for console invocation, native lock limitations and outstanding privilege/host-key binding gates.

0.31.2 introduces policy schema 2 and exact Ed25519 host-key pinning for APT precheck, plus revalidation of the controller policy before dispatch. See MAINTENANCE-SSH-TRUST.md. Real SSH handshake and target-side caller authorization remain unaccepted; no apply is enabled.

0.31.3 implements a delegated check-only transport, strict helper evidence and the intersection of controller/target policy limits. Actual SSH/sudo and target lab acceptance remain open. No mutation. See APT-DELEGATED-CHECK.md.

0.31.4 implements the gated archive-only cleanup core and independent pinned postcheck, with disposable unlink fixture tests. No apply dispatch; native SSH/sudo and Debian acceptance are still required. See APT-CLEANUP-CANDIDATE.md. H06 scratch candidate may proceed in parallel without claiming H05 accepted.

0.31.5 composes APT readiness, tests the cleanup-to-completion contract on temporary fixtures and prepares the H05 laboratory handoff. Actual apply integration remains open; H06 development can proceed in parallel without claiming H05 accepted. See APT-WORKFLOW-ACCEPTANCE.md.

0.32.0 adds the H06 dedicated scratch internal candidate, producer lifecycle contract, cooperative lock and fixture-tested cleanup. Legacy scratch become apply is disabled and the example no longer contains a cleanup age. See SCRATCH-MAINTENANCE.md. Producer integration, check-only transport and native acceptance remain open.

0.32.1 provides a shared locked workspace, producer work_file/release API, standalone check-only scratch bundle and fixture tests. No remote scratch dispatch or apply. See SCRATCH-PRODUCER-API.md.

0.32.2 integrates H06 delegated and combined readiness with pinned SSH, helper digest validation and independent root baseline. See SCRATCH-WORKFLOW-ACCEPTANCE.md. H05/H06 apply and native acceptance remain open; H14 controlled service restart candidate can proceed in parallel.

## Scope decision — 2026-12-11

Retain all existing work; further remediation-framework development is deferred at the 0.36.5 source baseline, with extraction into another repository planned later. Resume the original Phase A gap review and Phase B–D individually callable Ansible playbook backlog, as described in [ORIGINAL-SCOPE-RETURN.md](ORIGINAL-SCOPE-RETURN.md). H05/H06/H14/H15 and RPM apply gates are unchanged. Existing CLI/ad-hoc functionality is retained, no new framework or dispatcher required for new playbooks. Real-machine acceptance remains open. This supersedes the later runtime expansion sequence, not the original safety requirements.
