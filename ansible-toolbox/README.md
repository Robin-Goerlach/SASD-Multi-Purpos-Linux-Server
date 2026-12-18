# SASD Ansible Operations Toolbox

Unabhängige Bibliothek einzeln aufrufbarer Ansible-Playbooks für Linux. Keine Monitoring-, Scheduler-, Event-, Policy- oder Entscheidungs-Engine. Kein automatischer Aufruf, keine Installation auf inf01 und keine Änderung bestehender Host-Konfigurationen. Der spätere Aufrufer entscheidet, wann und auf welchem Host welches Werkzeug läuft.

## Einstieg

Controller: ansible-core (Entwicklungsziel 2.19–2.21), unterstützte Python-Version gemäß Ansible-Dokumentation. Ziel: systemd-Linux mit Python, GNU coreutils und den jeweils genannten Diagnosewerkzeugen. Debian 12/13 zuerst, Rocky Linux und openSUSE anschließend testen. Keine Galaxy-Collections erforderlich. Fehlende optionale Werkzeuge werden gemeldet, nicht automatisch installiert. SSH-Hostkey-Prüfung bleibt aktiv.

```bash
cd ansible-toolbox
ansible-playbook -i /secure/site-inventory.yml playbooks/diagnose/cpu/load.yml --limit testhost --check
ansible-playbook -i /secure/site-inventory.yml playbooks/diagnose/filesystem/disk-usage.yml --limit testhost
# Wartung: siehe docs/APT-CACHE-MAINTENANCE.md; nur ausdrücklich bestätigte Wegwerf-VM.
```

Jeder Aufruf benötigt genau einen Host in der Gruppe sasd_targets. Diagnose läuft mit den Rechten des SSH-Kontos (kein implizites become); eingeschränkte Sichtbarkeit ist möglich. Für wartungsbedingte root-Zugriffe gelten separate, vorher geprüfte Berechtigungen. Die opt-in-Variablen sind eine Fehlbedienungssperre, **keine Sicherheitsgrenze**: Ein vertrauenswürdiger Controller und vertrauenswürdige Inventare/Extra-Variablen sind Voraussetzung. Niemals unvalidierte Monitoring-Eventdaten als Ansible-Extra-Variablen oder Kommandos verwenden.

Diagnose-Playbooks sind auch im Ansible-Check-Modus aktiv, da ihre Befehle lesend sind. Jede Probe erhält eine Laufzeitbegrenzung und liefert Kommando, Rückgabewert, stdout/stderr. Fehler erforderlicher Probes machen den Lauf fehlerhaft; optionale fehlende Tools bleiben sichtbar. Ein erfolgreicher Exitcode bedeutet nicht, dass die Maschine gesund ist. lsof kann bei fehlenden Treffern rc=1 zurückgeben. Die Diagnoseausgaben können interne Adressen, Prozessnamen und vertrauliche Journalinhalte enthalten; nur berechtigte Empfänger, begrenzte Aufbewahrung, keine öffentliche CI-Ausgabe von echten Hosts. Top-Level-du kann Last erzeugen; keine aggressive Wiederholung. ps-CPU-Werte sind keine momentanen Messwerte. Fehlende Berechtigungen und leere Ausgaben sind kein Gesundheitsnachweis.

## Wartung

Sieben Wartungsplaybooks sind als `implemented-unverified` registriert:
Debian 12 `apt-get autoclean`, Rocky Linux 9 DNF 4.14 `dnf clean packages`
und openSUSE Leap 16.0 Zypper 1.14.93 `zypper clean`.
Hinzu kommt die einzeln freigegebene Scratch-Datei auf Debian 12.
Hinzu kommt die Wiederherstellung eines fest vorgegebenen HTTP-Testdienstes auf Debian 12.
Die gezielte Aktivierung desselben inaktiven Testdienstes ist separat implementiert.
Hinzu kommt die Wiederöffnung eines synthetischen Testlogs auf Debian 12.
Alle sieben sind nicht abgenommene Laborkandidaten.
Nur ein ausdrücklich autorisierter Wegwerf-Host und ein separat bestätigter
Root-Kontext sind zulässig; keine produktive Anwendung. Siehe
[APT-Cache-Wartung](docs/APT-CACHE-MAINTENANCE.md) und
[DNF-Cache-Wartung](docs/DNF-CACHE-MAINTENANCE.md) sowie
[Zypper-Cache-Wartung](docs/ZYPPER-CACHE-MAINTENANCE.md) und
[Scratch-Wartung](docs/SCRATCH-MAINTENANCE.md) sowie
[Dienstwiederherstellung](docs/FAILED-SERVICE-RECOVERY.md) und
[Dienstaktivierung](docs/INACTIVE-SERVICE-ACTIVATION.md) und
[Log-Wiederöffnung](docs/DELETED-OPEN-LOG.md). Keine geplanten Wartungsplatzhalter verbleiben.
`playbookctl run` führt ausschließlich die 36 geprüften Diagnose-Playbooks aus.

Keine automatische Löschung, kein automatischer Dienststart, keine
allgemeine /tmp-Bereinigung, kein privilegierter Helper. Das tmpfiles-Beispiel
hat keine Altersbereinigung; es ist keine Installationsanweisung.

Jede zukünftige Wartungsaktion benötigt einen engen, fachlich begründeten
Umfang, explizite Zustimmung, geprüfte Berechtigungen und unabhängige
Vor-/Nachbedingungen. Fehlende Sicherheit oder Laborabnahme bedeutet:
Diagnose und manuelle Eskalation statt automatischer Änderung.

## Katalog und Status

- catalog.json: maschinenlesbarer Index der vorhandenen Playbooks.
- CATALOG.md: weitere Was-wäre-wenn-Szenarien; geplant bedeutet nicht ausführbar.
- AGENTS.md: Entwicklungs- und Abnahmeregeln.
- tests/check.sh: Katalogprüfung und Ansible-Syntaxprüfung ohne Verbindung zu echten Hosts.

Die 36 Diagnose-Playbooks sind Erstimplementierungen; sieben Wartungskandidaten sind implementiert, aber nicht abgenommen. Die Syntaxprüfung und Labortests sind vor Freigabe erforderlich. Keine produktive Ausführung aus diesem Branch. 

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
4. Individually callable maintenance and recovery playbooks, following the original scenario catalog and development hitlist. 36 diagnostic playbooks, seven unverified maintenance candidates are registered; no orchestration or automatic decision logic.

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

[Playbookctl](docs/PLAYBOOKCTL.md) starts 0.28.0 with local registered playbook discovery, exact target validation and native syntax-only checking. This stage supports local operations only. [Playbook development plan](docs/PLAYBOOK-DEVELOPMENT.md) maps Phase A to existing primitives and gates the runner and maintenance authorization separately.

Version 0.29.0 adds explicit diagnostic-only `playbookctl run` for the 24 reviewed SHA-256-pinned diagnostic files. Maintenance stays disabled. See docs/PLAYBOOKCTL.md for confirmation, result semantics and lab-only constraints.

## Version 0.30.0 — Diagnostic safety and Phase A preparation

The diagnostic runner supports an optional exact Ed25519 SSH host public-key pin (`--host-key`), obtained independently at the target console. Ordinary strict known-host checking remains the default. The bounded read-only relationship analysis core is available to future service diagnostics, but has no native collector or CLI yet. All seven planned maintenance entries deny application; the remaining Phase A–D playbooks are the development priority. See [playbook development](docs/PLAYBOOK-DEVELOPMENT.md) and [diagnostic safety](docs/DIAGNOSTIC-SAFETY.md). No native target acceptance is claimed.

## Version 0.31.0 — Phase A diagnostic playbooks

Two independently callable read-only playbooks extend H16/H17: `diagnose/packages/reboot-hints` (running kernel and visible reboot-marker names/types) and `diagnose/hardware/raid-status` (Linux MD status and selected block topology). Both use the existing runner, not new administration commands. No reboot, update, disk repair or other mutation. See [playbook development](docs/PLAYBOOK-DEVELOPMENT.md) for limitations.

## Version 0.31.1 — Phase A consolidation

H16 reboot hints now include OS identity and visible kernel-module directory names; H17 RAID topology adds transport and rotation hints for manual device selection. Existing `pkgctl`, `diskctl health/nvme` and `raidctl` remain independent. See [Phase A package and storage diagnostics](docs/PHASE-A-PACKAGE-STORAGE.md). No new CLI, automatic disk scan, package update, reboot or repair; all seven maintenance entries remain planned.

## Version 0.31.2 — Phase A capacity and rotation

The temporary-directory diagnosis now includes inode capacity. New individually callable `diagnose/logging/rotation-status` and `diagnose/system/process-limits` playbooks observe fixed systemd properties and Linux system-wide resource ceilings. See [Phase A capacity and rotation](docs/PHASE-A-CAPACITY-ROTATION.md). No rotation, deletion, process signals, limits changes or automatic remediation.

## Version 0.31.3 — Service evidence and independent verification

`diagnose/services/failed-units` now observes pending systemd jobs as optional evidence. Existing `svcctl status` reports selected dependency and ordering properties plus condition/assertion results for an explicitly selected service. Existing `verifyctl` remains independent; tests distinguish loaded/active from HTTP mismatch and unavailable evidence. See [Phase A service evidence](docs/PHASE-A-SERVICE-VERIFICATION.md). No new CLI, service action or dependency engine.

## Version 0.31.4 — First bounded maintenance candidate

The existing APT cache playbook implements obsolete archive cleanup via native `apt-get autoclean` for an explicitly authorized disposable Debian 12 VM. The diagnostic runner remains unchanged and cannot apply maintenance. Check mode observes only; explicit mount and capacity goal, path checks, native locking and independent before/after measurements are required. No package removal, update or generic privileged helper. See [APT cache maintenance](docs/APT-CACHE-MAINTENANCE.md); actual lab acceptance is open.

## Version 0.31.5 — DNF cache lab candidate

H05 adds a separate Rocky Linux 9 / DNF 4.14 native package-cache cleanup candidate. All cached RPMs in scope may be removed, not only obsolete ones. See [DNF cache maintenance](docs/DNF-CACHE-MAINTENANCE.md). No playbookctl apply or production release.

## Version 0.31.6 — Zypper cache lab candidate

H05 adds native package-only `zypper clean` on a disposable Leap 16.0 VM with Zypper 1.14.93. Separate locally downloaded RPMs and cache retention markers block the candidate. See [Zypper cache maintenance](docs/ZYPPER-CACHE-MAINTENANCE.md). No playbookctl apply or production release.

## Version 0.31.7 — Single released scratch file

H06 adds a manual disposable Debian 12 lab candidate for exactly one explicitly released root-owned scratch file. No age-based cleanup, recursive removal, arbitrary path or producer stopping. See [Scratch maintenance](docs/SCRATCH-MAINTENANCE.md). No playbookctl apply or production release.

## Version 0.31.8 — Failed service recovery lab candidate

H14 adds a fixed, reviewed Debian 12 HTTP fixture service, one native start only for its failed exit-code state, and independent loopback HTTP response/state verification. No arbitrary service selection, restart, reset-failed, dependency repair, enablement or deployment. See [Failed service recovery](docs/FAILED-SERVICE-RECOVERY.md). No playbookctl apply or production release.

## Version 0.31.9 — Inactive service activation lab candidate

H14 separates clean inactive/dead from failed state. The same pinned HTTP fixture can be started once only with separate activation approval, explicit desired running state and no administrative hold. No enablement or restart. See [Inactive service activation](docs/INACTIVE-SERVICE-ACTIVATION.md). No playbookctl apply or production release.

## Version 0.31.10 — Deleted-open synthetic log reopen

H15 implements a fixed disposable Debian 12 fixture reload, exact deleted descriptor and replacement inode checks, stable service identity and continued writes. No deletion, truncation, restart, arbitrary signals or production log handling. See [Deleted-open log](docs/DELETED-OPEN-LOG.md). All seven maintenance candidates exist, none accepted or executable through playbookctl. Consolidate before Phase B.

## Version 0.31.11 — Phase A maintenance evidence consolidation

Seven candidates reviewed for action/skip consistency, pre/post evidence and mount identity where applicable. Package-cache apply now requires the reviewed mount_identity from check mode. No new operations, dependencies or production authorization. See [Consolidation](docs/PHASE-A-CONSOLIDATION.md).

## Version 0.31.12 — Phase A coverage and lab preparation

The existing lab_smoke.py gains an explicit optional --playbook-source-root to exercise two fixed reviewed diagnostic playbooks on the same disposable lab host after the ad-hoc baseline. No maintenance execution. See [Phase A coverage and acceptance matrix](docs/PHASE-A-ACCEPTANCE-MATRIX.md). CI is not actual lab acceptance; all seven maintenance candidates remain unaccepted.

## Version 0.31.13 — Phase A development integration candidate

The lab smoke harness checks the fixed installed executables' versions before any preview or live probe. It rejects ambiguous numeric result fields and duplicate JSON keys. No production authorization or new operation. See [Phase A integration review](docs/PHASE-A-INTEGRATION-REVIEW.md).

## Version 0.32.0 — Phase B network diagnosis

Phase A development baseline 0.31.13 was merged through PR #2, not operationally accepted. The existing routes diagnosis now collects all visible IPv4/IPv6 route tables and policy rules for both families. No route changes, new CLI or maintenance dispatch. See [Phase B network diagnosis](docs/PHASE-B-NETWORK.md).

## Version 0.32.1 — Phase B interface diagnosis

The existing interfaces playbook adds detailed link/statistics and passive ARP/IPv6 neighbor-cache evidence, including all neighbor states. No discovery, flush, link changes or health inference. Existing CLI and catalog size are unchanged. See [Phase B network diagnosis](docs/PHASE-B-NETWORK.md).

## Version 0.32.2 — Phase B local DNS diagnosis

Extend dns-local with resolver path/link evidence, the NSS hosts policy and optional systemd-resolved runtime status. Remove the implicit localhost lookup; approved active queries remain explicit dnsctl/verifyctl operations. No resolver changes or cache flush. See [Phase B network diagnosis](docs/PHASE-B-NETWORK.md).

## Version 0.32.3 — Phase B DHCP diagnosis

Extend existing dhcpctl pool/interfaces with strict SASD rendered DHCP option evidence, recorded out-of-pool/duplicate/expired/infinite lease counts and stricter JSON validation. No new CLI, playbook, DHCP packet exchange or configuration change. See [Phase B network diagnosis](docs/PHASE-B-NETWORK.md).

## Version 0.32.4 — Phase B time synchronization diagnosis

Extend existing time-sync with timesyncd runtime status and numeric Chrony tracking. Distinguish reported synchronization, provider-estimated clock error and independently verified clock accuracy. No time correction, provider selection, extra dependency or new CLI/playbook. See [Phase B network diagnosis](docs/PHASE-B-NETWORK.md).

## Version 0.32.5 — independently callable SASD AP diagnosis

New `diagnose/network/sasd-ap-status` playbook covers one concrete incident: WLAN/AP unavailable. Observe existing interfaces, PHY capabilities, radio blocks and the five SASD AP units without changing them. The 201 ad-hoc commands stay frozen. No general engine, additional CLI or runtime package installation. See [Phase B network diagnosis](docs/PHASE-B-NETWORK.md).

## Version 0.32.6 — independently callable redundant-path diagnosis

New `diagnose/network/redundant-paths` bundles fixed link and route observations with optional kernel nexthop objects. Useful for separate network paths and bonding/multipath investigations. It does not identify a proven working backup path or perform failover. See [Phase B network diagnosis](docs/PHASE-B-NETWORK.md). Parallel German Markdown translations started separately; existing English originals retained.

## Version 0.32.7 — independent bound TCP verification

Existing verifyctl tcp accepts paired --source-address and --interface for one Linux device-bound connection to an explicitly authorized literal inventory IP. No new command, playbook count, dependency or automatic failover. See [VERIFYCTL.md](docs/VERIFYCTL.md), [deutsche Fassung](docs/VERIFYCTL.de.md) and [Phase B](docs/PHASE-B-NETWORK.md).

## Version 0.32.8 — Phase B development integration candidate

Scope and remaining lab gaps documented in [Phase B integration review](docs/PHASE-B-INTEGRATION-REVIEW.md) and [deutsche Fassung](docs/PHASE-B-INTEGRATION-REVIEW.de.md). Additional IPv4/IPv6 bound TCP success/refusal regression tests; no runtime or playbook changes. No operational acceptance or automatic merge.

## Version 0.33.0 — independently callable SSH authentication diagnosis

Phase B integrated through PR #3. New `diagnose/security/ssh-authentication` collects two bounded visible current-boot journal samples, known loaded SSH units and TCP listeners. No blocking or compromise verdict. See [Phase C security](docs/PHASE-C-SECURITY.md) and [deutsche Fassung](docs/PHASE-C-SECURITY.de.md).

## Version 0.33.1 — suspicious connection diagnosis

New `diagnose/security/outgoing-connections` observes visible TCP/UDP sockets, available process associations, TCP listeners and local addresses. No active scan, direction verdict or automatic blocking. See [Phase C](docs/PHASE-C-SECURITY.md) and [deutsche Fassung](docs/PHASE-C-SECURITY.de.md).

## Version 0.33.2 — privileged account diagnosis

New `diagnose/security/privileged-accounts` reuses the exact existing local account collector and adds fixed file metadata. No effective sudo policy verdict, baseline changes or account changes. See [Phase C](docs/PHASE-C-SECURITY.md) and [deutsche Fassung](docs/PHASE-C-SECURITY.de.md).

## Version 0.33.3 — authorized SSH key diagnosis

New `diagnose/security/authorized-keys` reuses current-account key fingerprint and selected default SSH settings collectors. No key changes, automatic baseline comparison or effective authorization verdict. See [Phase C](docs/PHASE-C-SECURITY.md) and [deutsche Fassung](docs/PHASE-C-SECURITY.de.md).

## Version 0.33.4 — process and systemd autostart diagnosis

New `diagnose/security/process-autostart` observes numeric process identity, system unit-file and timer metadata and bounded executable-link suffix hints without executable paths or full arguments. No process or service changes. See [Phase C](docs/PHASE-C-SECURITY.md) and [deutsche Fassung](docs/PHASE-C-SECURITY.de.md).

## Version 0.33.5 — integrity alert diagnosis

New `diagnose/security/integrity-alert` observes existing service, timer and report metadata; a separate local `integrity_report.py` projects a previously approved private report without scanner summaries. No scanner execution, report permission changes or baseline updates. See [Phase C](docs/PHASE-C-SECURITY.md) and [deutsche Fassung](docs/PHASE-C-SECURITY.de.md).

## Version 0.33.6 — certificate and TLS diagnosis

Existing `certctl tls` accepts optional `--expect-sha256` for an independently approved leaf fingerprint in addition to mandatory chain/name verification. No trust override or new playbook. See [CERTCTL](docs/CERTCTL.md), [deutsche Fassung](docs/CERTCTL.de.md) and [Phase C](docs/PHASE-C-SECURITY.md).

## Version 0.33.7 — Phase C development integration candidate

See [Phase C integration review](docs/PHASE-C-INTEGRATION-REVIEW.md) and [deutsche Fassung](docs/PHASE-C-INTEGRATION-REVIEW.de.md). Explicit regression for denial of all seven maintenance candidates; no runtime logic changes or operational acceptance.

## Version 0.34.0 — H35 backup evidence capacity

The original scenario hitlist has been recovered. See [Phase C/D mapping](docs/PHASE-C-D-HITLIST-MAPPING.md) ([Deutsch](docs/PHASE-C-D-HITLIST-MAPPING.de.md)). Existing backupctl verify-age accepts an optional --min-available-bytes threshold; missing, stale or insufficient published capacity cannot pass. No live repository access or recovery. H35 remains subject to real lab acceptance.
