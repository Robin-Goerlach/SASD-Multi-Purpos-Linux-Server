# Development status — 0.19.0

This is an implementation snapshot, not acceptance. Original foundation
hitlist G01–G36 and scenario work packages H01–H74 remain the planning
reference; do not count a CLI operation as a completed H package.

## Observed repository baseline

0.18.0: all six CI runs succeeded. 0.19.0 adds seven web operations.
19 primary administration CLIs including inventory; 160 individual
diagnostic command names, including reused implementations; aliases and
the local backup evidence helper excluded. Existing catalog: 26 playbooks
(24 diagnose, 2 maintain), all originally implemented-unverified. No
production deployment or physical lab acceptance implied. Original full
hitlist documents were supplied separately, not found in this branch.

## Foundation work (36 packages)

| IDs | Implementation coverage | Remaining acceptance/work |
| --- | --- | --- |
| G01–G10 | inventory core, doctor, profiles, CRUD, groups, recovery/export exist | exact mapping, complete dry-run semantics, target resolution CLI, scope/metadata and security review |
| G11–G18 | local reachability, SSH/Ansible probes, facts, shared executor, CI/install tests exist | independent host-key onboarding, capabilities/offboarding, machine-readable catalog, output limits, dry-run, real SSH lab |
| G19–G29 | broad read-only probes exist | gaps in individual metrics, provider/version handling, actual tmp sizes, distribution tests |
| G30–G32 | two initial maintenance playbooks exist | approved units, DNF/Zypper cleanup, safety/verification, scratch acceptance |
| G33–G36 | partial service/TLS checks and documentation | functional checks, bounded reports/compare, catalog-only playbook runner, release/acceptance |

No package is formally accepted solely because CI passes. Remaining
immediate ad-hoc scope: database service/readiness (no broad SQL access),
independent functional verification (including explicit HTTP endpoint),
tool discovery/catalog and consistent output/dry-run contracts, shared
executor hardening and installation/SSH lab. Defer specialty storage and
provider extensions until scenario/role needs are confirmed. Then freeze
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
26 existing playbooks are not a 26/74 completion ratio: one package may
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
- Review bounded process output (temporary capture is not a hard bound),
  raw-output confidentiality, callback behavior, target trust, timeout
  and dry-run semantics; consolidate repeated implementations.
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
