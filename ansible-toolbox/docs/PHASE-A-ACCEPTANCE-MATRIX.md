# Phase A — coverage and laboratory sequence (0.31.12)

## Source basis and status

Original conversation archive (1), PDF page 41, lists the 17 Phase A
work-package titles. Pages 62–63 describe foundation groups and exact
G01–G05 titles; pages 259–261 record the earlier H mapping and separate
monitoring/diagnosis/playbook/verification responsibilities. The full
original downloadable foundation and scenario Markdown documents are
not present in the reviewed branch. Do not invent missing per-scenario
criteria or treat this reconstruction as their replacement. The labels
below preserve the original H01–H17 wording; evidence and proposed
acceptance criteria are current repository-based analysis, not quotes
from the missing original documents.

Baseline 0.31.11 (bd2958d9669f28d983a724ccbbde7389b9fb26a1):
all three push CI workflows passed, including the 66 synthetic
assertion cases. 26 primary CLI tools, 201 diagnostic/verification
command names, 28 diagnostic playbooks, seven unaccepted maintenance
candidates. No actual disposable-VM acceptance yet. No package is
marked accepted.

## H01–H17

| ID and original title | Available implementation | Remaining evidence / limitation |
| --- | --- | --- |
| H01 – Host-Erreichbarkeit vom Controller prüfen | hostctl DNS/TCP/SSH/Ansible checks | Actual SSH, wrong key and unreachable target; distinguish transport from health. |
| H02 – Dateisystem-, Root- und Inode-Diagnose | diskctl usage/inodes/top; disk-usage/root-breakdown | Compare native byte/inode/mount evidence; separate mount, inode exhaustion and partial I/O. |
| H03 – Gelöschte, noch offene Dateien analysieren | diskctl open-deleted, deleted-open-files | Visibility, rc 1 ambiguity, duplicate inode rows and allocation; no inferred reclaimable bytes. |
| H04 – Temporäre Dateien analysieren | tmp-usage and fixed du/df probes | Separate mount, inaccessible paths, I/O budget; du -x not bind-mount confinement. |
| H05 – APT-, DNF- und Zypper-Paketcaches bereinigen | Three provider-specific lab candidates | Actual native cleanup, locks, metadata/package preservation and capacity verification. |
| H06 – Freigegebene temporäre Arbeitsbereiche bereinigen | One explicitly released scratch file | Producer lifecycle/quiescence manually established; actual unlink and sentinel tests. No general workspace cleanup. |
| H07 – Logrotation und Journal diagnostizieren | logctl and rotation-status/journal-usage | Missing/failed timer, timestamps, cron/custom rotation not covered; no rotation verdict. |
| H08 – Read-only-Dateisysteme und I/O-Fehler untersuchen | diskctl readonly, block-devices, kernel-errors | Lab read-only mount and accessible journal; inaccessible evidence not absence. No automatic repair. |
| H09 – CPU-Load, I/O und Schreibverursacher untersuchen | cpuctl sample/load/pressure; CPU and I/O-wait playbooks | Compare controlled load; explicit write-source attribution and older-host overhead need review. |
| H10 – RAM-, Swap-, OOM- und Cgroup-Diagnose | memctl, cgroupctl and memory playbooks | Controlled memory pressure, v2 and OOM visibility; no global limit changes. |
| H11 – Prozess-, Thread- und FD-Erschöpfung untersuchen | procctl and process-limits | Verify global ceilings versus per-process/user/cgroup limits; no PID availability inference. |
| H12 – Systemd-Dienste und Timer diagnostizieren | svcctl status/failed/timers/dependencies; failed-units and timers | Actual pending jobs, condition/relationship interpretation; no automatic causal inference. |
| H13 – Unabhängige Dienst- und Verbindungsprüfung | verifyctl explicit expected conditions | Verify real mismatch, TLS/name/answer checks, controller vs target perspective; no single health flag. |
| H14 – Dienste kontrolliert starten, neu starten oder neu laden | Fixed HTTP fixture failed/inactive start | Actual fixture acceptance first. Real-service start/restart/reload and service-specific validation remain unimplemented; no generic restart. |
| H15 – Gelöschte Logdateien kontrolliert wieder öffnen | Fixed synthetic writer reload | Local process switch tested; actual systemd and SSH open; no real-service/evidence handling. |
| H16 – Paketstatus und erforderlichen Neustart prüfen | pkgctl, debian-health, reboot-hints | Provider coverage, absent marker ambiguity, running/installed kernel context; no reboot decision. |
| H17 – SMART- und NVMe-Zustand untersuchen | Explicit diskctl health/nvme device, raidctl, raid-status | Real authorized selected hardware, permissions and native result interpretation; no automatic scan or repair. |

This is title-level coverage, not 17/17 completion. H14/H15 test fixtures
are technical candidates, not general production solutions. H05/H06
have explicit narrow implementations. No formal acceptance percentage.

## Foundation reconciliation

| Source group (PDF page 62) | Evidence now | Open |
| --- | --- | --- |
| G01–G10 inventory | Existing inventory/doctor/profile/CRUD/group/export operations | Exact G06–G10 criteria, metadata/security and restore tests |
| G11–G18 connection and execution | SSH/Ansible probes, facts, shared result/limits and runner | Real SSH onboarding/offboarding, negative transport and resource evidence |
| G19–G29 administration tools | Existing fixed diagnostic commands | Provider/version/metric gaps; real targets |
| G30–G36 maintenance and playbook integration | Seven candidates, verifyctl and diagnostic-only playbookctl | Native acceptance, scoped privileges, actual service coverage, release evidence |

Exact first tasks recorded in the archive: G01 repository analysis;
G02 CLI with help/version/doctor; G03 private configuration profiles;
G04 initialize/validate inventory; G05 list/show/search hosts.
The remaining per-ID text and 163 scenario acceptance criteria must be
reconciled when the original Markdown is available. Do not mark the G
groups accepted based on command counts.

## Ordered lab sequence (proposed, all not run)

1. L0: disposable Debian 12 VM and separate controller account, console,
   snapshot, exact non-root SSH account/key, private inventory and
   matching checkout/installed version. No production host.
2. L1: baseline read-only smoke including optional native runner tests
   (LAB-ACCEPTANCE.md section M); record exact commit, version, host,
   hashes, private evidence and negative cases separately.
3. L2: H01–H04/H07–H13/H16–H17 read-only evidence against native
   observations. Measure resource/visibility overhead on older hosts;
   use only disposable virtual disks and expressly selected hardware.
   Do not induce destructive disk, global OOM or network faults.
4. L3: separate Bookworm experiments: APT, scratch, failed and inactive
   HTTP fixture, synthetic log. Follow each operation's existing
   acceptance matrix, snapshot and separate human approval. Test
   negative gates before any authorized positive mutation. Restore
   snapshots between experiments; no shared apply harness.
5. L4: Debian 13 read-only baseline; Rocky 9 DNF 4.14 and Leap 16.0
   Zypper 1.14.93 separate provider tests; no unsupported-version
   mutation. Actual Pi hardware checks when required.
6. L5: record failures, unsupported cases, scope, before/after evidence,
   reviewer and explicit acceptance decision per platform/operation.
   A pass does not extend to other distributions, services or hardware.

Record only sanitized summary decisions in Git; keep raw evidence,
addresses, private inventory, key material and journal contents outside.
Use the separate record fields in LAB-ACCEPTANCE.md. No automatic merge,
apply, retry, rollback or scheduled runs.

## Branch and next development gate

A development PR can be prepared for review once CI is green and the
diff against main is reviewed for scope, documentation and known
blockers. A merge decision is separate from practical release approval.
Keep implemented-unverified statuses, diagnostic-only runner, protected
archive and production boundaries. Do not claim Phase A formally
complete. Remaining priority: real Bookworm evidence, resource/privacy
review, and small service-specific additions only when justified by
actual administrative needs. Then Phase B planning H18–H27; verify its
exact original titles before inventing implementation tasks.
