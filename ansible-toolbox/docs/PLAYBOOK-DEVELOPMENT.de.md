<!-- Deutsche Übersetzung von PLAYBOOK-DEVELOPMENT.md; Quellstand: 42e5907da566ca502d9fac536d777d2b68d2248a. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. Ergänzt bzw. abgeglichen für 0.33.7; historische Quellstandangabe beibehalten. -->

# Playbook-Entwicklung — 0.33.7

Der Ad-hoc-Implementierungsumfang ist bei 201 Diagnose-/Verifikationskommandos eingefroren; Laborabnahme und verbleibende Remote-Ressourcen-/Datenschutzprüfung sind weiterhin Freigabevoraussetzungen. Der Monitoringserver bleibt ein separater Aufrufer.

## Implementierungsstufen

| Stufe | Ergebnis | Freigabebedingung |
| --- | --- | --- |
| 0.28 | Erkundung registrierter Playbooks, lokale Zielvalidierung, Syntax | keine Remote-Ausführung |
| 0.29 | nativer Runner ausschließlich für Diagnosen (implementiert) | genau ein aktiver Host in sasd_targets, vertrauenswürdiger überprüfter Code, isoliertes Inventar/Config, Recap und begrenzte Nachweise, kein implizites become |
| 0.30 | optionaler exakter SSH-Pin, begrenzter Kern zur Analyse von Dienstbeziehungen, sieben geplante Wartungsplatzhalter | kein natives Apply; kein allgemeines Entscheidungsframework; Graphtransport bleibt Folgearbeit |
| 0.31 | H16 Neustarthinweise und H17 MD-RAID-Zustand | zwei feste rein lesende Playbooks; keine native Remediation, anbieterweiten Zustandsaussagen oder Geräteabfragen |
| 0.31.1 | H16/H17-Konsolidierung | feste Kontextabfragen und Störungsanleitung; keine neue CLI, kein Gerätescan |
| 0.31.2 | H04/H07/H11 | Inode-Nachweise und zwei feste Diagnose-Playbooks; keine Rotation, Prozess- oder Limitänderungen |
| 0.31.3 | H12/H13 Dienstnachweise und Verifikation | ausstehende Jobs, explizite Unit-Beziehungen, bestehendes verifyctl; keine Startentscheidungen |
| 0.31.4 | H05 Debian 12 veraltete APT-Archive | expliziter nativer Kandidat für entbehrliches Labor; kein Runner-Apply; sechs Platzhalter unverändert |
| 0.31.5 | H05 Rocky Linux 9 DNF 4.14 Pakete | separater nativer Laborkandidat; kein Runner-Apply; fünf Platzhalter unverändert |
| 0.31.6 | H05 Leap 16.0 Zypper 1.14.93 Paketcache | separater nativer Laborkandidat; kein Runner-Apply; vier Platzhalter unverändert |
| 0.31.7 | H06 eine freigegebene Scratch-Datei | manueller Kandidat für entbehrliches Debian 12; keine automatische Freigabe durch den Erzeuger, altersabhängige oder rekursive Bereinigung; drei Platzhalter unverändert |
| 0.31.8 | H14 fester ausgefallener HTTP-Testdienst | ein freigegebener Start und unabhängige Zustands-/HTTP-Prüfungen; zwei Platzhalter unverändert |
| 0.31.9 | H14 inaktiver HTTP-Testdienst | separate Absicht zum laufenden Sollzustand und keine administrative Sperre; ein Start, unabhängige Verifikation; ein Platzhalter unverändert |
| 0.31.10 | H15 fester synthetischer Log-Testdienst | exakte Deskriptor-/Inode- und Schreibverifikation; sieben Kandidaten, kein Runner-Apply |
| 0.31.11 | Prüfung der Phase-A-Wartungsnachweise | vollständige Mountbeobachtungen, überprüfte Cache-Mountidentitäten, Konsistenz von Überspringen/Aktion, Zustandsprüfung vor HTTP, native synthetische Assertion-Tests |
| 0.31.12 | Phase-A-Abdeckung und Laborvorbereitung | Zuordnung H01–H17 gegen archivierte Liste; nur G-Gruppen; optionaler Diagnose-Runner-Smoke-Test, keine Zielabnahme |
| 0.31.13 | Phase-A-Integrationskandidat | Umfangsvergleich, Versionsvorprüfung vor Smoke-Test, explizite Review-Checkliste |
| 0.32.0 | Phase-B-Routing-/Policy-Diagnose | bestehendes routes-Playbook erweitern; keine Netzwerkänderungen, Phase-A-Abnahme offen halten |
| 0.32.1 | Phase-B-Link- und Nachbarschaftsnachweise | bestehendes interfaces-Playbook erweitern; nur passiver Cache, keine Linkänderungen oder Erreichbarkeitsableitung |
| 0.32.2 | Phase-B-lokale DNS-Konfiguration und NSS-Nachweise | bestehendes dns-local erweitern; explizite aktive Abfragen verbleiben in dnsctl und verifyctl |
| 0.32.3 | Phase-B-konfigurierte DHCP-Optionen und Lease-Anomalien | bestehendes dhcpctl pool/interfaces erweitern, kein aktiver Lease-Austausch oder neues Kommando |
| 0.32.4 | Phase-B-Zeitsynchronisationsnachweise | bestehendes time-sync mit timesyncd-Status und numerischem Chrony-Tracking erweitern; keine Uhränderungen |
| 0.32.5 | Phase-B-SASD-AP-Störung | neues einzeln aufrufbares Diagnose-Playbook für WLAN-PHY, rfkill und feste AP-Dienstkette; keine Netzwerkänderungen |
| 0.32.6 | Phase-B-Störung redundanter Pfade | eine unabhängige Momentaufnahme von Link, Routing und optionalen Nexthop-Objekten; keine Pfadumschaltung oder Redundanzbewertung |
| 0.32.7 | Phase B gebundene TCP-Verifikation | bestehendes verifyctl tcp mit gepaarten Quell-/Geräteargumenten und unabhängigen Nachweisen; keine Ausweichverbindung, kein Failover oder neues Kommando |
| 0.32.8 | Phase-B-Integrationskandidat | zweisprachige Störungs-/Abnahmematrix und native Loopback-Regressionen; keine Laufzeitänderungen |
| 0.33.0 | Phase C auffällige SSH-Authentifizierung | eigenständiges Diagnose-Playbook für sichtbare Authentifizierungsstichproben, Dienst-Units und TCP-Listener; keine Sperren |
| 0.33.1 | Phase C auffällige Netzwerkverbindungen | eigenständige passive Socket- und lokale Adressnachweise; kein Richtungs- oder Kompromittierungsurteil |
| 0.33.2 | Phase C unerwartete privilegierte Konten | exakt vorhandene Kontenabfrage wiederverwenden; ergänzende Dateimetadaten; kein Urteil zur wirksamen Richtlinie |
| 0.33.3 | Phase C unbekannte autorisierte SSH-Schlüssel | vorhandene Fingerabdruckabfrage des aktuellen Kontos und ausgewählte Standard-Daemon-Einstellungen; kein Urteil zur wirksamen Autorisierung |
| 0.33.4 | Phase C verdächtige Prozesse und Autostart | numerische Prozessidentität, System-Unit-Dateien/Timer und begrenzte Exe-Link-Hinweise; keine Prozess- oder Dienständerung |
| 0.33.5 | Phase C Integritätswarnungen | passive Dienst-/Timer-/Berichtsmetadaten und separate private lokale Berichtsprojektion; keine Scanner oder Baseline-Änderungen |
| 0.33.6 | Phase C Zertifikatsfehler | certctl tls mit optionalem explizitem Soll-SHA-256 des Endzertifikats wiederverwenden; verpflichtende Vertrauens-/Namensprüfung unverändert |
| 0.33.7 | Phase-C-Integrationskandidat | zweisprachige Abnahmematrix und expliziter Regressionstest zur Verweigerung aller sieben Wartungskandidaten; keine Laufzeitänderungen |
| als Nächstes | Phase-C-Entwicklungsmerge prüfen | explizite Entscheidung nach CI- und Diff-Prüfung; danach Phase D Backup-/Speicherstörungen |
| später | Phase B–D | Netzwerk, Sicherheit, Backup-/Speicher-/Anwendungswiederherstellung, Konsolengrenzen |
| bedingt | Phase E–F | anbieterspezifische und risikoreiche/manuelle Fälle; nicht automatisch ausführbar |

Der Diagnoserunner ist darauf ausgelegt, bei fehlendem/mehrdeutigem Recap, null Hosts, unerwartetem Host, übersprungener Pflichtvorprüfung, Timeout, Ausgabelimit und widersprüchlichem Status sicher abzubrechen. Check-Modus ist weder Berechtigung noch Sandbox.
Keine beliebige Shell, Durchleitung von Extra-Vars, vom Aufrufer vorgegebene Playbook-Pfade, beliebiges become, automatische Wiederholung oder zustandsbasierte Richtlinien-Engine.
Das bestehende strikte Inventar speichert keine Wartungs-Opt-ins:
Separate explizite administrative Freigabe und überprüfte operationsspezifische Rechte verlangen; Inventar nicht um nicht vertrauenswürdige Opt-ins erweitern.
Keine Remote-Netzwerk-/Firewalländerungen auf inf01; Regeln für die lokale Konsole bleiben bestehen.

## Anfängliche Phase-A-Zuordnung (Planung, keine Abnahme)

Die ursprüngliche Hitliste mit 74 Paketen / 163 Szenarien ist die Planungsreferenz.
Diese anfängliche Zuordnung wurde aus dem bestehenden Repository und früherer Planung rekonstruiert; vor Kennzeichnung eines Pakets als abgenommen mit der vollständigen ursprünglichen Hitliste abgleichen. Bestehende Kommandos wiederverwenden, anstatt vollständige Diagnoseimplementierungen in Wiederherstellungslogik zu kopieren.

| Paket | Bestehende Diagnosegrundbausteine | Nächste Entscheidung/Arbeit |
| --- | --- | --- |
| H01 Erreichbarkeit | hostctl dns/tcp/ssh-check/ping | Transportnachweise; keine blinde Wiederholung |
| H02 Datenträger/Root/Inodes | diskctl usage/inodes/top; diagnose/filesystem/disk-usage | Dateisystem gegenüber Inodes gegenüber Mount unterscheiden |
| H03 gelöschte offene Dateien | diskctl open-deleted; diagnose/filesystem/deleted-open-files | bekannten Dienst identifizieren, Beweismittel erhalten |
| H04 temporäre Verzeichnisse | diskctl tmp-usage; diagnose/filesystem/tmp-usage | vorgesehenen Scratch-Bereich ohne unsicheres Durchlaufen messen |
| H05 Paketcaches | pkgctl cache-size; maintain/filesystem/apt-cache-cleanup | Debian-12-autoclean-, Rocky-9-DNF-Paket- und Leap-16.0-Zypper-clean-Laborkandidaten; Abnahme offen |
| H06 Scratch-Bereinigung | maintain/filesystem/tmp-scratch-cleanup | eine explizit freigegebene root-eigene Datei, überprüfte Identität und ruhender Erzeuger; niemals allgemeines /tmp |
| H07 Journal/logrotate | logctl journal-usage/rotation-status; diagnose/logging/rotation-status | zuerst diagnostizieren; Aufbewahrungsänderungen erfordern Freigabe |
| H08 rein lesend/I/O | diskctl readonly; hwctl; Kernel-Logs | Beweismittel erhalten, zur manuellen Wiederherstellung eskalieren |
| H09 CPU-/I/O-Last | cpuctl sample/load/pressure/io-pressure; diagnose/cpu/load | Pressure und Last vergleichen, keine beliebige Prozessbeendigung |
| H10 Speicher/OOM/Cgroup | memctl usage/pressure/oom; cgroupctl memory/oom/limits | begrenzte Wiederherstellung eines bekannten Dienstes, keine globalen Swap-Änderungen |
| H11 Prozesslimits | procctl list/threads/limits; diagnose/system/process-limits | Task-Anzahlen und Limits unterscheiden |
| H12 systemd | svcctl failed/timers/status/dependencies; diagnose/services/failed-units | exakten freigegebenen Dienst bestätigen |
| H13 unabhängige Verifikation | verifyctl service/tcp/http/https/dns/database/filesystem/certificate | explizite erwartete Bedingung; keine allgemeine Zustandsaussage |
| H14 Unit-Änderungen | svcctl status/verify | feste Debian-12-Kandidaten für ausgefallenen und inaktiven Testdienst, separate Freigabe; allgemeine Dienstwiederherstellung nicht aktiviert; SSH/Netzwerk/Kerninfrastruktur ausschließen |
| H15 Log-Wiederöffnung | diskctl open-deleted; svcctl | fester synthetischer Testdienst-Reload und Deskriptor-/Schreibprüfungen; tatsächliche dienstspezifische Wiederöffnung bleibt Folgearbeit |
| H16 Paket-/Neustartzustand | pkgctl manager/broken/updates; hostctl uptime; diagnose/packages/reboot-hints | keine automatischen Upgrades oder Neustarts |
| H17 Speicherzustand | diskctl health/nvme; raidctl status; diagnose/hardware/raid-status | Alarm/manueller Hardwareeingriff; keine Laufwerksreparatur |

Ein möglicher erster Ende-zu-Ende-Wartungsabnahmekandidat: Debian-APT-Downloadcache-Bereinigung auf einer entbehrlichen VM, nicht in Produktion. Vor Aktivierung von Apply das tatsächlich betroffene Dateisystem, bekannte Cache-Eigentümerschaft und Umfang, Vorbedingung und explizite Freigabe, keine Paketentfernung, native Sperren, Nachmessung und unabhängige verifyctl-Dateisystembedingung bestätigen.
Fehler oder unzureichend zurückgewonnene Bytes müssen unterscheidbar bleiben.
Anschließend dedizierte Scratch-Richtlinie und danach einzeln freigegebene Dienstwiederherstellung. Physische Laborergebnisse müssen separat dokumentiert werden.

Der 0.29-Runner fixiert überprüfte Diagnose-Bytes und validiert die erwartete Vier-Task-Struktur, Nachweise pro Abfrage und nativen Recap. Wartung ist weiterhin deaktiviert. Native lokale Integration ist durch CI abgedeckt; tatsächliches SSH und Zielressourcen-/Datenschutzabnahme bleiben offen.

## Nächste nützliche Diagnosearbeiten (in 0.30 nicht implementiert)

Zuerst H16-Paket-/Neustart- und H17-Speicherzustandslücken prüfen; exakte Zuordnung gegen die ursprüngliche Hitliste verifizieren. Danach Phase B Netzwerk/Infrastruktur. Bestehendes diskctl open-deleted, pkgctl cache-size, svcctl status/dependencies und verifyctl vor Hinzufügen neuer CLI-Kommandos wiederverwenden. Konkrete nützliche Erweiterungen: begrenzte Beobachtung belegter Paketcache-Bytes und Mounts, ausgewählte Anbieterkonfiguration und Sperrhinweise (keine Sperrübernahme); Inode-Deduplizierung gelöschter offener Dateien und Sichtbarkeitsgrenzen (kein Signal); zusätzliche exakte Diensteigenschaften und ausgewählte Beziehungsgraphen (keine Startentscheidungen); wiederholte unabhängige Funktionsbeobachtungen (keine kontinuierliche Verfügbarkeit). Rein lesend halten und nur verwenden, wenn ein Playbook sie benötigt. Für Scratch niemals ausschließlich altersabhängige Entfernung aktivieren; bekannte entbehrliche Daten, Erzeuger-Lebenszyklus und überprüfte Nebenläufigkeit verlangen oder die Aktion manuell belassen.

## 0.31 Phase-A-Ergänzungen — Implementierung, keine Zielabnahme

- `diagnose/packages/reboot-hints`: laufender Kernel und feste Markernamen/-typen unmittelbar unter `/run`. GNU find durchläuft keine darunterliegenden Ebenen und liest keine Markerinhalte. Die Markerkonvention ist Debian-/Ubuntu-spezifisch und kann selbst bei erforderlichem Neustart fehlen. Leere Ausgabe bedeutet ausschließlich, dass durch diese Abfrage kein passender Eintrag beobachtet wurde; keine Neustartentscheidung oder Paketaktualisierung. Erfordert GNU timeout/find, uname und Zugriff auf `/run`.
- `diagnose/hardware/raid-status`: liest `/proc/mdstat` und optional ausgewählte `lsblk`-Topologiefelder. Lesbarer MD-Proc-Status erforderlich; nicht verfügbarer Status führt zum Fehler, kein Nachweis fehlender Arrays. Keine SMART-/NVMe-Abfragen, Anforderung zum Aufwecken von Datenträgern, Rebuild, Reparatur oder Gerätemutation. Der Zustand physischer RAID-Controller wird nicht abgedeckt; bei Bedarf separate bestehende Werkzeuge nutzen.

Beide verwenden den bestehenden Vier-Task-Ein-Ziel-Runner, feste argv, 20 s Abfrage-Timeouts, keine impliziten Rechte und gewöhnliche Controller-Nachweisgrenzen. Fehlende optionale Abfragen ergeben Teilergebnisse. Erfolgreiche Diagnose bedeutet, dass die ausgewählten Abfragen abgeschlossen wurden, nicht Gesundheit oder Neustartfreigabe. Tatsächliches SSH und Tests auf entbehrlichem Bookworm bleiben offen. Kein ursprüngliches Hitlistenpaket wird als abgenommen gekennzeichnet.

## 0.31.1 H16/H17-Konsolidierung

Siehe [Phase-A-Paket- und Speicherdiagnosen](PHASE-A-PACKAGE-STORAGE.md) für Beobachtungsreihenfolge, explizite Geräteauswahl, Nachweisgrenzen und Labortestmatrix. Bestehendes pkgctl, hostctl, diskctl und raidctl wiederverwenden; die beiden überprüften Playbooks behalten ihre IDs und Vier-Task-Struktur. Neue Abfragen bleiben begrenzt und rein lesend; keine allgemeine Geräteauswahl oder automatische Aktion. Kein H-Paket ist formal abgenommen.

## 0.31.2 Temporäre Kapazität, Logrotation und Ressourcengrenzen

Siehe [Phase-A-Kapazität und Rotation](PHASE-A-CAPACITY-ROTATION.md) für genaue Beobachtungen und Abnahmegrenzen. H03/H08 verwenden weiterhin bestehende lsof-, Mount- und Kerneldiagnosen; H12/H13 bleiben Folgearbeiten. Kein H-Paket ist formal abgenommen. Keine neue Ad-hoc-CLI oder Laufzeitabhängigkeit.

## 0.31.3 Dienstdiagnosen und Verifikation

Siehe [Phase-A-Dienstnachweise](PHASE-A-SERVICE-VERIFICATION.md). Ausstehende Jobs sind optionale Nachweise; exakter Dienststatus erhält ausgewählte Beziehungs- und Bedingungseigenschaften, ohne eine Grundursache abzuleiten. Bestehende Verifikationskommandos bleiben unabhängig und unterscheiden Zustands- von Protokollnachweisen. Keine automatische Abhängigkeitstraversierung, Dienstaktion oder allgemeiner Graphtransport. H03/H08 bleiben mit bekannten Lücken durch bestehende Diagnosen abgedeckt; keine formale Abnahme. Nächster Schwerpunkt: operationsspezifische APT-Cache-Bereinigung, keine allgemeine Orchestrierung.

## 0.31.4 erster H05-Wartungskandidat

[APT-Cache-Wartung](APT-CACHE-MAINTENANCE.md) dokumentiert den bewusst eng begrenzten nativen autoclean-Kandidaten, explizite Laborfreigabe, Pfad-/Mountprüfungen, native Sperren, Check-Modus-Beobachtung und unabhängige Kapazitätsbedingung. Der reine Diagnoserunner bleibt unverändert; kein allgemeines Apply, keine Richtlinien-Engine, automatische Wiederholung oder privilegierte Hilfsprogramme. H05 bleibt nicht abgenommen; sechs weitere Platzhalter verweigern weiterhin sicher die Ausführung.

## 0.31.5 H05 DNF

[DNF-Cache-Wartung](DNF-CACHE-MAINTENANCE.md) verwendet natives clean ausschließlich für Pakete, nicht die APT-Semantik veralteter Archive. Kein neuer Runner oder Abnahmeanspruch.

## 0.31.6 H05 Zypper

[Zypper-Cache-Wartung](ZYPPER-CACHE-MAINTENANCE.md) dokumentiert den ausschließlich paketbezogenen Standard, Schutz des zusätzlichen Downloadbereichs, Aufbewahrungsmarker, native Operation und unabhängige Kapazitätsnachweise. Alle drei H05-Anbieterkandidaten bleiben nicht abgenommen; H06 ist als Nächstes vorgesehen. Kein allgemeiner Wartungsrunner.

## 0.31.7 H06

[Scratch-Wartung](SCRATCH-MAINTENANCE.md) dokumentiert die Freigabe einer exakten Datei und Identitätsprüfung, beobachtete offene Referenzen und unabhängige Kapazitätsnachweise. Keine Erzeugerintegration vorhanden; ohne verifizierten Lebenszyklus und Ruhezustand die Entfernung manuell belassen. Kein allgemeiner Runner oder Abnahmeanspruch.

## 0.31.8 H14 ausgefallener Dienst

[Wiederherstellung ausgefallener Dienste](FAILED-SERVICE-RECOVERY.md) implementiert einen einzelnen festen Testdienststart mit exakt überprüften Bytes, Manager-/Jobprüfungen und unabhängigen HTTP-Nachweisen. Dies stellt noch keine beliebigen Produktionsdienste wieder her. Keine allgemeine Entscheidungs-, Abhängigkeits- oder privilegierte Hilfsprogramm-Engine. Zwei Platzhalter verbleiben, tatsächliche Laborabnahme offen.

## 0.31.9 H14 inaktiver Dienst

[Aktivierung inaktiver Dienste](INACTIVE-SERVICE-ACTIVATION.md) verwendet dieselben Testdienst-Bytes wieder, verlangt aber separate Freigabe, gewünschten laufenden Zustand und explizite Abwesenheit einer administrativen Sperre. Fehlgeschlagene Zustände zurückweisen, anstatt sie implizit wiederherzustellen. Native Tests der Zustandsvoraussetzungen verwenden synthetische Beobachtungen ohne systemd-Änderungen. Allgemeine Dienstaktivierung und Laborabnahme bleiben offen. H15 ist als Nächstes vorgesehen.

## 0.31.10 H15 gelöschtes offenes Log

[Gelöschtes offenes Log](DELETED-OPEN-LOG.md) behandelt einen festen synthetischen Test-Writer, nativen Reload, dieselbe Invocation, exakten Deskriptorwechsel und beobachtete fortgesetzte Schreibvorgänge. Keine tatsächliche Beweismittellöschung, kein generisches Signal oder Produktionssupport. Alle sieben Kandidaten vorhanden; keiner im Labor abgenommen. Als Nächstes Sicherheit, Abdeckung und praktische Tests konsolidieren, kein neues Framework.

## Umfangskontrollpunkt 0.32.5

Das Produkt ist eine Sammlung einzeln aufrufbarer Ansible-Playbooks und kleiner Diagnose-/Verifikationsskripte. Bestehende Grundbausteine dürfen für einen tatsächlichen Störungsfall korrigiert werden, aber neue Arbeiten sollten eine konkrete separat aufrufbare Operation liefern, anstatt CLI oder Runner unbegrenzt zu erweitern. Keine Richtlinien-/Zeitplanungsschicht oder Abhängigkeit von SCR einführen. Netzwerkänderungen ausschließlich an der Konsole belassen. Nachgewiesene Störungsabdeckung zählen, nicht CLI- oder Dateianzahl.
Siehe PHASE-B-NETWORK.md für die dedizierte AP-Diagnose und verbleibende Lücken.
