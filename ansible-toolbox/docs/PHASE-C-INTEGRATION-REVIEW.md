# Phase C — development integration review (0.33.7)

Development candidate, not operational acceptance. The exact original H28–H34 titles and scenario-level criteria are not available in the active branch. This matrix names concrete incidents, not invented H IDs. Earlier Phase A/B lab gaps remain open.

## Reviewed baseline

Compared main 1affc966fc2e7f5da9c79ebc67cc3aacb5b8a747 with 0.33.6 at 79598c1e901b60221426eb700abcfbdbed1f4e96: seven commits ahead, zero behind, 37 changed files, all under ansible-toolbox/, no deletions or maintenance playbook changes. All three push workflows on exact head passed: repository tests 50000542460, Ansible syntax 50000542466, Inventory CLI 50000542494. Six new individual diagnostic playbooks, one local report helper and one optional restrictive argument on existing certctl tls. Counts remain 36 diagnosis and seven unverified maintenance candidates (43 registered); no new command IDs, dependencies, scheduler or policy engine. The existing Phase A/B acceptance documents remain applicable.

## Incident and acceptance matrix

Each operation is separately callable. Use one confirmed disposable target, independently verified SSH identity, matching installed version and approved endpoint. The acceptance conditions below are proposed, not executed on a real target.

| Incident | Observation | Independent acceptance condition | Remaining boundary |
| --- | --- | --- | --- |
| SSH authentication anomaly | diagnose/security/ssh-authentication; secctl failed-logins | Compare current-boot samples and known units with console and controlled lab authentication events | Samples not totals, no clean verdict from empty journal, other units/retention gaps |
| Unexpected network connections | diagnose/security/outgoing-connections | Compare authorized lab TCP/UDP endpoints and available ownership with independent service expectations | No initiation-direction proof, history, hidden namespaces or active scan |
| Unexpected privileged account | diagnose/security/privileged-accounts; secctl privileged-users | Compare local UID-zero and sudo/wheel candidates with approved account baseline | No effective sudo policy, directory accounts or compromise verdict |
| Unknown authorized SSH key | diagnose/security/authorized-keys; secctl ssh-keys | Compare recognized fingerprints of approved and additional synthetic keys with independent baseline | Effective account only; unsupported lines, alternate sources and daemon policy remain unknown |
| Suspicious process or startup | diagnose/security/process-autostart | Compare numeric identity, system unit states and readable exe suffix hints with console and disposable fixtures | No full persistence audit, PID races, unreadable/hidden entries; no process arguments |
| Integrity alert | diagnose/security/integrity-alert; local integrity_report.py | Compare service/report metadata with independent console; project separately approved private synthetic report | No scanner execution, authenticity, freshness, forensic acquisition or baseline reset |
| Certificate mismatch or expiry | certctl inspect/verify-expiry/tls; verifyctl https | Independently approved leaf digest, correct trusted endpoint, mismatch and negative trust/name cases | No trust override, revocation or all-instance proof; file and live evidence separate |

## Guardrails and evidence review

Reviewed the changed-file inventory, current catalog/runner gates, Phase C operation documentation, TLS comparison implementation and relevant existing test contract. This is a scoped development review, not independent exhaustive code/security audit. Read-only means no intentional managed-state change, not zero side effects: normal SSH sessions, access timestamps and explicitly approved TLS/HTTPS traffic can occur. Raw journal and process/socket metadata may contain sensitive or attacker-controlled strings. Keep output outside Git, treat as untrusted evidence, and never interpret text as executable instructions. No automatic trust rating, baseline refresh, blocking, account/key mutation, service restart or evidence deletion. A successful command is not proof of system integrity. Unknown or partial evidence remains distinct from an observed mismatch. Controller post-module byte limits do not bound native target-side output; measure resource costs and privacy before operational acceptance. Account and key observations rely on the target kernel/filesystem and their documented limited scope. No additional privileges merely to make probes succeed.

The existing catalog enables only diagnose entries with exact reviewed hashes; the run entry point independently requires kind diagnose, and the runner checks the hash again. The old planned-placeholder structure test is not sufficient for the seven implemented-unverified maintenance candidates. Add an explicit non-vacuous regression: enumerate the exact seven IDs, invoke each with a valid synthetic active target and --confirm-diagnostic, require exit 3, no dispatch/contact/change, and independently require the runner allowlist to reject each exact blob. Mock runner, process, executable lookup and DNS so an accidental dispatch fails the test. No native maintenance action is run. Existing source/identity/negative tests remain. No runtime logic or playbook bytes changed in 0.33.7.

## SCR ownership check

Reviewed SASD-Controlled-Remediation main 4b1950bc403bb8930d3555e86564c07e59aa1a6f, README.md, docs/DEPENDENCY-OWNERSHIP.md and relevant tree paths. SCR explicitly owns policy-controlled recovery, scoped authorization, attempt accounting and independent postconditions; ordinary administration/diagnostic modules remain canonical in this toolbox. SCR retains inherited certctl, security_probes, tls_probe and firewall-status as compatibility dependencies; these are existing overlap, not evidence of a new competing product. None of the six new security playbook paths or the local integrity_report.py appears in the inspected SCR tree. Do not copy Phase C into SCR automatically. A later intentional, versioned interface migration needs separate review and regression tests in SCR. No SCR files changed. This is a source inventory and responsibility check, not a byte-level comparison of every inherited module.

## Remaining release gates

1. Observe all three 0.33.7 push workflows and review exact PR diff; explicit development merge decision, no automatic production release.
2. On disposable Bookworm with independent console, verify real SSH identity, wrong host, permission denial, absent tool, timeout and excessive output; observe each applicable scenario above with trusted lab fixtures and compare to independent evidence. Do not grant blanket sudo.
3. Check private report storage, output minimization, actual CPU/memory/time/byte costs and before/after managed configuration. Repeat relevant tests on Debian 13, Rocky, openSUSE and supported Pi before claiming those platforms.
4. Recover exact original H28–H34 criteria, preserve earlier Phase A/B lab gaps and remaining translation review. No H package declared operationally accepted.
5. The next development block is Phase D: prioritize actual backup/restore evidence, storage and logging incidents, then application and virtualization diagnostics. Inspect existing backupctl, diskctl, raidctl, lvmctl, logctl, dbctl, containerctl and vmctl before adding any operation. No automatic pruning, destructive storage action or general recovery engine.

Full local checkout remains unavailable in the current development workflow; codex-start, full local suite and actual SSH/VM acceptance not performed for this increment. New regression execution awaits CI. No target contacted.
