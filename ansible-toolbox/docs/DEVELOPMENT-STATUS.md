# Development status — 0.36.5 (scope reset)

This is an implementation snapshot, not acceptance. Original foundation
hitlist G01–G36 and scenario work packages H01–H74 remain the planning
reference; do not count a CLI operation as a completed H package.

## Observed repository baseline

0.32.1: all six CI runs succeeded. 0.32.2 and 0.33.0–0.33.7 and 0.34.0–0.34.5 and 0.35.0–0.35.5 and 0.36.0–0.36.3: all six CI runs succeeded for each version; no apply.
0.36.4: 4/6 passed (incorrect stale-baseline fixture). 0.36.5: all six CI runs passed at cfbd2274ced3f23b44df0934cb0fc9e0363080d2.
The owner directed a return to the original playbook backlog; see
[scope decision](ORIGINAL-SCOPE-RETURN.md). Preserve the experimental runtime
in place; no additional runtime features or extraction now.
26 primary administration CLIs including inventory, sasdctl and playbookctl; 201 individual
diagnostic command names, including reused implementations; aliases and
the local backup evidence helper excluded. Existing catalog: 31 playbooks
(24 diagnose, 7 maintain), all originally implemented-unverified. No
production deployment or physical lab acceptance implied. Original full
hitlist documents were supplied separately, not found in this branch.

## Foundation work (36 packages)

| IDs | Implementation coverage | Remaining acceptance/work |
| --- | --- | --- |
| G01–G10 | inventory core, doctor, profiles, CRUD, groups, recovery/export exist | exact mapping, complete dry-run semantics, target resolution CLI, scope/metadata and security review |
| G11–G18 | local reachability, SSH/Ansible probes, facts, shared executor, CI/install tests exist | independent host-key onboarding, capabilities/offboarding, catalog metadata detail, output limits, dry-run, real SSH lab |
| G19–G29 | broad read-only probes exist | gaps in individual metrics, provider/version handling, actual tmp sizes, distribution tests |
| G30–G32 | two initial maintenance playbooks exist | approved units, DNF/Zypper cleanup, safety/verification, scratch acceptance |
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
31 existing playbooks are not a 31/74 completion ratio: one package may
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
| 0.29 | 24 hash-pinned diagnostic playbooks, isolated native runner and recap validation (implemented; CI passed) |
| 0.30 | fixed administrator-owned maintenance policy and local eligibility checks (implemented; CI passed) |
| 0.31 | policy-gated APT precheck, postcondition classification, legacy apply disabled (implemented; CI passed) |
| 0.31.1 | shared bounded APT observation, target policy/account and native-lock/partial checks (implemented; CI passed) |
| 0.31.2 | schema 2 controller policy, exact host-key pinning and pre-dispatch policy revalidation (implemented; CI passed) |
| 0.31.3 | delegated check-only command, caller matching, helper digest and policy intersection (implemented; CI passed) |
| 0.31.4 | gated archive-only cleanup core and independent pinned postcheck (implemented; CI passed) |
| 0.31.5 | combined readiness CLI, strict completion contract and H05 lab matrix (implemented; CI passed) |
| 0.32 | H06 dedicated scratch lifecycle, bounded planning and gated cleanup core; legacy apply disabled (implemented; CI passed) |
| 0.32.1 | shared workspace guard, producer API, reproducible standalone check-only bundle (implemented; CI passed) |
| 0.32.2 | H06 pinned delegated check and combined independent root baseline (implemented; CI passed) |
| 0.33.0 | H14 registered failed-service start candidate, exact policy unit, pinned read-only observation, independent postcondition classifier (implemented; CI passed) |
| 0.33.1 | H14 internal target policy, host-wide flock, persistent attempt reservation, conservative cooldown/reboot handling and completion recording (implemented; CI passed; no helper/apply) |
| 0.33.2 | H14 reproducible delegated check-only helper, strict pinned report validation, internal gated lab start sequencing (implemented; CI passed; no apply) |
| 0.33.3 | H14 independent pinned lab state/HTTP/state observations, three rounds and instance identity stability, strict postcheck CLI (implemented; CI passed; no apply/ledger completion) |
| 0.33.4 | H14 combined readiness, internal attempt-bound completion sequence, fixed lab fixture/disk review and acceptance matrix (implemented; CI passed; native apply disabled) |
| 0.33.5 | H14 selected effective manager configuration and direct dependency/conflict/job review, fixed local postcheck adapter (implemented; CI passed; no released apply) |
| 0.33.6 | H14 bounded selected transitive graph, cycle/conflict/side-effect analysis, local graph adapter and internal elapsed attempt budget (implemented; CI passed; no released apply) |
| 0.33.7 | H14 internal endpoint-to-main-process evidence, fixed native observation adapter, non-overridable release denial and lab evidence checklist (implemented; CI passed; no released apply) |
| 0.34.0 | H15 pinned exact lab deleted-open log candidate, deduplicated allocated/logical byte observation (implemented; CI passed; no apply) |
| 0.34.1 | H15 synthetic fixture, bounded native reader, scoped check-only bundle, independent target policy and pinned delegated report validation (implemented; CI passed; no apply) |
| 0.34.2 | H15 bounded visible process leader FD/mmap observation, double snapshot, strict report and extra-reference block (implemented; CI passed; no apply) |
| 0.34.3 | H15 one-shot lab fixture reopen preparation, exclusive creation, evidence/intent strategy and deny-only release boundary (implemented; CI passed; no native dispatch) |
| 0.34.4 | H15 internal independent baseline and two-round selected postcheck, old inode reference scan, synthetic replacement and signed filesystem delta (implemented; CI passed; no native dispatch) |
| 0.34.5 | H15 internal durable one-shot reservation/completion, integrated fixture rehearsal and release-gate checklist (implemented; CI passed; no native dispatch) |
| 0.35.0 | shared DNF/Zypper bounded fixed-path cache observation, exact pinned policy prechecks and registered candidates (implemented; CI passed; no apply) |
| 0.35.1 | DNF4 selected native Conf main-config/default evidence, fixed launcher/version review and double bracket (implemented; CI passed; no apply) |
| 0.35.2 | Zypper selected static system/vendor config, distinct package/raw/solver paths, drop-in/client/environment and retention blockers (implemented; CI passed; no apply) |
| 0.35.3 | shared RPM delegated check-only bundle, independent target policy and selected native marker/kernel lock evidence (implemented; CI passed; no acquisition/apply) |
| 0.35.4 | internal RPM package-only strategy, bounded independent baseline and protected metadata/package subset/space postconditions (implemented; CI passed; no native dispatch) |
| 0.35.5 | common H15/RPM one-shot storage, shared RPM host attempt budget, internal rehearsal and 30-case lab acceptance matrix (implemented; CI passed; no native dispatch) |
| 0.36.0 | exact lab inactive-service activation review, explicit desired runtime state, pinned precheck and fail-closed classification (implemented; CI passed; no apply) |
| 0.36.1 | independent activation grant/mandatory hold, explicit stop disposition and delegated check-only bundle (implemented; CI passed; no apply) |
| 0.36.2 | activation-specific selected manager/graph review, typed empty condition/assert arrays, runtime and intent bracketing (implemented; CI passed; no apply) |
| 0.36.3 | common H14/activation lock and one-shot accounting model, administrative policy intersection and legacy-history gate (implemented; CI passed; no native dispatch) |
| 0.36.4 | common attempt-bound independent baseline and three-round new invocation/listener/HTTP/stability observations (implemented; CI 4/6, Inventory CLI failed twice on an incorrect stale-baseline fixture; no native dispatch) |
| 0.36.5 | baseline test age correction and strict timestamp type/positivity, architecture boundary proposal (CI passed 6/6; no native dispatch) |
| next | resume original individually callable Ansible playbook backlog; review H16 package/reboot and H17 storage-health evidence gaps, then Phase B network/infrastructure; see [scope decision](ORIGINAL-SCOPE-RETURN.md); common service integration and further remediation framework development deferred to future repository; RPM actual acceptance and native release gates remain open; actual native lock acquisition semantics remain unverified; Zypper native version and effective CLI/repository evidence, DNF repository/privileged CLI evidence remain open; H15 actual lab acceptance and native release gates remain open; H14 remains implemented-unverified, with actual Bookworm acceptance, transitive/incident review, endpoint evidence, trusted privileged packaging, outer deadline and crash/concurrency acceptance required before any native start; producer lab integration; actual SSH/sudo, target helper lab acceptance and reviewed H05/H06 apply integration; parallel lab acceptance and remote output/privacy review remain required before release |
| deferred | Btrfs-specific filesystem/subvolume/scrub reports if required by actual hosts; no migration prerequisite |

Release versions after 0.20 are provisional. Stop expanding ad-hoc scope after these blocks; implement registered maintenance/recovery playbooks next. Full SQL diagnostics remain conditional on a separate credential policy.
