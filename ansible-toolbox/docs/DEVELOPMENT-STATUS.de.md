<!-- Deutsche Übersetzung von DEVELOPMENT-STATUS.md; Quellstand: 42e5907da566ca502d9fac536d777d2b68d2248a. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. Ergänzt bzw. abgeglichen für 0.34.0; historische Quellstandangabe beibehalten. -->

# Entwicklungsstand — 0.33.7

Dies ist eine Momentaufnahme der Implementierung, keine Abnahme. Die ursprüngliche Grundlagen-Hitliste G01–G36 und die Szenario-Arbeitspakete H01–H74 bleiben die Planungsreferenz; eine CLI-Operation nicht als abgeschlossenes H-Paket zählen.

## Beobachteter Repository-Ausgangsstand

0.28.0: Alle sechs CI-Läufe waren erfolgreich. 0.29.0 implementiert einen nativen Playbook-Runner ausschließlich für Diagnosen.
26 primäre Administrations-CLIs einschließlich inventory, sasdctl und playbookctl; 201 einzelne Diagnose-Kommandonamen einschließlich wiederverwendeter Implementierungen; Aliase und das lokale Hilfsprogramm für Backup-Nachweise sind ausgenommen. Bestehender Katalog: 43 Einträge (36 Diagnosen mit Status implemented-unverified, sieben APT-/DNF-/Zypper-/Scratch-/Dienstwiederherstellungs-/Dienstaktivierungs-/Log-Wiederöffnungs-Laborkandidaten mit Status implemented-unverified). Daraus folgt weder eine Produktionsbereitstellung noch physische Laborabnahme. Die ursprünglichen vollständigen Hitlisten-Dokumente wurden separat bereitgestellt und in diesem Branch nicht gefunden.

## Grundlagenarbeit (36 Pakete)

| IDs | Implementierungsabdeckung | Verbleibende Abnahme/Arbeit |
| --- | --- | --- |
| G01–G10 | Inventarkern, doctor, Profile, CRUD, Gruppen, Wiederherstellung/Export vorhanden | exakte Zuordnung, vollständige Dry-Run-Semantik, CLI-Zielauflösung, Prüfung von Geltungsbereichen/Metadaten und Sicherheit |
| G11–G18 | lokale Erreichbarkeit, SSH-/Ansible-Abfragen, Fakten, gemeinsamer Executor, CI-/Installationstests vorhanden | unabhängige Aufnahme von Hostschlüsseln, Fähigkeiten/Außerbetriebnahme, detaillierte Katalogmetadaten, Ausgabelimits, Dry-Run, reales SSH-Labor |
| G19–G29 | umfangreiche rein lesende Abfragen vorhanden | Lücken bei Einzelmessgrößen, Anbieter-/Versionsbehandlung, tatsächlichen temporären Verzeichnisgrößen, Distributionstests |
| G30–G32 | drei native Paketcache-, ein Scratch-, zwei Dienst- und ein synthetischer Log-Wiederöffnungs-Laborkandidat | freigegebene Units, Anbieterabnahme, Sicherheit/Verifikation, Scratch-Abnahme |
| G33–G36 | teilweise Dienst-/TLS-Prüfungen und Dokumentation | Funktionsprüfungen, begrenzte Berichte/Vergleich, katalogbeschränkter Playbook-Runner, Freigabe/Abnahme |

Kein Paket ist allein deshalb formal abgenommen, weil CI erfolgreich ist. Unmittelbar verbleibender Ad-hoc-Umfang: reale Installation/SSH-Labor, Prüfung spezialisierter Hilfsprogramme und Ende-zu-Ende-Ressourcen-/Datenschutzprüfung. Lokaler Dry-Run und gemeinsames Ergebnisschema sind implementiert; der geplante Diagnose-Funktionsumfang ist eingefroren. RAID/LVM und Ressourcen-/Cgroup-Abdeckung sind nun ausdrückliche Benutzerprioritäten. Btrfs und weitere Spezialanbieter bleiben optional; keine Dateisystemkonvertierung oder Cgroup-Konfiguration. Anschließend Ad-hoc-Erweiterung einfrieren und zu kontrollierten Playbooks übergehen, nicht zu einer weiteren unbegrenzt wachsenden Sammlung.

## Störungsarbeit (74 ursprüngliche H-Pakete)

| Phase | IDs | Pakete | Umfang |
| --- | --- | ---: | --- |
| A | H01–H17 | 17 | häufige Störungen und sichere grundlegende Wartung |
| B | H18–H27 | 10 | Netzwerk, DNS/DHCP, Zeit, Pi |
| C | H28–H34 | 7 | Sicherheitsdiagnose und kontrollierte Reaktion |
| D | H35–H51 | 17 | Backup/Logging, Updates, Speicher, VM, Web/Datenbank |
| E | H52–H69 | 18 | bedingte fortgeschrittene/anbieterspezifische Szenarien |
| F | H70–H74 | 5 | risikoreiche/manuelle Wiederherstellung |

A–D = 51 priorisierte Pakete; E–F = 23 bedingte/manuelle Pakete.
43 Katalogeinträge bedeuten keinen Abschlussgrad von 43/74: Ein Paket kann mehrere Abfragen kombinieren, ein Playbook mehrere Szenarien abdecken, und manche Arbeiten erfolgen nur controllerseitig oder manuell. Bestehende Playbooks und neue Grundbausteine vor dem Hinzufügen neuer Dateien den H-Abnahmekriterien zuordnen. Der ursprüngliche Katalog hat 55 anfängliche Szenarien; die größere Forschungs-Hitliste hat 163 Szenario-IDs (122 A–D, 41 E–F), nicht 163 verpflichtende Playbooks.

## Freigabevoraussetzungen

- Den kleinen rein lesenden Anwendungsumfang abschließen und unabhängige Funktionsprüfungen verifizieren; kein Scheduler oder Monitoring-Entscheidungsframework.
- Kommando-IDs, Pflichtargumente, Voraussetzungen, Berechtigungsannahmen, Ausführungsperspektive, Nebenwirkungen und Ergebnisvertrag katalogisieren.
- Controller-Pipe-Limits, Callback-Datenschutz und gemeinsame Ergebnismetadaten in 0.26.0 implementiert; verbleibende Ende-zu-Ende-Ausgabegrenzen, Prüfung spezialisierter Hilfsprogramme und Zielvertrauen sind Freigabevoraussetzungen. Lokaler Dry-Run in 0.27.0 eingeführt; anbieterspezifische Laufzeitbeschränkungen bleiben bestehen.
- Reale SSH-Tests zunächst auf entbehrlichem Debian 12 ausführen, anschließend Debian 13, Rocky und openSUSE; ARM-/Pi-spezifische Prüfungen auf tatsächlich unterstützter Hardware. Kein Produktionszugriff und keine Produktionsbereitstellung während der Entwicklung.
- Ausschließlich registrierte Playbooks, explizite Änderungsberechtigung, begrenzte Rechte und unabhängige Nachprüfungen verwenden; Beweismittel und Regeln zur Wiederherstellung an der Konsole erhalten. Kein automatischer Merge oder Produktionsrollout.

Der Monitoringserver bleibt ein separates Projekt. Aus Kommandoanzahlen lässt sich kein objektiver Prozentsatz des Gesamtaufwands messen. Die Diagnoseimplementierung ist weit fortgeschritten; Störungsbehandlung und praktische Abnahme bleiben umfangreich.

## Aktualisierte Abschlussreihenfolge für Ad-hoc-Arbeiten (vom Benutzer freigegebener Umfang)

| Block | Umfang |
| --- | --- |
| 0.20 | Datenbankanbieter, Dienst, lokales TCP, native Bereitschaftsprüfung, Logs (implementiert; CI bestanden) |
| 0.21 | RAID: /proc/mdstat und ausgewählte sysfs-Arrayzustände, Mitglieder und Rebuild-Zähler (implementiert; CI bestanden); kein Zusammensetzen oder Reparieren |
| 0.22 | LVM: PV-/VG-/LV-Größen, freier Speicher und Thin-Pool-Auslastung, feste Berichtskommandos, keine Aktivierung oder Größenänderung (implementiert; CI bestanden) |
| 0.23 | Cgroup v2 und Ein-Sekunden-Hoststichprobe (implementiert; CI bestanden); keine Limitänderungen |
| 0.24 | explizite TCP-/HTTP-/HTTPS-/DNS-/Dienst-/Datenbank-/Dateisystem-/Zertifikatsverifikation (implementiert; CI bestanden) |
| 0.25 | lokaler aus CLI abgeleiteter Katalog und Erkundung (implementiert; CI bestanden) |
| 0.26 | begrenzte lokale Erfassung, Callback-Datenschutz, Ergebnismetadaten und Minimierung von Mountdaten (implementiert; CI bestanden) |
| 0.27 | lokale Vorschauen, gemeinsames Ergebnisrahmenschema, Benutzerhandbuch sowie Vorbereitung von Labor-Smoke-Tests/Abnahme (implementiert; CI bestanden) |
| 0.28 | Erkundung registrierter Playbooks, lokale Zielvalidierung und native Syntax; Phase-A-Zuordnung (implementiert; CI bestanden) |
| 0.29 | 24 per Hash fixierte Diagnose-Playbooks, isolierter nativer Runner und Recap-Validierung (implementiert; CI ausstehend) |
| 0.30 | optionaler exakter SSH-Pin für überprüfte Diagnoseläufe, begrenzte reine Dienstgraphenanalyse, sieben sicher verweigernde geplante Wartungsplatzhalter; kein natives Apply (sechs CI-Workflows bestanden) |
| 0.31 | H16 Neustarthinweise und H17 Linux-MD-RAID-Zustand: zwei neue registrierte per Hash fixierte Diagnose-Playbooks (drei Push-CI-Workflows bestanden); keine Mutation oder neue CLI |
| 0.31.1 | H16 OS- und Kernelmodulverzeichnis-Kontext, H17 Blocktransport-/Rotationshinweise, explizite Wiederverwendung von SMART-/NVMe- und Paketgrundbausteinen; drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.31.2 | H04 Inode-Nachweise temporärer Pfade; H07 logrotate-Timer-/Dienstzustand und H11 systemweite Dateihandle-/Thread-/PID-Limits; zwei neue rein lesende Playbooks; drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.31.3 | H12 ausstehende systemd-Jobs und exakte Dienstbeziehungs-/Bedingungsnachweise; H13 unabhängige Dienst-/Protokollverifikationstests und Anleitung; drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.31.4 | H05 nativer Debian-12-autoclean-Laborkandidat, expliziter Mount/Schwellwert und Vor-/Nachnachweise; kein Runner-Apply; drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.31.5 | H05 Rocky-9-DNF-Laborkandidat zur ausschließlichen Paketcachebereinigung; Kapazitätsnachweise; drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.31.6 | H05 Leap-16.0-Zypper-Laborkandidat zur ausschließlichen Paketcachebereinigung; separate RPM- und Aufbewahrungsschutzprüfung; drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.31.7 | H06 einzelne explizit freigegebene Scratch-Datei, Identitäts-/Mount- und Kapazitätsprüfungen; drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.31.8 | H14 fest vorgegebener ausgefallener HTTP-Testdienst, ein Start und unabhängige Funktions-/Zustandsprüfungen; drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.31.9 | H14 separate Aktivierung eines inaktiven Testdienstes, expliziter Sollzustand und keine administrative Sperre; drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.31.10 | H15 fest vorgegebener synthetischer Log-Reload und unabhängige Deskriptor-/Schreibprüfungen; alle sieben Kandidaten implemented-unverified; drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.31.11 | Konsolidierung der Wartungsnachweise: überprüfte Mountidentitäten, Konsistenz zwischen Aktion/Überspringen und synthetische Assertions-Regressionsmatrix; drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.31.12 | Abgleich der Phase-A-Abdeckung und optionaler nativer Diagnose-Smoke-Test; keine Wartungsausführung; drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.31.13 | abschließende Prüfung des Kandidatenumfangs, Vorprüfung installierter Versionen und strengere Smoke-Test-Nachweise; drei Push-CI-Workflows bestanden; über PR #2 als Entwicklungsbasis gemergt; Labor ausstehend |
| 0.32.0 | Phase-B-Routing-/Policy-Nachweise, bestehendes Playbook erweitert; drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.32.1 | Phase-B-detaillierte Link- und Nachbarschaftscache-Beobachtungen; drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.32.2 | Phase-B-lokale DNS-Resolver- und NSS-Beobachtungen; drei lokale Abfragen erfolgreich, resolvectl nicht verfügbar; drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.32.3 | Phase-B-Validierung generierter DHCP-Optionen und aufgezeichneter Lease-Anomalien; drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.32.4 | Phase-B-Zeitdienstanbieter-Details; lokales date erfolgreich, timedated nicht verfügbar, chronyc fehlt; drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.32.5 | unabhängiges SASD-AP-Zustands-Playbook, vier feste rein lesende Abfragen; drei Push-CI-Workflows bestanden; Hardwarelabor ausstehend |
| 0.32.6 | unabhängiges Redundanzpfad-Diagnose-Playbook; vier native lokale Kommandos lieferten 0 als Returncode; drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.32.7 | optionale quell-/gerätegebundene TCP-Verifikation in bestehendem verifyctl tcp; lokale Loopback-Abfrage als root und Nicht-root erfolgreich, fehlendes Gerät verweigert; drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.32.8 | Phase-B-Integrationskandidat; lokaler gebundener IPv4-/IPv6-Erfolg und Verbindungsverweigerung mit übereinstimmendem Hilfsprogramm-Blob geprüft; Regressionstests und zweisprachige Abnahmematrix; jeweils drei Push-/PR-Prüfungen bestanden, über PR #3 gemergt; Labor ausstehend |
| 0.33.0 | unabhängiges SSH-Authentifizierungs-Playbook, begrenzte sichtbare Logstichproben und Dienst-/Socket-Nachweise; drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.33.1 | eigenständiges Playbook für auffällige Verbindungen mit vier passiven nativen Abfragen; alle vier lokalen Kommandos lieferten 0; drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.33.2 | eigenständige Diagnose privilegierter Konten mit exakt vorhandener Kontenabfrage und festen Dateimetadatenabfragen; drei native lokale Kommandos lieferten 0 als root und nobody; drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.33.3 | eigenständige SSH-Schlüsseldiagnose des aktuellen Kontos; exakt vorhandene Abfragen, sechs lokale synthetische Schlüsseldateifälle bestanden, drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.33.4 | eigenständige Prozess-/Autostart-Diagnose; lokale Prozess-, Unit-Datei- und Exe-Link-Abfragen erfolgreich, Timer-Manager nicht verfügbar; synthetischer Projektionstest bestanden; drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.33.5 | Integritätswarnungsdiagnose und separate begrenzte lokale Berichtsprojektion; synthetische lokale Berichtstests bestanden; alle drei nativen Zielabfragen im Container nicht verfügbar; drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.33.6 | Zertifikatsstörungsdiagnose durch Erweiterung von certctl tls um optionalen freigegebenen Endzertifikat-Fingerabdruck und strikte Ergebnisvalidierung; Regressionstests ergänzt, drei Push-CI-Workflows bestanden; Labor ausstehend |
| 0.33.7 | Phase-C-Integrationskandidat; zweisprachige Störungs- und Sicherheitsprüfung, expliziter Regressionstest zur Ausführungsverweigerung aller sieben Wartungskandidaten; CI und Labor ausstehend |
| als Nächstes | Phase-C-Entwicklungsmerge prüfen, danach Phase D Backup- und Speicherstörungen; verbleibende Ressourcen-/Datenschutzarbeit und Abnahme auf entbehrlichem Bookworm parallel fortsetzen; keine allgemeine Engine oder Produktionsfreigabe |
| zurückgestellt | Btrfs-spezifische Dateisystem-/Subvolume-/Scrub-Berichte bei Bedarf realer Hosts; keine Migrationsvoraussetzung |

Release-Versionen nach 0.20 sind vorläufig. Ad-hoc-Umfang nach diesen Blöcken nicht weiter ausbauen; als Nächstes registrierte Wartungs-/Wiederherstellungs-Playbooks implementieren. Vollständige SQL-Diagnosen bleiben von einer separaten Zugangsdatenrichtlinie abhängig.

## 0.34.0 – wiedergefundene Hitliste und H35-Inkrement

Phase C 0.33.7 (PR #4) wurde nach erfolgreichem Abschluss aller drei PR-CI
integriert. Die Original-Hitliste Version 1.0 (09.12.2026) liegt wieder vor;
siehe [Phase-C/D-Zuordnung](PHASE-C-D-HITLIST-MAPPING.de.md). Ältere Dokumente
bleiben historische Momentaufnahmen. H35 ergänzt eine optionale aktuelle
Kapazitätsbedingung in backupctl verify-age, ohne neue Kommando-ID oder
Playbook. H35 erst nach Prüfung des echten Publishers/Ziels und der Messung
abnehmen. H36 folgt; Wiederherstellung gehört zu SCR/freigegebenem Operator.
