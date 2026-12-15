# Phase B — Prüfung der Entwicklungsintegration (0.32.8)

Entwicklungskandidat, keine betriebliche Abnahme oder Produktionsfreigabe.
Die zehn exakten ursprünglichen H18–H27-Titel und die Hitliste auf
Szenarioebene sind im aktiven Branch nicht verfügbar. Diese Matrix benennt
konkrete Störungen, ohne eine Zuordnung zu diesen IDs zu erfinden.
Die ursprünglichen Abnahmelücken der Phase A bleiben offen.

## Verglichener Ausgangsstand

GitHub-Vergleich von main 1a467b4b9e6d5d8d151301d6c55dbc5150983194
mit 0.32.7 unter 231c95ca2b78fcc149429867b211be89504f7dd8:
17 Commits voraus, 0 zurück, 70 geänderte Dateien, keine entfernten
Dateien, ausschließlich innerhalb von ansible-toolbox/. Keine Änderungen
an den sieben Wartungs-Playbook-Dateien. Drei Push-Workflows für genau
diesen Stand bestanden: Ansible toolbox syntax (49484720268),
Repository-Test (49484720323) und Inventory CLI (49484720288).
Der Branch enthält 37 deutsche Parallelübersetzungen; zehn ursprüngliche
Markdown-Dokumente hatten keine deutsche Parallelfassung, darunter
bereits deutsche oder gemischtsprachige Inhalte. Übersetzungsabdeckung
ist von betrieblicher Abnahme getrennt.

Das Inkrement gegenüber 0.31.13 ergänzt zwei dedizierte
Netzwerk-Diagnose-Playbooks und erweitert vier vorhandene
Netzwerk-Playbooks; das bestehende listeners-Playbook bleibt unverändert.
Die DHCP- und TCP-Verifikationserweiterungen verwenden vorhandene
CLI-IDs wieder. 26 primäre Werkzeuge, 201 Ad-hoc-Kommandos,
30 Diagnosen und sieben nicht abgenommene Wartungskandidaten bleiben
die Implementierungsanzahlen. Kein neuer Runner, Scheduler,
Richtlinienmechanismus, Ereignisrouter, keine SCR-Abhängigkeit,
Netzwerkmutation oder privilegierte Ausführung. Kein H-Paket wird
betrieblich als abgenommen erklärt.

## Störungs- und Abnahmematrix

Dies sind einzeln aufrufbare Werkzeuge, keine automatisch ausgeführte
Sequenz. Das bestehende einzelne bestätigte Ziel, verifizierte
SSH-Identität für Remote-Abfragen und passende installierte Version/
Quellstand verwenden. Aktive Tests verlangen einen separat freigegebenen
Endpunkt. Alle nachstehenden praktischen Abnahmefälle sind vorgeschlagen,
nicht auf einem realen Ziel ausgeführt.

| Störung | Bestehende Beobachtung | Separate Abnahmebedingung | Offene Grenze |
| --- | --- | --- | --- |
| Policy Routing wählt anderen Pfad | diagnose/network/routes | Alle sichtbaren IPv4-/IPv6-Tabellen und Regeln mit Konsole vergleichen; explizite freigegebene Endpunktprüfung | Kein Nachweis der Route jedes Flows |
| Link- oder Nachbarschaftsauflösungsproblem | diagnose/network/interfaces; sasd-netctl statistics/errors/neighbors | Link, Adressen, Cache und zeitlich getrennte Zählerstichproben vergleichen; Endpunkt separat prüfen | Cache/kumulative Zähler beweisen keinen aktuellen Verlust |
| Lokale Namensauflösung weicht von DNS-Antwort ab | diagnose/network/dns-local; dnsctl lookup/records | verifyctl dns gegen expliziten Server und erwartete A-/AAAA-Menge; NSS separat vergleichen | Keine DNSSEC- oder autoritative Vertrauensverifikation |
| DHCP-Zuweisung oder verteiltes DNS/Gateway falsch | dhcpctl status/pool/interfaces/conflicts/expired/errors; diagnose/network/listeners | Generiertes Profil und aufgezeichnete Leases mit tatsächlicher Zuweisung/Optionen eines entbehrlichen Clients vergleichen | Nur SASD-dnsmasq-IPv4-Profil; kein DHCP-Client-Protokollnachweis |
| Uhr-/Dienstberichte widersprechen sich | diagnose/network/time-sync | Gemeldeten Zustand des installierten Anbieters mit Konsole und unabhängig vertrauenswürdiger Referenz vergleichen, explizite Toleranz | Unabhängige Genauigkeitsmessung nicht implementiert |
| WLAN-AP nicht verfügbar | diagnose/network/sasd-ap-status; hwctl; svcctl | Auf unterstütztem Pi separate freigegebene Client-Anmeldung, DHCP-, SSH- und vorgesehene DNS-Prüfung | Keine automatisierte clientseitige Anmeldung/physische Funkabnahme |
| Vermuteter Ausfall eines redundanten Pfads | diagnose/network/redundant-paths; routes/interfaces | Separate verifyctl tcp Quell-/Geräteprüfungen vor, während und nach einem vom Operator kontrollierten entbehrlichen Linkausfall | Kein Nachweis physischer Topologie, exakter Hin-/Rückroute oder Failover |
| Dienst aktiv, aber nicht erreichbar | diagnose/network/listeners; svcctl status | Explizites verifyctl tcp/http/https/dns je nach Bedarf | TCP allein ist keine Anwendungsfunktion |
| Firewall- oder Isolationsbedenken | diagnose/security/firewall-status; sasd-netctl firewall-status/forwarding | Separate freigegebene Beobachtungen erlaubter/verweigerter Endpunkte und unabhängige Konsolenprüfung der Richtlinie | Kein vollständiger Nachweis wirksamer Regeln/Isolation; fehlende Rechte bleiben Fehler |

## Reihenfolge der Zielabnahme (nicht ausgeführt)

1. Bestehende Phase-A-Basis auf entbehrlichem Bookworm mit unabhängiger
   Konsole, vertrauenswürdigem Inventar und SSH-Identität, privaten
   Nachweisen und passender installierter Version. Keine Produktion.
2. Auf demselben freigegebenen Labor jede anwendbare Diagnose einzeln
   erfassen. Exakte native Beobachtungen vergleichen; fehlende optionale
   Anbieter können berechtigt partielle Nachweise ergeben. Partiell
   weder mit gesund noch mit Anbieterausfall gleichsetzen. Niemals einen
   zweiten Zeitdienst allein für CI installieren.
3. Auf dedizierten DNS-/DHCP-/Zeit-Laborkonstellationen Normal- und
   Negativfälle testen. Kein beliebiger öffentlicher DNS-/Zeitserver;
   keine aktive Lease-Anfrage/Erneuerung aus der Toolbox. Manuelle
   Clientvalidierung nur im freigegebenen isolierten Labor. Unabhängige
   Zeitreferenz bleibt separat.
4. Unterstützte Pi-Hardware: AP-Zustand mit unabhängiger Konsole und
   freigegebenen clientseitigen Nachweisen vergleichen. Isolation
   erhalten; keine Änderungen aus der Toolbox. Konsolenregeln des
   AP-Stammprojekts gelten weiterhin.
5. Zwei isolierte Laborpfade und separat freigegebene Endpunkte:
   beide vor, während und nach einer durch den Operator manuell
   erzeugten Linkstörung mit Konsolenzugriff beobachten. Keine
   automatische Trennung, Failover oder Reparatur. Jedes Ergebnis
   separat aufzeichnen, kein zusammengefasstes Verfügbarkeitsurteil.
   Fehlgeschlagene gebundene TCP-Abfrage ergibt unbekannte
   Verifikation, keine physische Fehlerzuordnung; zwei Erfolge allein
   beweisen keine physische Unabhängigkeit.
6. Ressourcen messen, Datenschutz, Ausgabe-/Zeitlimits, Fehlernachweise,
   Zielkonfiguration vor/nach der Operation und negative SSH-/Identitätsfälle
   prüfen. Relevante Fälle auf Debian 13, Rocky, openSUSE und
   unterstütztem Pi erst vor Behauptung dieser Plattformunterstützung
   wiederholen. Siehe LAB-ACCEPTANCE.md für private Aufzeichnungen
   und Freigabevoraussetzungen.

## 0.32.8 Regressions- und Integrationsprüfungen

Die exakt committed tcp_path_probe.py wurde in den Entwicklungscontainer
kopiert; Git-Blob-SHA-1 bb8a19a0763eefa34a8bf7d8f055250ab5b707d8
stimmte überein. Tatsächliche isolierte Kindprozess-Abfragen auf lo
waren mit 127.0.0.1 und ::1 erfolgreich (rc 0); ein separat reservierter
nicht lauschender Port je Adresse lieferte rc 4 mit leerem stdout/stderr.
Dies sind lokale Socket-Tests, keine tatsächliche SSH-, Dual-NIC-,
physische Link- oder Remote-Dienstabnahme. Ergänzte CI-Regressionstests
prüfen beide Adressfamilien, ausdrücklich unbekannte Verifikation bei
Verbindungsverweigerung und IPv6-Erfolgsnachweise. Native Tests werden
übersprungen, wenn vorhandene IPv6-/Bindungsvoraussetzungen fehlen;
Überspringen ist keine Abnahme. Keine Laufzeitlogik oder Playbook-Bytes
in 0.32.8 geändert. Keine neuen Pakete oder Zieländerungen.
Der vollständige lokale Checkout scheiterte an der DNS-Auflösung von
GitHub; codex-start.sh und die vollständige lokale Testsuite wurden
daher nicht ausgeführt.

## Checkliste der Entwicklungsintegration

- [x] Exakten 0.32.7-Ausgangsstand verglichen; keine Stamm- oder Wartungsdateiänderungen.
- [x] Alle drei Push-Workflows für 0.32.7 erfolgreich beobachtet.
- [x] Konkrete Störungsabdeckung, Negativfälle und Nachweisgrenzen dokumentiert.
- [x] Einzelaufrufe und Trennung von Diagnose/Verifikation erhalten.
- [ ] Alle drei 0.32.8-Push-Workflows erfolgreich beobachten; exakten PR-Diff prüfen.
- [ ] Explizite Merge-Entscheidung; keine automatische Produktionsfreigabe.
- [ ] Entbehrliches Bookworm, tatsächliches SSH, Anbieter-, Hardware-, Dual-Pfad- und Ressourcen-/Datenschutzabnahme.
- [ ] Ursprüngliche vollständige H18–H27-Kriterien, verbleibende Übersetzungsprüfung, Phase-A-Abnahmelücken.

Dies ist eine abgegrenzte Prüfung der Entwicklungsintegration, kein
unabhängiges zeilenweises Sicherheitsaudit. Kein automatischer Merge
oder Löschen des Archivs. Nach Freigabe der Entwicklungsintegration
konkrete Phase-C-Sicherheitsdiagnosen priorisieren, ohne eine
Remediation-Engine erneut einzuführen.
