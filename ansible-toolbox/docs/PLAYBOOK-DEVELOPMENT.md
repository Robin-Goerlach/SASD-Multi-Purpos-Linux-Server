# Playbook development — 0.33.7

Ad-hoc implementation scope frozen at 201 diagnostic/verification commands;
lab acceptance and remaining remote resource/privacy review are still
release gates. The monitoring server remains a separate caller.

## Implementation stages

| Stage | Deliverable | Gate |
| --- | --- | --- |
| 0.28 | registered playbook discovery, local target validation, syntax | no remote dispatch |
| 0.29 | diagnostic-only native runner (implemented) | one exact active host in sasd_targets, trusted reviewed code, isolated inventory/config, recap and bounded evidence, no implicit become |
| 0.30 | optional exact SSH pin, bounded service relationship analysis core, seven planned maintenance placeholders | no native apply; no generalized decision framework; graph transport remains future work |
| 0.31 | H16 reboot hints and H17 MD RAID status | two fixed read-only playbooks; no native remediation, provider-wide health claims or device probing |
| 0.31.1 | H16/H17 consolidation | fixed contextual probes and incident guidance; no new CLI, no device scan |
| 0.31.2 | H04/H07/H11 | inode evidence and two fixed diagnostic playbooks; no rotation, process or limit changes |
| 0.31.3 | H12/H13 service evidence and verification | pending jobs, explicit unit relationships, existing verifyctl; no start decisions |
| 0.31.4 | H05 Debian 12 obsolete APT archives | explicit disposable lab native candidate; no runner apply; six placeholders unchanged |
| 0.31.5 | H05 Rocky Linux 9 DNF 4.14 packages | separate native lab candidate; no runner apply; five placeholders unchanged |
| 0.31.6 | H05 Leap 16.0 Zypper 1.14.93 package cache | separate native lab candidate; no runner apply; four placeholders unchanged |
| 0.31.7 | H06 one released scratch file | manual disposable Debian 12 candidate; no automatic producer release, age or recursive cleanup; three placeholders unchanged |
| 0.31.8 | H14 fixed failed HTTP fixture | one authorized start and independent state/HTTP checks; two placeholders unchanged |
| 0.31.9 | H14 inactive HTTP fixture | separate running intent and no administrative hold; one start, independent verification; one placeholder unchanged |
| 0.31.10 | H15 fixed synthetic log fixture | exact descriptor/inode and write verification; seven candidates, no runner apply |
| 0.31.11 | Phase A maintenance evidence review | full mount observations, reviewed cache mount identities, skip/action consistency, pre-HTTP state gate, native synthetic assertion tests |
| 0.31.12 | Phase A coverage and lab preparation | H01–H17 mapping against archived list; G groups only; optional diagnostic runner smoke, no target acceptance |
| 0.31.13 | Phase A integration candidate | scope comparison, version preflight before smoke, explicit review checklist |
| 0.32.0 | Phase B route/policy diagnosis | extend existing routes playbook; no network changes, keep Phase A acceptance open |
| 0.32.1 | Phase B link and neighbor evidence | extend existing interfaces playbook; passive cache only; no link changes or reachability inference |
| 0.32.2 | Phase B local DNS configuration and NSS evidence | extend existing dns-local; explicit active queries remain in dnsctl and verifyctl |
| 0.32.3 | Phase B DHCP configured options and lease anomalies | extend existing dhcpctl pool/interfaces, no active lease exchange or new command |
| 0.32.4 | Phase B time synchronization evidence | extend existing time-sync with timesyncd status and numeric Chrony tracking; no clock changes |
| 0.32.5 | Phase B SASD AP incident | new independently callable diagnostic playbook for WLAN PHY, rfkill and fixed AP service chain; no network changes |
| 0.32.6 | Phase B redundant path incident | one independent snapshot of link, routing and optional nexthop objects; no path switching or redundancy verdict |
| 0.32.7 | Phase B bound TCP verification | existing verifyctl tcp with paired source/device arguments and independent evidence; no fallback, failover or new command |
| 0.32.8 | Phase B integration candidate | bilingual incident/acceptance matrix and native loopback regression cases; no runtime changes |
| 0.33.0 | Phase C suspicious SSH authentication | one independent diagnostic playbook for visible authentication samples, service units and TCP listeners; no blocking |
| 0.33.1 | Phase C suspicious network connections | standalone passive socket and local-address evidence; no direction or compromise verdict |
| 0.33.2 | Phase C unexpected privileged accounts | reuse exact existing account probe; supplementary file metadata; no effective policy verdict |
| 0.33.3 | Phase C unknown authorized SSH keys | existing current-account fingerprint and selected default daemon settings probes; no effective authorization verdict |
| 0.33.4 | Phase C suspicious processes and autostart | numeric process identity, system unit-file/timer metadata and bounded executable-link suffix observation; no process or service changes |
| 0.33.5 | Phase C integrity alerts | passive service/timer/report metadata and separate private local report projection; no scanner execution or baseline changes |
| 0.33.6 | Phase C certificate failures | reuse certctl tls with optional explicit expected leaf SHA-256; mandatory trust/name verification unchanged |
| 0.33.7 | Phase C integration candidate | bilingual acceptance matrix and explicit all-seven maintenance refusal regression; no runtime changes |
| next | Phase C development merge review | explicit decision after CI and diff review; then Phase D backup/storage incidents |
| later | Phase B–D | network, security, backup/storage/application recovery, console boundaries |
| conditional | Phase E–F | provider-specific and high-risk/manual cases; not automatically runnable |

The diagnostic runner is designed to fail closed on missing/ambiguous recap, zero hosts,
unexpected host, skipped required precheck, timeout, output limit and
contradictory status. Check mode is not authorization or a sandbox.
No arbitrary shell, extra-vars passthrough, caller-supplied playbook
path, arbitrary become, automatic retry or state-based policy engine.
The strict existing inventory does not store maintenance opt-ins:
require separate explicit administrative approval and reviewed operation-specific privileges; do not extend inventory with untrusted opt-ins.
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
| H05 package caches | pkgctl cache-size; maintain/filesystem/apt-cache-cleanup | Debian 12 autoclean, Rocky 9 DNF packages, Leap 16.0 Zypper clean lab candidates; acceptance open |
| H06 scratch cleanup | maintain/filesystem/tmp-scratch-cleanup | one explicitly released root-owned file, reviewed identity and quiescent producer; never generic /tmp |
| H07 journal/logrotate | logctl journal-usage/rotation-status; diagnose/logging/rotation-status | diagnose first; retention changes require approval |
| H08 read-only/I/O | diskctl readonly; hwctl; kernel logs | preserve evidence, escalate to manual recovery |
| H09 CPU/I/O load | cpuctl sample/load/pressure/io-pressure; diagnose/cpu/load | compare pressure and load, not arbitrary process kill |
| H10 memory/OOM/cgroup | memctl usage/pressure/oom; cgroupctl memory/oom/limits | scoped known service recovery, not global swap changes |
| H11 process limits | procctl list/threads/limits; diagnose/system/process-limits | distinguish task counts and limits |
| H12 systemd | svcctl failed/timers/status/dependencies; diagnose/services/failed-units | confirm exact authorized service |
| H13 independent verify | verifyctl service/tcp/http/https/dns/database/filesystem/certificate | explicit expected condition; no generic health claim |
| H14 unit changes | svcctl status/verify | fixed Debian 12 failed and inactive fixture candidates, separate approval; general service recovery not enabled; forbid SSH/network/core infrastructure |
| H15 log reopen | diskctl open-deleted; svcctl | fixed synthetic fixture reload and descriptor/write checks; real service-specific reopen remains future work |
| H16 package/reboot state | pkgctl manager/broken/updates; hostctl uptime; diagnose/packages/reboot-hints | no automatic upgrades or reboot |
| H17 storage health | diskctl health/nvme; raidctl status; diagnose/hardware/raid-status | alert/manual hardware intervention; no drive repair |

A possible first end-to-end maintenance acceptance candidate: Debian APT download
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

## Next useful diagnostic work (not implemented by 0.30)

Review H16 package/reboot and H17 storage-health gaps first; verify exact mapping against the original hitlist. Then Phase B network/infrastructure. Reuse existing diskctl open-deleted, pkgctl cache-size, svcctl status/dependencies and verifyctl before adding new CLI commands. Specific useful extensions: bounded package-cache allocated-byte and mount observation, selected provider configuration and lock hints (not acquired locks); deleted-open inode deduplication and visibility limits (no signal); additional exact service properties and selected relationship graphs (no start decisions); repeated independent function observations (not continuous availability). Keep them read-only and use only when a playbook requires them. For scratch, never enable age-only removal; require known disposable data, producer lifecycle and reviewed concurrency or leave the action manual.

## 0.31 Phase A additions — implementation, not target acceptance

- `diagnose/packages/reboot-hints`: running kernel and fixed marker names/types immediately below `/run`. GNU find does not traverse below that level or read marker contents. The marker convention is Debian/Ubuntu-specific and may be absent even when reboot is needed. Empty output means only that no matching entry was observed by this probe; no reboot decision or package refresh. Requires GNU timeout/find, uname and access to `/run`.
- `diagnose/hardware/raid-status`: reads `/proc/mdstat` and optionally selected `lsblk` topology fields. Requires readable MD proc status; unavailable status fails, not proof of no arrays. No SMART/NVMe queries, disk wakeup request, rebuild, repair or device mutation. Physical RAID controller state is not covered; use separate existing tools when appropriate.

Both use the existing single-target four-task runner, fixed argv, 20 s probe timeouts, no implicit privilege, and normal controller evidence bounds. Missing optional probes yield partial results. A successful diagnosis means the selected queries completed, not health or reboot clearance. Actual SSH and disposable Bookworm tests remain open. No original hitlist package is marked accepted.

## 0.31.1 H16/H17 consolidation

See [Phase A package and storage diagnostics](PHASE-A-PACKAGE-STORAGE.md) for the observation sequence, explicit device selection, evidence limitations and lab test matrix. Reuse existing pkgctl, hostctl, diskctl and raidctl; the two reviewed playbooks retain their IDs and four-task structure. New probes remain bounded and read-only; no generic device selection or automatic action. No H package is formally accepted.

## 0.31.2 Temporary capacity, log rotation and resource ceilings

See [Phase A capacity and rotation](PHASE-A-CAPACITY-ROTATION.md) for precise observations and acceptance limits. H03/H08 continue to use existing lsof, mount and kernel diagnostics; H12/H13 remain follow-up. No H package is formally accepted. No new ad-hoc CLI or runtime dependency.

## 0.31.3 Service diagnostics and verification

See [Phase A service evidence](PHASE-A-SERVICE-VERIFICATION.md). Pending jobs are optional evidence; exact service status retains selected relationship and condition properties without inferring root cause. Existing verification commands remain independent and distinguish state from protocol evidence. No automatic dependency traversal, service action or generic graph transport. H03/H08 remain covered by existing diagnostics with known gaps; no formal acceptance. Next focus: operation-specific APT cache cleanup, not general orchestration.

## 0.31.4 first H05 maintenance candidate

[APT cache maintenance](APT-CACHE-MAINTENANCE.md) documents the deliberately narrow native autoclean candidate, explicit lab approval, path/mount checks, native locking, check-mode observation and independent capacity condition. The diagnostic-only runner is unchanged; no generic apply, policy engine, automatic retry or privileged helper. H05 remains unaccepted; six other placeholders stay fail-closed.

## 0.31.5 H05 DNF

[DNF cache maintenance](DNF-CACHE-MAINTENANCE.md) uses native package-only clean, not APT obsolete archive semantics. No new runner or acceptance claim.

## 0.31.6 H05 Zypper

[Zypper cache maintenance](ZYPPER-CACHE-MAINTENANCE.md) documents the package-only default, extra download area guard, retention markers, native operation and independent capacity evidence. All three H05 provider candidates remain unaccepted; H06 is next. No general maintenance runner.

## 0.31.7 H06

[Scratch maintenance](SCRATCH-MAINTENANCE.md) documents exact-file release and identity review, observed open references and independent capacity evidence. No producer integration exists; without verified lifecycle and quiescence leave removal manual. No general runner or acceptance claim.

## 0.31.8 H14 failed service

[Failed service recovery](FAILED-SERVICE-RECOVERY.md) implements a single fixed fixture start with exact reviewed bytes, manager/job checks and independent HTTP evidence. This does not yet recover arbitrary production services. No generalized decision, dependency or privileged helper engine. Two placeholders remain, and real lab acceptance is open.

## 0.31.9 H14 inactive service

[Inactive service activation](INACTIVE-SERVICE-ACTIVATION.md) reuses the same fixture bytes but requires distinct authorization, desired running state and explicit absence of an administrative hold. Reject failed states instead of recovering them implicitly. Native state-gate tests use synthetic observations without systemd changes. General service activation and lab acceptance remain open. H15 is next.

## 0.31.10 H15 deleted-open log

[Deleted-open log](DELETED-OPEN-LOG.md) covers a fixed synthetic test writer, native reload, same invocation, exact descriptor switch and observed continued writes. No actual evidence deletion, generic signal or production support. All seven candidates are present; none lab-accepted. Consolidate safety, coverage and practical testing next, not a new framework.

## Scope checkpoint 0.32.5

The product is a collection of independently callable Ansible playbooks and
small diagnostic/verification scripts. Existing primitives may be corrected
for an actual incident, but new work should deliver a concrete, separately
callable operation rather than indefinite CLI or runner expansion. Do not
introduce a policy/scheduling layer or dependency on SCR. Keep network
changes console-only. Count proven incident coverage, not CLI or file count.
See PHASE-B-NETWORK.md for the dedicated AP diagnosis and remaining gaps.
