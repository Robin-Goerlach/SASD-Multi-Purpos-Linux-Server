# Development status — 0.34.0

This is an implementation snapshot, not acceptance. Original foundation
hitlist G01–G36 and scenario work packages H01–H74 remain the planning
reference; do not count a CLI operation as a completed H package.

## Observed repository baseline

0.28.0: all six CI runs succeeded. 0.29.0 implements a diagnostic-only native playbook runner.
26 primary administration CLIs including inventory, sasdctl and playbookctl; 201 individual
diagnostic command names, including reused implementations; aliases and
the local backup evidence helper excluded. Existing catalog: 43 entries
(36 implemented-unverified diagnosis, seven implemented-unverified APT/DNF/Zypper/scratch/failed-service/inactive-service/log-reopen lab candidates). No
production deployment or physical lab acceptance implied. Original full
hitlist documents were supplied separately, not found in this branch.

## Foundation work (36 packages)

| IDs | Implementation coverage | Remaining acceptance/work |
| --- | --- | --- |
| G01–G10 | inventory core, doctor, profiles, CRUD, groups, recovery/export exist | exact mapping, complete dry-run semantics, target resolution CLI, scope/metadata and security review |
| G11–G18 | local reachability, SSH/Ansible probes, facts, shared executor, CI/install tests exist | independent host-key onboarding, capabilities/offboarding, catalog metadata detail, output limits, dry-run, real SSH lab |
| G19–G29 | broad read-only probes exist | gaps in individual metrics, provider/version handling, actual tmp sizes, distribution tests |
| G30–G32 | three native package-cache, one scratch, two service and one synthetic log-reopen lab candidate | approved units, provider acceptance, safety/verification, scratch acceptance |
| G33–G36 | partial service/TLS checks and documentation | functional checks, bounded reports/compare, catalog-only playbook runner, release/acceptance |

No package is formally accepted solely because CI passes. Remaining
immediate ad-hoc scope: real installation/SSH lab, specialized helper and
end-to-end resource/privacy review. Local dry-run and common result schema
are implemented; the planned diagnostic feature scope is frozen. RAID/LVM and resource/cgroup
coverage are now explicit user priorities. Btrfs and further specialty
providers remain optional; no filesystem conversion or cgroup configuration. Then freeze
ad-hoc expansion and move to controlled playbooks, not another indefinitely
growing collection.

## Incident work (74 original H packages)

| Phase | IDs | Packages | Scope |
| --- | --- | ---: | --- |
| A | H01–H17 | 17 | common failures and safe basic maintenance |
| B | H18–H27 | 10 | network, DNS/DHCP, time, Pi |
| C | H28–H34 | 7 | security diagnosis and controlled response |
| D | H35–H51 | 17 | backup/logging, updates, storage, VM, web/database |
| E | H52–H69 | 18 | conditional advanced/provider-specific scenarios |
| F | H70–H74 | 5 | high-risk/manual recovery |

A–D = 51 prioritized packages; E–F = 23 conditional/manual packages.
43 catalog entries are not a 43/74 completion ratio: one package may
combine several probes, one playbook can cover multiple scenarios, and
some work is controller-side or manual only. Map existing playbooks and
new primitives to H acceptance criteria before adding new files. Original
catalog has 55 initial scenarios; larger research hitlist has 163
scenario IDs (122 A–D, 41 E–F), not 163 mandatory playbooks.

## Release gate

- Finish the small read-only application scope and verify independent
  functional checks; no scheduler or monitoring decision engine.
- Catalog command IDs, required arguments, prerequisites, permission
  assumptions, execution perspective, side effects and result contract.
- Controller pipe limits, callback privacy and common result metadata implemented in 0.26.0; remaining end-to-end output bounds, specialized helper review, target trust are release gates. Local dry-run introduced in 0.27.0; provider-specific runtime constraints remain.
- Execute real SSH tests on disposable Debian 12 first, then Debian 13,
  Rocky and openSUSE; ARM/Pi-specific checks on actual supported hardware.
  No production access or deployment during development.
- Use only registered playbooks, explicit change permission, scoped
  privilege and independent postchecks; preserve evidence and console
  recovery rules. No automatic merge or production rollout.

The monitoring server remains a separate project. No percentage of total
effort is objectively measurable from command counts. The diagnostic
implementation is advanced; incident handling and practical acceptance
remain substantial.

## Updated ad-hoc closure sequence (user-approved scope)

| Block | Scope |
| --- | --- |
| 0.20 | database provider, service, local TCP, native readiness, logs (implemented; CI passed) |
| 0.21 | RAID: /proc/mdstat and selected sysfs array state, members and rebuild counters (implemented; CI passed); no assembly or repair |
| 0.22 | LVM: PV/VG/LV sizes, free space and thin-pool usage, fixed reporting commands, no activation or resize (implemented; CI passed) |
| 0.23 | cgroup v2 and one-second host sampling (implemented; CI passed); no limits changes |
| 0.24 | explicit TCP/HTTP/HTTPS/DNS/service/database/filesystem/certificate verification (implemented; CI passed) |
| 0.25 | local CLI-derived catalog and discovery (implemented; CI passed) |
| 0.26 | bounded local capture, callback privacy, result metadata and mount minimization (implemented; CI passed) |
| 0.27 | local previews, common envelope schema, user guide and lab smoke/acceptance preparation (implemented; CI passed) |
| 0.28 | registered playbook discovery, local target validation and native syntax; Phase A mapping (implemented; CI passed) |
| 0.29 | 24 hash-pinned diagnostic playbooks, isolated native runner and recap validation (implemented; CI pending) |
| 0.30 | optional exact SSH pin for reviewed diagnostic runs, bounded pure service graph analysis, seven fail-closed planned maintenance placeholders; no native apply (six CI workflows passed) |
| 0.31 | H16 reboot hints and H17 Linux MD RAID status: two new registered hash-pinned diagnostic playbooks (three push CI workflows passed); no mutation or new CLI |
| 0.31.1 | H16 OS and kernel-module directory context, H17 block transport/rotation hints, explicit reuse of SMART/NVMe and package primitives; three push CI workflows passed; lab pending |
| 0.31.2 | H04 temporary-path inode evidence; H07 logrotate timer/service state and H11 system-wide file-handle/thread/PID limits; two new read-only playbooks; three push CI workflows passed; lab pending |
| 0.31.3 | H12 pending systemd jobs and exact service relationship/condition evidence; H13 independent service/protocol verification tests and guidance; three push CI workflows passed; lab pending |
| 0.31.4 | H05 Debian 12 native autoclean lab candidate, explicit mount/threshold and pre/post evidence; no runner apply; three push CI workflows passed; lab pending |
| 0.31.5 | H05 Rocky 9 DNF package-only cleanup lab candidate; capacity evidence; three push CI workflows passed; lab pending |
| 0.31.6 | H05 Leap 16.0 Zypper package-only cleanup lab candidate; separate RPM and retention guard; three push CI workflows passed; lab pending |
| 0.31.7 | H06 single explicitly released scratch file, identity/mount and capacity checks; three push CI workflows passed; lab pending |
| 0.31.8 | H14 fixed failed HTTP fixture, one start and independent function/state checks; three push CI workflows passed; lab pending |
| 0.31.9 | H14 separate inactive fixture activation, explicit desired state and no administrative hold; three push CI workflows passed; lab pending |
| 0.31.10 | H15 fixed synthetic log reload and independent descriptor/write checks; all seven candidates implemented-unverified; three push CI workflows passed; lab pending |
| 0.31.11 | Maintenance evidence consolidation: reviewed mount identities, action/skip consistency and synthetic assertion regression matrix; three push CI workflows passed; lab pending |
| 0.31.12 | Phase A coverage reconciliation and optional native diagnostic smoke; no maintenance execution; three push CI workflows passed; lab pending |
| 0.31.13 | Final candidate scope review, installed-version preflight and stricter smoke evidence; three push CI workflows passed; merged via PR #2 as development baseline; lab pending |
| 0.32.0 | Phase B route and policy evidence, existing playbook extended; three push CI workflows passed; lab pending |
| 0.32.1 | Phase B detailed link and neighbor cache observations; three push CI workflows passed; lab pending |
| 0.32.2 | Phase B local DNS resolver and NSS observations; three local probes passed, resolvectl unavailable; three push CI workflows passed; lab pending |
| 0.32.3 | Phase B DHCP rendered-option validation and recorded lease anomalies; three push CI workflows passed; lab pending |
| 0.32.4 | Phase B time provider detail; local date succeeded, timedated unavailable, chronyc absent; three push CI workflows passed; lab pending |
| 0.32.5 | Independent SASD AP status playbook, four fixed read-only probes; three push CI workflows passed; hardware lab pending |
| 0.32.6 | Independent redundant-path diagnostic playbook; four native local commands returned zero; three push CI workflows passed; lab pending |
| 0.32.7 | Optional source/device-bound TCP verification in existing verifyctl tcp; local loopback root and non-root probe succeeded, missing device refused; three push CI workflows passed; lab pending |
| 0.32.8 | Phase B integration candidate; IPv4/IPv6 local bound success and refusal verified with matching helper blob; regression tests and bilingual acceptance matrix; all three push and PR checks passed, merged via PR #3; lab pending |
| 0.33.0 | independent SSH authentication incident playbook, bounded visible log samples and service/socket evidence; three push CI workflows passed; lab pending |
| 0.33.1 | independent suspicious-connection playbook with four passive native probes; all four local commands returned zero; three push CI workflows passed; lab pending |
| 0.33.2 | independent privileged-account diagnosis reusing exact account probe and fixed file metadata queries; three native local commands returned zero as root and nobody; three push CI workflows passed; lab pending |
| 0.33.3 | independent current-account SSH key fingerprint diagnosis; exact existing probes, six local synthetic key-file cases passed, three push CI workflows passed; lab pending |
| 0.33.4 | independent process/autostart diagnosis; local process, unit-file and executable-link queries succeeded, timer manager unavailable; synthetic projection fixture passed; three push CI workflows passed; lab pending |
| 0.33.5 | integrity alert diagnosis and separate bounded local report projection; synthetic local report tests passed; all three native target probes unavailable in container; three push CI workflows passed; lab pending |
| 0.33.6 | certificate incident diagnosis by extending certctl tls with optional approved leaf fingerprint and strict result validation; regression tests added, three push CI workflows passed; lab pending |
| 0.33.7 | Phase C integration candidate; bilingual incident and safety review, explicit all-seven maintenance dispatch refusal regression; CI and lab pending |
| next | Phase C development merge review, then Phase D backup and storage incidents; remaining resource/privacy work and disposable Bookworm acceptance continue in parallel; no general engine or production release |
| deferred | Btrfs-specific filesystem/subvolume/scrub reports if required by actual hosts; no migration prerequisite |

Release versions after 0.20 are provisional. Stop expanding ad-hoc scope after these blocks; implement registered maintenance/recovery playbooks next. Full SQL diagnostics remain conditional on a separate credential policy.

## 0.34.0 — recovered hitlist and H35 increment

Phase C 0.33.7 PR #4 was merged after all three PR workflows passed.
The original hitlist version 1.0 (2026-12-09) has been recovered; see
[Phase C/D mapping](PHASE-C-D-HITLIST-MAPPING.md). Earlier documents remain
historical snapshots. H35 adds an optional fresh capacity requirement to
existing backupctl verify-age, with neither a new command ID nor a playbook.
No H35 acceptance claim until real publisher/target/capacity observations
are checked. H36 is next; live recovery belongs to SCR or approved operator.
