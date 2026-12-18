# Wiedergefundene Originalzuordnung — Phase C und Beginn D (0.34.0)

Planungsquelle: SASD-Ansible-Toolbox-Entwicklungshitliste.md, Version 1.0 vom 09.12.2026, Abschnitte C/D. Das Original liegt separat in der SASD-R&D-Dateisammlung. Die Zuordnung ersetzt keine Abnahme und nummeriert die Pakete nicht um. Die ursprüngliche Liste entstand vor der Projekttrennung; kontrollierte Änderungen gehören jetzt zu SCR, nicht zur Diagnose-Toolbox.

## Phase C (0.33.7 in main integriert)

| ID | Originalumfang | Toolbox-Abdeckung und offene Arbeit | Änderungsgrenze |
| --- | --- | --- | --- |
| H28 | Portscan, SSH-Brute-Force und interner Scan | SSH-Authentifizierung und Verbindungsstichproben; bestätigte Sensordaten, Richtung/NAT, erlaubte Scanner und synthetische Fälle offen | Keine automatische Sperre |
| H29 | Sicherheitsmaßnahmen verifizieren | Unabhängige TLS-/Dienst-/Verbindungsprüfungen vorhanden; Provider-Sperrstatus, Management-/Backup-Pfad und Abnahme offen | Freigabe und Orchestrierung der Wiederherstellungsverifikation in SCR |
| H30 | Zeitbegrenzte IP-Sperre und gezielte Rücknahme | Keine neue Sperrfunktion; nur lesende Firewall-Beobachtung | SCR, keine Firewall-Änderung hier |
| H31 | Benutzer-, SSH-Key- und sudo-Audit | Lokale Konten, Fingerprints, Gruppenkandidaten; effektive Rechte und unabhängiger Sollvergleich offen | Keine Konten-/Schlüsseländerung |
| H32 | Datei-, Prozess-, Integritäts- und Persistenzdiagnose | PID-/Unit-Beobachtung und begrenzte Integritätsreport-Projektion; Datei-/Paketzuordnung, Cron und Scanner-Nachweise offen | Keine Ausführung, Entfernung oder Baseline-Erneuerung |
| H33 | Beweiserhalt und minimaler Supportbericht | Einzelne begrenzte Diagnosen; Incident-Kontextbericht, Redaktion/berechtigte Ausgabe und kombinierter Platzalarm/Incident-Labortest offen | Keine destruktive Wartung oder automatische Forensik |
| H34 | TLS-Zertifikate prüfen und erneuern | Zertifikats- und TLS-Vertrauens-, Namens- und Fingerprint-Prüfung; reale Negativfälle offen | Erneuerung und kontrollierter Reload: SCR/freigegebener vorhandener Mechanismus |

Kein H-Paket ist betrieblich abgenommen. Die vorherige Phase-C-Matrix und offenen A/B-Labortests bleiben gültig.

## Phase D – Originalreihenfolge und Produktgrenze

| ID | Originalszenario | Lesende Toolbox-Arbeit / offene Abnahme |
| --- | --- | --- |
| H35 | Backup-Alter, Fehler und Zielkapazität (BK01–BK03) | backupctl status, errors, capacity, verify-age wiederverwenden. 0.34.0 ergänzt optionale aktuelle Kapazitätsanforderung; Testdatenfälle und Abnahme des echten Publishers/Ziels unterscheiden. Kein Pruning. |
| H36 | Backup-Integrität, isolierter Restore und Job-Wiederholung (BK04–BK06) | Veröffentlichte Check-/Restore-Nachweise prüfen, keine Live-Restore-Garantie; SCR/freigegebener Backup-Operator führt Restore und Retry am Wegwerfziel aus. |
| H37 | Zentrale Logs und Rückstau | Forwarding, Queue und unabhängigen Zustellnachweis prüfen; keine Queue-Löschung. |
| H38 | Monitoring-Agent und unabhängige Verifikation | Installierten Provider, Agent-Gesundheit und veraltete Messwerte prüfen; keine Installation/Steuerung. |
| H39 | Updates und Pakettransaktions-Recovery | Cache-Alter, Locks und Transaktionsstatus diagnostizieren; freigegebene Änderungen in SCR. |
| H40 | Konfiguration und Einmaljob wiederherstellen | Sollversion, Jobidentität und Nachweise prüfen; Wiederherstellung in SCR. |
| H41 | Kontrollierte Speicherwartung für Journal, Core-Dumps und Anwendungscaches | Größen und Aufbewahrung diagnostizieren; keine Löschung oder Cache-Bereinigung. |
| H42 | Vertiefte Performance-Diagnose | Begrenzte CPU-Throttling-/Steal-, Speichertrend- und Zombie-Prüfung; keine Prozessbeendigung. |
| H43 | Bekannte ressourcenintensive Jobs begrenzen oder wiederherstellen | Lesende Cgroup-/Unit-/Job-Beobachtung; Quoten/Priorität und Recovery in SCR. |
| H44 | LVM- und Thin-Pool-Diagnose | lvmctl nutzen; Daten/Metadaten und VG-Extents separat; keine Volumeänderung. |
| H45 | Btrfs-Diagnose | Nur bei bestätigtem Einsatz; kein Balance/Scrub. |
| H46 | Docker-/Podman-Zustand und Speicherverbrauch | containerctl nutzen; Socket-Rechte als privilegiert behandeln; kein Pruning. |
| H47 | Bekannten Container wiederherstellen | Gesundheit und Identität lesen; Neustart und Freigabe in SCR. |
| H48 | KVM/libvirt-Diagnose | vmctl nutzen; Gast, Steal, Snapshotkette, Netz; kein VM-Shutdown. |
| H49 | Webserver und PHP-FPM | webctl, Dienst- und HTTP-Prüfung nutzen; Konfigurations-/Backend-/Poolfehler ohne vertrauliche Inhalte unterscheiden. |
| H50 | MariaDB/PostgreSQL-Diagnose | dbctl nutzen; minimal berechtigte Abfragen zu Locks/WAL/Verbindungen; keine Query-Kills. |
| H51 | Wiederkehrende Betriebsstörungen vergleichen | Zwei vorhandene vergleichbare strukturierte Berichte vergleichen; keine Historien-/Monitoring-Engine. |

Dies ist die Arbeitsreihenfolge, keine Behauptung vollständiger Implementierung. Provider, Ziel und Berechtigungen müssen vor providerabhängiger Arbeit oder Ausführung bestätigt sein. Kein neues Framework, Scheduler, automatische Remediation oder verpflichtende SCR-Laufzeitabhängigkeit. Archivbranches bleiben unverändert.
