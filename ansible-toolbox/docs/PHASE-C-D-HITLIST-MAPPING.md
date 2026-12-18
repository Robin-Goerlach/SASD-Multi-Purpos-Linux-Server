# Recovered original scenario mapping — Phase C and start of D (0.34.0)

Planning source: SASD-Ansible-Toolbox-Entwicklungshitliste.md, version 1.0, 2026-12-09; section C/D. Original stored separately in the SASD R&D file collection. This document maps the current implementation against the original H identifiers, not a renumbered roadmap and not an operational acceptance record. The original preceded the project split; controlled mutations now belong to SCR, not the diagnostic toolbox.

## Phase C (0.33.7 merged into main)

| ID | Original scope | Toolbox evidence and remaining work | Mutation boundary |
| --- | --- | --- | --- |
| H28 | Port scan, SSH brute force, internal scan | SSH authentication and connection snapshots exist; confirmed sensor data, direction/NAT and approved-scanner context, synthetic cases open | No automatic block |
| H29 | Verify security actions | independent TLS/service/connection probes exist; provider containment status and management/backup-path acceptance open | SCR owns authorization and recovery postcondition orchestration |
| H30 | Time-limited IP block and targeted undo | no new blocking feature in toolbox; read-only firewall observations only | SCR; no firewall mutation here |
| H31 | Accounts, SSH keys, sudo audit | local accounts, key fingerprints and group candidates; effective policy and independently approved baseline comparison open | no account/key changes |
| H32 | Files, processes, integrity and persistence | PID/unit observations and bounded integrity-report projection; selected file/package attribution, Cron and scanner evidence open | no execution, removal, reset |
| H33 | Evidence preservation and minimized support report | limited separate diagnostics; incident-context report, redaction/authorized delivery and joint space/incident lab scenario open | no destructive maintenance or automated forensic acquisition |
| H34 | Check and renew TLS certificates | certificate and TLS trust/name/fingerprint observations available; real negative lab cases open | renewal and controlled reload: SCR/approved existing mechanism |

None of these H packages is operationally accepted. Keep previous Phase C incident matrix and all Phase A/B laboratory gaps.

## Phase D — original sequence and split

| ID | Original scenario | Toolbox read-only work / remaining gate |
| --- | --- | --- |
| H35 | Backup age, errors, target capacity (BK01–BK03) | Reuse backupctl status, errors, capacity, verify-age. 0.34.0 adds optional fresh capacity requirement; missing/stale/failed/full case fixture and real publisher/target acceptance remain distinct. No pruning. |
| H36 | Integrity, isolated restore, job retry (BK04–BK06) | Inspect recorded checks/restore evidence, no live restore assertion; SCR/approved backup operator handles restore and retry to disposable target. |
| H37 | Central logs and backlog | Inspect forwarding, queue and independent delivery evidence; no queue deletion. |
| H38 | Monitoring agent and independent verification | Confirm installed provider, agent health and stale measurements; no installation or steering. |
| H39 | Updates and package transaction recovery | Diagnose cache age, locks and transaction state; SCR owns approved changes. |
| H40 | Restore configuration and one-shot job | Check approved version/job identity and evidence; recovery is SCR-owned. |
| H41 | Journal, core dumps and application caches | Diagnose sizes and retention; no deletion, cache clearing or evidence alteration. |
| H42 | Deeper performance analysis | Bounded CPU throttling/steal, memory trend, zombies; no process termination. |
| H43 | Limit/recover known resource-intensive jobs | Read cgroup/unit/job observations; quota/priority changes and recovery in SCR. |
| H44 | LVM/thin-pool diagnosis | Reuse lvmctl; data/metadata and VG extents separately; no volume change. |
| H45 | Btrfs diagnosis | Only when present/use confirmed; no balance/scrub. |
| H46 | Docker/Podman health and storage | Reuse existing containerctl; treat socket permissions as privileged. No prune. |
| H47 | Recover known container | Read health and identity; restart and authorization in SCR. |
| H48 | KVM/libvirt diagnosis | Reuse vmctl; guest, steal, snapshot chain, network; no VM shutdown. |
| H49 | Web server and PHP-FPM | Reuse webctl, service and HTTP checks; distinguish configuration/backend/pool issues without private content. |
| H50 | MariaDB/PostgreSQL diagnosis | Reuse dbctl; approved least-privilege queries for locks/WAL/connections; no query kills. |
| H51 | Compare recurring incidents | Compare two existing compatible structured reports; no history/monitoring engine. |

This is a work sequence, not a claim that the operations or scenario tests are all implemented. Confirm provider, target and permissions before implementing or running provider-dependent checks. No new framework, scheduler, automatic remediation, or mandatory SCR runtime dependency. No change to archive branches.
