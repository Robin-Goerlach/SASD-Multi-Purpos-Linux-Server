# SASD Ansible Operations Toolbox

> **Archived development snapshot — 12 December 2026.** This branch is retained for historical reference only. The controlled remediation research continues independently at [SASD Controlled Remediation](https://github.com/Robin-Goerlach/SASD-Controlled-Remediation). The active Ansible Operations Toolbox follows its separate original scope in [main](https://github.com/Robin-Goerlach/SASD-Multi-Purpos-Linux-Server/tree/main/ansible-toolbox) after integration. Do not merge this archive into the active toolbox or deploy its experimental recovery code. The original, unchanged archive snapshot is [aaf377e01926](https://github.com/Robin-Goerlach/SASD-Multi-Purpos-Linux-Server/commit/aaf377e019269fb50cc4716478d80d42eef205bc).


Unabhängige Bibliothek einzeln aufrufbarer Ansible-Playbooks für Linux. Keine Monitoring-, Scheduler-, Event-, Policy- oder Entscheidungs-Engine. Kein automatischer Aufruf, keine Installation auf inf01 und keine Änderung bestehender Host-Konfigurationen. Der spätere Aufrufer entscheidet, wann und auf welchem Host welches Werkzeug läuft.

## Einstieg

Controller: ansible-core (Entwicklungsziel 2.19–2.21), unterstützte Python-Version gemäß Ansible-Dokumentation. Ziel: systemd-Linux mit Python, GNU coreutils und den jeweils genannten Diagnosewerkzeugen. Debian 12/13 zuerst, Rocky Linux und openSUSE anschließend testen. Keine Galaxy-Collections erforderlich. Fehlende optionale Werkzeuge werden gemeldet, nicht automatisch installiert. SSH-Hostkey-Prüfung bleibt aktiv.

```bash
cd ansible-toolbox
ansible-playbook -i /secure/site-inventory.yml playbooks/diagnose/cpu/load.yml --limit testhost --check
ansible-playbook -i /secure/site-inventory.yml playbooks/diagnose/filesystem/disk-usage.yml --limit testhost
# Only after a matching administrator-owned policy and confirmed lab target:
playbookctl precheck maintain/filesystem/apt-cache-cleanup testhost -i /secure/site-inventory.yml --source-root . --confirm-precheck
```

Jeder Aufruf benötigt genau einen Host in der Gruppe sasd_targets. Diagnose läuft mit den Rechten des SSH-Kontos (kein implizites become); eingeschränkte Sichtbarkeit ist möglich. Für wartungsbedingte root-Zugriffe gelten separate, vorher geprüfte Berechtigungen. Die opt-in-Variablen sind eine Fehlbedienungssperre, **keine Sicherheitsgrenze**: Ein vertrauenswürdiger Controller und vertrauenswürdige Inventare/Extra-Variablen sind Voraussetzung. Niemals unvalidierte Monitoring-Eventdaten als Ansible-Extra-Variablen oder Kommandos verwenden.

Diagnose-Playbooks sind auch im Ansible-Check-Modus aktiv, da ihre Befehle lesend sind. Jede Probe erhält eine Laufzeitbegrenzung und liefert Kommando, Rückgabewert, stdout/stderr. Fehler erforderlicher Probes machen den Lauf fehlerhaft; optionale fehlende Tools bleiben sichtbar. Ein erfolgreicher Exitcode bedeutet nicht, dass die Maschine gesund ist. lsof kann bei fehlenden Treffern rc=1 zurückgeben. Die Diagnoseausgaben können interne Adressen, Prozessnamen und vertrauliche Journalinhalte enthalten; nur berechtigte Empfänger, begrenzte Aufbewahrung, keine öffentliche CI-Ausgabe von echten Hosts. Top-Level-du kann Last erzeugen; keine aggressive Wiederholung. ps-CPU-Werte sind keine momentanen Messwerte. Fehlende Berechtigungen und leere Ausgaben sind kein Gesundheitsnachweis.

## Wartung

- apt-cache-cleanup: 0.31.0 unterstützt eine lesende Vorprüfung. Die bisherige become-Variante ist deaktiviert, auch bei direktem Ansible-Aufruf. Keine Bereinigung bis zur Freigabe des begrenzten Ziel-Helpers. Siehe docs/APT-CACHE-MAINTENANCE.md.
- tmp-scratch-cleanup: 0.32.0 internal candidate for explicitly disposable files in /tmp/sasd-remediation only. The previous become/age-based apply path is disabled. See docs/SCRATCH-MAINTENANCE.md; no general /tmp cleanup or automatic timer.

Keine Wartungsoperation ist über playbookctl ausführbar. Auch das Scratch-Playbook ist jetzt außerhalb des Check-Modus gesperrt; keine Wartungsoperation ist freigegeben. Keine automatische Wiederholung, keine Freigabeentscheidung, keine pauschalen Root-Schlüssel. Parallelität, Berechtigungsgrenzen, Alarmierung und Eskalation sind Aufgaben des späteren Aufrufers.

## Katalog und Status

- catalog.json: maschinenlesbarer Index der vorhandenen Playbooks.
- CATALOG.md: weitere Was-wäre-wenn-Szenarien; geplant bedeutet nicht ausführbar.
- AGENTS.md: Entwicklungs- und Abnahmeregeln.
- tests/check.sh: Katalogprüfung und Ansible-Syntaxprüfung ohne Verbindung zu echten Hosts.

Alle enthaltenen Playbooks sind Erstimplementierungen; die Syntaxprüfung und Labortests sind vor Freigabe erforderlich. Keine produktive Ausführung aus diesem Branch. 

## Administration CLI

See [inventory](docs/INVENTORY.md) for private local inventory management and [hostctl](docs/HOSTCTL.md) for the first single-target connectivity and facts tools. These are independent of monitoring and do not automatically execute playbooks.


[Diskctl](docs/DISKCTL.md) adds individual read-only storage probes. The combined incident playbooks remain available. Optional explicit SMART/NVMe probes are available; cleanup remains separate.


[CPU, memory and process tools](docs/SYSTEM-TOOLS.md) add cpuctl, memctl and procctl using the shared read-only executor.


[Service tools](docs/SVCCTL.md) add svcctl for systemd state, failed units, timers, sockets, resources and state-only verification. Service changes remain separate.


[Network tools](docs/NETCTL.md) add sasd-netctl for read-only interface, route, socket, resolver, forwarding, bridge, time and nftables diagnostics. No netctl alias or automatic network changes.


[Log tools](docs/LOGCTL.md) add logctl for bounded journal queries, visible disk usage, local logging service status and explicit consistency checks. No log modification or automatic delivery claims.

[Package tools](docs/PKGCTL.md) add pkgctl with distribution-specific APT/DNF/Zypper diagnostics, existing metadata only and no automatic package changes.

[Certificate tools](docs/CERTCTL.md) add certctl for public certificate metadata, expiry and verified TLS handshakes. Deployment/renewal remains separate.


[Backup tools](docs/BACKUPCTL.md) add backupctl and local evidence validation/Restic report conversion. No repository access or live restore; requires a separately published status report.


[Security tools](docs/SECCTL.md) add secctl for local account/group hints, SSH metadata, login observations, known security units, current hardening settings and reused firewall/package queries. No remediation or integrity baseline updates.


[Hardware tools](docs/HWCTL.md) add hwctl for Linux sysfs observations and optional Raspberry Pi firmware flags. No hardware control or new runtime library.


[VM tools](docs/VMCTL.md) add vmctl for read-only KVM/libvirt diagnostics through native Ansible ad-hoc calls. No VM changes.

## Development stages and scope

1. Inventory management and shared execution core (implemented; deployment acceptance pending).
2. Ansible ad-hoc script package (implementation scope frozen; acceptance pending): short controller-side commands, one operation/host, native Ansible command/setup/ping modules; local inventory and controller-side DNS/TCP/SSH/TLS checks are explicit exceptions. Optional target utilities are used only by the relevant command. No alternative remote framework.
3. Consolidation and acceptance of the ad-hoc package: container and application probes, catalog/contract review, shared primitives, real lab SSH and distribution tests.
4. Individually callable maintenance and recovery playbooks, following the original scenario catalog and development hitlist. Existing 26 playbooks remain in place; no orchestration or automatic decision logic.

The monitoring server remains a separate caller. It chooses the host, tool and timing. The toolbox does not schedule, decide, retry or automatically repair. No production readiness claim from CI alone.


[Container tools](docs/CONTAINERCTL.md) add containerctl for optional Docker/Podman observations via Ansible ad-hoc. No container changes or new runtime library.

[DNS and DHCP tools](docs/DNS-DHCP-TOOLS.md) add dnsctl and dhcpctl for explicit DNS queries, Pi-hole service state and the existing SASD dnsmasq lease/pool observations. No changes or new Python dependencies.

[Web tools](docs/WEBCTL.md) add webctl for Apache, Nginx and PHP metadata. [Development status](docs/DEVELOPMENT-STATUS.md) maps current coverage and remaining work to the original G/H hitlists.

[Database tools](docs/DBCTL.md) add dbctl for MariaDB/PostgreSQL service and loopback readiness observations without database credentials.

[RAID tools](docs/RAIDCTL.md) add raidctl for read-only Linux MD array state, members, degradation, sync and capacity observations. No device manipulation.

[LVM tools](docs/LVMCTL.md) add lvmctl for PV/VG/LV metadata, capacity and explicit live utilization reports. No volume changes.

[Cgroup and resource tools](docs/CGROUPCTL.md) add cgroupctl and cpuctl sample for visible cgroup v2 and short host resource observations. No resource configuration or permanent agent.

[Verification tools](docs/VERIFYCTL.md) add verifyctl for explicit single-host postconditions with independent controller-side HTTP/TLS/TCP checks and reused Ansible diagnostics. No repair or orchestration.

[Local tool catalog](docs/SASDCTL.md) adds sasdctl for machine-readable discovery of the actual CLI declarations. No operation dispatch, inventory access or remote connectivity in catalog queries. The scenario/playbook catalog remains separate.

[Shared execution hardening](docs/EXECUTOR-HARDENING.md) documents 0.26.0 controller capture bounds, callback privacy and remaining release gates.

[Ad-hoc installation and user guide](docs/AD-HOC-USER-GUIDE.md), [common result contract](docs/RESULT-CONTRACT.md) and [lab acceptance procedure](docs/LAB-ACCEPTANCE.md) prepare 0.27.0 for controlled lab testing. All 201 diagnostic/verification commands support local --dry-run. Actual lab acceptance and remaining remote resource bounds are open release gates.

[Playbookctl](docs/PLAYBOOKCTL.md) starts 0.28.0 with local registered playbook discovery, exact target validation and native syntax-only checking. Remote execution remains disabled. [Playbook development plan](docs/PLAYBOOK-DEVELOPMENT.md) maps Phase A to existing primitives and gates the runner and maintenance authorization separately.

Version 0.29.0 adds explicit diagnostic-only `playbookctl run` for the 24 reviewed SHA-256-pinned diagnostic files. Maintenance stays disabled. See docs/PLAYBOOKCTL.md for confirmation, result semantics and lab-only constraints.

Version 0.30.0 adds local `playbookctl policy-validate` and `policy-check` against a fixed root-owned deny-by-default policy. Both maintenance playbooks remain disabled. See [maintenance policy](docs/MAINTENANCE-POLICY.md).

Version 0.31.0 adds policy-gated APT cache preflight, a pure future postcondition classifier and disables the old APT become apply path. No privileged action is enabled. [APT maintenance candidate](docs/APT-CACHE-MAINTENANCE.md).

Version 0.31.1 adds the standalone check-only [APT target helper](docs/APT-TARGET-HELPER.md). It shares the unprivileged observation logic, validates a separate root-owned target policy and checks native record locks/empty partial. No apply, privilege grant or remote root invocation is enabled.

Version 0.31.2 requires a controller maintenance policy schema 2 with an independently confirmed Ed25519 host public key, used for a single pinned SSH trust configuration during APT precheck. See [maintenance SSH trust](docs/MAINTENANCE-SSH-TRUST.md). No apply or privileged remote helper invocation.

Version 0.31.3 adds `playbookctl privileged-precheck` for a separately reviewed check-only target helper via pinned SSH. Both policies constrain the result; no apply, automatic helper installation or sudo rule is supplied. See [delegated APT check](docs/APT-DELEGATED-CHECK.md).

Version 0.31.4 adds an internal, release-gated APT archive cleanup candidate and independent pinned root free-space postcheck. Only temporary fixtures are removed in tests. No apply command or production privilege grant. See [APT cleanup candidate](docs/APT-CLEANUP-CANDIDATE.md).

Version 0.31.5 adds `playbookctl maintenance-check` to compose APT readiness observations, plus a future completion contract and [lab handoff](docs/APT-WORKFLOW-ACCEPTANCE.md). Apply remains disabled.

Version 0.32.0 introduces the dedicated scratch candidate with explicit lifecycle naming, seven-day minimum age, cooperative flock and goal-based fixture cleanup. Both legacy maintenance apply paths are disabled. [Scratch maintenance](docs/SCRATCH-MAINTENANCE.md).

Version 0.32.1 adds the local scratch producer API and reproducible standalone check-only helper bundle. See [producer API](docs/SCRATCH-PRODUCER-API.md). No remote scratch dispatch, sudo installation or apply.

Version 0.32.2 extends privileged-precheck and maintenance-check to the dedicated scratch candidate. See [scratch readiness](docs/SCRATCH-WORKFLOW-ACCEPTANCE.md). No privileged apply or production deployment.

Version 0.33.0 adds the registered H14 failed-service recovery candidate and policy-pinned read-only `playbookctl precheck`. See [service recovery](docs/SERVICE-RECOVERY.md). No service mutation is exposed.

Version 0.33.1 adds internal H14 target policy and persistent attempt accounting (host lock, durable reservation, cooldown, fail-closed completion). See [target recovery foundations](docs/SERVICE-RECOVERY-TARGET.md). No privileged entry point or service mutation is exposed.

Version 0.33.2 adds a reproducible delegated H14 check-only helper, policy-pinned strict report validation and an internal disabled lab start candidate. See [service recovery helper](docs/SERVICE-RECOVERY-HELPER.md). No privileged service mutation is exposed.

Version 0.33.3 adds a read-only H14 lab postcheck, checking fixed target-loopback HTTP and stable systemd invocation over three pinned observation rounds. See [service postcheck](docs/SERVICE-RECOVERY-POSTCHECK.md). No service start or attempt completion is exposed.

Version 0.33.4 adds combined H14 readiness, fixture-tested same-attempt completion sequencing and a disposable Bookworm lab fixture and acceptance matrix. See [service recovery lab](docs/SERVICE-RECOVERY-LAB.md). Native apply remains disabled.

Version 0.33.5 adds an internal lab-only selected effective systemd configuration, direct dependency/conflict and job review, plus a fixed local native postcheck adapter. See [manager review](docs/SERVICE-RECOVERY-MANAGER-REVIEW.md). No apply is exposed.

Version 0.33.6 adds a reusable bounded systemd relationship graph, internal lab graph adapter and elapsed attempt budget. See [graph review](docs/SERVICE-RECOVERY-GRAPH.md). Native apply remains disabled.

Version 0.33.7 adds internal listener-to-main-process evidence and an explicit deny-only H14 native-start release boundary. See [release gate and lab evidence](docs/SERVICE-RECOVERY-RELEASE-GATE.md). No apply is exposed; actual lab acceptance remains open.

Version 0.34.0 begins H15: exact policy-pinned deleted-open lab log observation with deduplicated logical and allocated bytes. See [deleted-open log](docs/DELETED-OPEN-LOG.md). No signal, log change or apply is exposed.

Version 0.34.1 adds the disposable H15 lab fixture, fixed delegated check-only helper and independent target policy. See [H15 helper](docs/DELETED-OPEN-LOG-HELPER.md). No signal, reopening or apply is exposed.

Version 0.34.2 adds bounded selected cross-process FD/mmap reference evidence for H15 and blocks candidates with extra references. See [holder observation](docs/DELETED-OPEN-LOG-HOLDERS.md). No apply; not proof of all kernel references.

Version 0.34.3 adds the H15 disposable fixture's one-shot reopen preparation and a separate deny-only strategy review. See [fixture-specific reopen](docs/DELETED-OPEN-LOG-REOPEN.md). No toolbox signal dispatch or apply.

Version 0.34.4 adds an internal H15 baseline and two-round independent selected postcheck, including prior inode reference evidence, synthetic replacement and signed availability delta. See [postcheck](docs/DELETED-OPEN-LOG-POSTCHECK.md). No native dispatch or release.

Version 0.34.5 adds an internal one-shot durable H15 attempt boundary and fixture integration rehearsal. See [H15 release boundary](docs/DELETED-OPEN-LOG-RELEASE-GATE.md). No native dispatch, actual lab acceptance or released apply.

Version 0.35.0 introduces shared DNF/Zypper fixed-path metadata-only cache observation and two registered policy-pinned prechecks. See [RPM cache maintenance](docs/RPM-CACHE-MAINTENANCE.md). APT is unchanged; no RPM cleanup or native package-manager invocation.

Version 0.35.1 adds selected DNF4 native main-configuration evidence and conservative provider/launcher checks. See [DNF configuration review](docs/DNF-CACHE-CONFIGURATION.md). No DNF CLI or cleanup; effective privileged configuration remains unverified.

Version 0.35.2 adds selected Zypper/libzypp static configuration review, distinct cache roles and configuration-layer/retention blockers. See [Zypper configuration review](docs/ZYPPER-CACHE-CONFIGURATION.md). No Zypper execution or cleanup; effective privileged configuration remains unverified.

Version 0.35.3 adds shared RPM delegated check-only lock hint evidence, strict policy/identity validation and a reproducible helper. See [RPM lock evidence](docs/RPM-CACHE-LOCKS.md). No native acquisition or cleanup.

Version 0.35.4 adds internal RPM package-only strategy descriptions and independent selected protected metadata and space postconditions. See [RPM postcheck](docs/RPM-CACHE-POSTCHECK.md). No native dispatch or cleanup release.

Version 0.35.5 completes the current internal RPM candidate block with shared H15/RPM one-shot storage, test-substituted integration and a 30-case lab acceptance matrix. See [RPM release gate](docs/RPM-CACHE-RELEASE-GATE.md). No native cleanup, real VM acceptance or production release.

Version 0.36.0 adds registered inactive-service activation review for the synthetic lab unit, explicit desired runtime state and policy-pinned precheck. See [service activation](docs/SERVICE-ACTIVATION.md). No native activation or boot-policy change.

Version 0.36.1 adds independent activation target intent, mandatory explicit administrative hold and a reproducible delegated check-only helper. See [activation intent](docs/SERVICE-ACTIVATION-INTENT.md). No native activation or automatic hold release.

Version 0.36.2 adds internal activation-specific selected manager/dependency/condition review reusing H14 parsers and graph traversal. See [activation graph](docs/SERVICE-ACTIVATION-GRAPH.md). No native activation or new privileged route.

Version 0.36.3 adds internal shared service-operation coordination for H14 and inactive activation, reusing the existing H14 lock and durable one-shot storage. See [service operation boundary](docs/SERVICE-OPERATION-BOUNDARY.md). No native dispatch or migration of existing attempt history.

Version 0.36.4 adds common internal attempt-bound service baseline and three-round independent selected functional/stability postcheck. See [service operation postcheck](docs/SERVICE-OPERATION-POSTCHECK.md). No native dispatch or new helper route.

## Project boundary — return to the original plan

The owner decided on 2026-12-11 to retain the existing administration CLI and experimental controlled-remediation code in place at the stabilized 0.36.5 baseline, defer further runtime feature development and later extract that work into a separate repository. Development here resumes the original individually callable Ansible playbook backlog. See [the scope decision and work order](docs/ORIGINAL-SCOPE-RETURN.md). The earlier [product boundary proposal](docs/PRODUCT-BOUNDARY-PROPOSAL.md) is historical; no migration or native operation release is approved now. Existing maintenance and safety gates remain intact.
