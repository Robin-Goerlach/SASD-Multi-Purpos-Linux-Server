# Phase C — störungsspezifische Sicherheitsdiagnosen (0.33.7)

Entwicklungskandidat, keine betriebliche Abnahme. Phase B 0.32.8 wurde über PR #3 unter 1affc966fc2e7f5da9c79ebc67cc3aacb5b8a747 nach jeweils drei erfolgreichen Push- und Pull-Request-Prüfungen gemergt. Die Laborvoraussetzungen der Phasen A/B bleiben offen. Die ursprünglichen exakten H28–H34-Titel und Szenariokriterien wurden nicht wiedergefunden; die Reihenfolge ist ein Vorschlag, keine Rekonstruktion dieser IDs.

## Auffällige SSH-Authentifizierungsaktivität

Neues einzeln aufrufbares diagnose/security/ssh-authentication. Aus einem vertrauenswürdigen passenden Checkout genau ein bestätigtes entbehrliches Ziel mit unabhängig verifizierter SSH-Identität und bestehendem Nicht-root-Zugriff wählen. Keine automatische Alarmreaktion.

    playbookctl run diagnose/security/ssh-authentication lab01 -g --source-root . --confirm-diagnostic --format json

Vier feste native Abfragen (je 20 Sekunden Timeout): zwei journalctl-Suchen, beschränkt auf den aktuellen Bootvorgang, höchstens 100 passende Einträge pro Abfrage, die drei exakten Units ssh.service, sshd.service und sasd-sshd.service, Groß-/Kleinschreibung beachtende MESSAGE-Muster. Eine Suche erfasst häufige Fehlversuche (Failed password/publickey/keyboard-interactive, Invalid user, PAM authentication failure, maximum authentication attempts exceeded); die andere häufige Accepted-Authentifizierungsmeldungen. Dies sind getrennte Stichproben, keine zugeordneten Sitzungen, Gesamtzahlen, Angriffsraten oder Kompromittierungsnachweise. Die Abfragen initiieren keine Authentifizierungsversuche.

Die dritte Abfrage listet ausschließlich geladene Service-Units der drei Namen; Aliase können zusammenfallen, eine leere Liste beweist nicht die Abwesenheit von SSH. Die vierte, ss -H -lnt, listet alle sichtbaren numerischen lauschenden TCP-Sockets ohne Prozessdetails. Keine Annahme, dass Port 22 der einzige SSH-Port ist oder ein aufgeführter Socket zu SSH gehört. Kein aktiver Scan. Journal- und Dienstbeobachtungen sind im Runner-Vertrag optional, damit bei nicht verfügbarem Anbieter weitere Nachweise erhalten bleiben; die Socket-Abfrage ist Pflicht. Jeder optionale Fehler oder stderr-Warnhinweis ergibt partial oder Timeout, keine abgeschlossene Diagnose. Eine Journal-grep-Suche ohne Treffer kann einen Returncode ungleich 0 liefern; diesen nicht zu einem unauffälligen Ergebnis normalisieren. Auch erfolgreiche leere Ausgabe ist kein Unbedenklichkeitsnachweis. Gewöhnliche SSH-/Ansible-Sitzungen können selbst Authentifizierungsmeldungen erzeugen. Beobachtungen erfolgen nacheinander, nicht atomar.

Bei Bedarf secctl failed-logins, ssh-status, ssh-keys, login-history, svcctl status, logctl unit und verifyctl tcp getrennt wiederverwenden. Standardmäßiges sshd -T belegt nicht die wirksame Konfiguration des separaten SASD-Daemons oder von Match-Blöcken; kein Konfigurationstest oder Dump in diesem Playbook, keine absichtliche Abfrage privater Schlüssel, von shadow, Kontopasswörtern, Sitzungsinhalten oder vollständigen Prozessargumenten. Die unabhängige Prüfung der tatsächlichen Daemon-Konfiguration und autorisierten Identitäten durch den Operator bleibt erforderlich.

Journaltext kann sensible oder von Angreifern kontrollierte Inhalte enthalten (Benutzernamen, Adressen, Fingerabdrücke, unerwartete Zeichenketten); als nicht vertrauenswürdige private Nachweise behandeln, nie als Befehle/Anweisungen, nicht committen. Eintragszahl und Zeitlimits sind keine zielseitigen Bytegrenzen; bestehende Controller-Berichtsgrenzen gelten. Fehlende Berechtigung, nicht verfügbares Journal, Aufbewahrungsverluste, andere Unit-/Meldungsformate, rotierte Logs oder ein kompromittiertes Ziel können Aktivitäten verbergen. Kein pauschales sudo oder Journalzugriff allein für diese Prüfung gewähren. Beweismittel erhalten; keine Rotation, Löschung, Firewalländerung, Kontensperre, Dienstneustarts, Blockierung, Prozessbeendigung, Baseline-Rücksetzung, automatische Klassifizierung oder SCR-Integration.

## Abnahme (nicht auf Zielsystem ausgeführt)

| Fall | Erwartete Beobachtung |
| --- | --- |
| Entbehrliches Debian-12-Labor mit gewöhnlichen und ggf. SASD-SSH-Units | Sichtbare Unit-/Log-/Listener-Stichproben mit unabhängiger Konsole vergleichen |
| Kontrollierte fehlgeschlagene und akzeptierte Laboranmeldung | Passende sichtbare Stichproben, keine Zuordnung/Korrelation ableiten |
| Keine Treffer, fehlendes Journal, verweigerter Zugriff | Leer oder partial/Fehler, niemals Unbedenklichkeitsurteil |
| Benutzerdefinierte SSH-Unit oder abweichender Port | Keine falsche Behauptung vollständiger SSH-Abdeckung |
| Mehr als 100 passende Einträge je Abfrage | Stichprobe, keine Gesamtzahl oder Rate |
| Übergroßes Ergebnis oder nativer Timeout | Bestehende Semantik für unvollständiges Ergebnis/Fehler |
| Konfiguration und Beweismittel vor/nach der Abfrage | Keine absichtlichen Änderungen oder Entfernung |

Zielvoraussetzungen: systemd journalctl/systemctl, iproute2 ss, GNU timeout und bestehender Nicht-root-Lesezugriff. Bookworm zuerst. Der lokale Entwicklungscontainer verwendet systemd-Werkzeuge Version 257, aber keinen systemd-Manager oder Journaldateien: beide Journalabfragen lieferten 1, die Unit-Liste 1, ss 0; keine tatsächlichen Authentifizierungsereignisse oder Remote-Ausführung getestet. Regressionstests fixieren Kommandos, Pflicht-/Optional-Flags und Runner-Vertrag. CI und echte SSH-/VM-Abnahme bleiben getrennt. Kein vollständiger lokaler Checkout oder codex-start-Lauf in dieser Umgebung.

## Vorgeschlagene folgende Störungen

Auffällige ausgehende Verbindungen; unerwartete privilegierte Konten; unbekannte autorisierte Schlüssel; verdächtige Prozesse/Autostart; Integritätswarnungen und Beweismittelerhalt; Zertifikatsfehler. Bestehende Werkzeuge wiederverwenden, unabhängige Beobachtungen priorisieren, keine allgemeine Sicherheits-Engine. Sperren oder andere Mutationen sind nicht Bestandteil dieses Inkrements.

## 0.33.1 — auffällige ausgehende Netzwerkverbindungen

0.33.0 bestand alle drei Push-Workflows. Neues eigenständiges
diagnose/security/outgoing-connections verwendet den bestehenden Diagnoserunner,
keine neue CLI oder Abhängigkeit.

    playbookctl run diagnose/security/outgoing-connections lab01 -g --source-root . --confirm-diagnostic --format json

    ss -H -ntp
    ss -H -nup
    ss -H -lntp
    ip -brief address

Alle vier Beobachtungen sind Pflicht und jeweils auf 20 Sekunden begrenzt.
Numerische Socket-Endpunkte vermeiden Namens-/Dienstauflösung. Die Option -p
fordert sichtbare Prozessnamen, PIDs und Dateideskriptoren an, keine
Kommandozeilen, Umgebung oder Nutzdaten. Bestehende Rechte können
Prozesszuordnungen verbergen, selbst wenn ss 0 zurückgibt. Fehlende Zuordnung
ist unbekannt, kein anonymer Angreifer. Keine Rechtevergabe, um sie sichtbar
zu machen. TCP-Listener und lokale Adressen sind Kontext, kein Nachweis,
welcher Prozess eine Verbindung initiierte. Die standardmäßigen nicht
lauschenden TCP-/UDP-Ansichten sind keine Historie und erfassen nicht alle
Socket-Zustände oder unverbundenen UDP-Verkehr. Insbesondere kurzlebige
Verbindungen, Raw-Sockets, andere Netzwerk-Namespaces und vergangener
Verkehr können unsichtbar sein. Aufeinanderfolgende Momentaufnahmen können
sich unterscheiden; PID-Wiederverwendung und wechselnde Socket-Eigentümer
verhindern zuverlässige Zuordnung aus getrennten Stichproben.
Ein entfernter Endpunkt kann intern, extern, legitim oder nicht autorisiert
sein; keine Klassifizierung anhand Port, Adressbereich oder Prozessname,
kein Urteil über ausgehende Richtung. Keine automatische DNS-/Reverse-
Auflösung, Scans, Verbindungsversuche, Paketerfassung, Nutzdaten,
Firewalländerungen oder Socket-Beendigung. Normale SSH-Sitzungen erscheinen
selbst in den Socket-Nachweisen.

sasd-netctl connections/listeners/routes, procctl list und svcctl status
zur getrennten Bestätigung wiederverwenden; mit freigegebenem Dienst-/
Endpunktinventar und vorhandenen unabhängigen Logs vergleichen. Einen
unerwarteten Endpunkt nicht zur Klassifizierung kontaktieren. Private
Nachweise außerhalb von Git erhalten. Namen, Adressen und PIDs können
sensibel oder von Angreifern kontrolliert sein. Bestehende Ausgabelimits
nach Modulausführung gelten; keine harte zielseitige Bytegrenze.
Alle vier exakten nativen Kommandos lieferten lokal 0 mit leerem stderr;
UDP-Ausgabe war leer. Keine erfassten Socket-Daten committed. Kein natives
Ansible, entferntes SSH oder realer Störungsfall ausgeführt.
Bookworm mit iproute2 und GNU timeout zuerst; bestehende Nicht-root-Rechte.

| Vorgeschlagener Laborfall (nicht ausgeführt) | Erwartete Beobachtung |
| --- | --- |
| Freigegebener entbehrlicher Loopback-TCP-Client/Server | Endpunkte und verfügbare Eigentümerschaft beobachten; beide Enden können erscheinen |
| Entbehrlicher verbundener UDP-Socket | Sichtbaren Socket beobachten, keine Datagrammhistorie |
| Legitime eingehende Verbindung | Keine automatische Einstufung als ausgehend |
| Anderes Konto besitzt Socket oder abweichender Namespace | Fehlende Eigentümerschaft/Sichtbarkeit unbekannt |
| Kurzlebige Verbindung oder keine Treffer | Keine Aussage über Abwesenheit früheren Verkehrs |
| Fehlendes Werkzeug, Timeout oder übergroße Ausgabe | Bestehender Fehler-/Unvollständigkeitsvertrag |
| Konfiguration vor/nach der Abfrage | Keine absichtlichen Konfigurationsänderungen |

Als Nächstes: unerwartete privilegierte Konten. Keine Sperr- oder Remediation-Engine.

## 0.33.2 — unerwartete privilegierte Konten

0.33.1 bestand alle drei Push-Workflows. Neues eigenständiges
diagnose/security/privileged-accounts nutzt den bestehenden Runner,
ohne neue CLI, Laufzeitabhängigkeit oder Paketinstallation auf dem Ziel.

    playbookctl run diagnose/security/privileged-accounts lab01 -g --source-root . --confirm-diagnostic --format json

Drei feste native Abfragen (je 20 Sekunden):

1. Pflicht: python3 -I -c mit exakt vorhandenem ACCOUNT_PROBE aus
   security_probes.py. Liest höchstens 256 KiB pro lokaler Kontendatei
   /etc/passwd und /etc/group, plus ein Byte zur Größenprüfung; gibt Namen,
   UIDs, GIDs und Shells sowie lokale sudo/wheel-Gruppennamen, numerische GIDs
   und explizite Mitglieder zurück. Passwortfelder, GECOS und Home-Pfade
   werden nicht ausgegeben. Niemals /etc/shadow oder /etc/gshadow lesen.
2. Pflicht: stat-Metadaten für /etc/passwd und /etc/group.
3. Optional: stat-Metadaten für /etc/sudoers und /etc/sudoers.d.
   Beide stat-Abfragen liefern festen Pfad, Dateityp, numerischen Eigentümer
   und Gruppe, Modus, Größe, mtime und ctime in Epochensekunden.
   Keine sudo-Richtlinieninhalte, rekursive Verzeichnisauflistung oder
   angeforderte Symlink-Auflösung. Fehlende sudo-Installation/Pfade können
   partielle Nachweise ergeben; kein Beweis, dass sudo nicht verfügbar
   ist oder kein Konto administrative Rechte besitzt.

Der eingebettete Quelltext entspricht bytegenau der vorhandenen Abfrage,
kein zweiter unabhängiger Parser; ein Regressionstest erzwingt Gleichheit.
Er ist eingebettet, weil der überprüfte Runner ausschließlich das
eigenständige Playbook kopiert. Das Playbook liefert das reduzierte JSON
im stdout der Abfrage, ohne secctls controllerseitige accounts_view-
Validierung oder Klassifizierung. Für validierte strukturierte UID-0-
und Gruppenkandidatenlisten die vorhandenen unabhängigen Kommandos nutzen:

    secctl privileged-users -g lab01 --format json
    secctl sudo-status -g lab01 --format json

UID-0-Konten und primäre/ergänzende sudo/wheel-Gruppenkandidaten mit einer
separat freigegebenen Konten-Baseline vergleichen. Ein Gruppenkandidat
muss keine wirksamen sudo-Rechte besitzen; fehlende Mitgliedschaften
beweisen keine fehlenden administrativen Rechte. Ein neues Konto,
abweichender Zeitstempel oder Modus ist ein Untersuchungsanlass, kein
Kompromittierungsnachweis. Keine automatische Baseline-Erstellung,
kein automatischer Vergleich oder Änderung. Kein sudo -l, sudoers-Parsing,
NSS-/LDAP-Auflistung, PAM-, Zugriffs- oder Passwortstatusnachweis.
Keine Rechteerhöhung, Kontenänderung, Loglöschung oder Remediation.
Zielkernel und Dateisystem nur im gerechtfertigten Umfang vertrauen;
die bestehende Kontenabfrage folgt Dateipfaden, ist keine Sandbox gegen
ein manipuliertes Dateisystem und bietet keine atomare Momentaufnahme.
Stat erfolgt nacheinander und validiert keine Dateiinhalte, übergeordneten
Pfade, ACLs oder wirksame Richtlinie. Keine Rechtevergabe. Gewöhnliche
SSH-Sitzungen und Zugriffszeit-Effekte können auftreten. Nachweise können
sensible Kontennamen enthalten; außerhalb von Git halten. Bestehende
Controller-Ausgabelimits gelten; übergroße Ausgabe oder fehlerhafte
Nachweise sind keine vollständige Kontenbewertung.

Lokale native Tests: SHA-256 der Kontenabfrage
390661f463b4942d3cad7fe106ca189adc7cecf1ccbdd50c9f0f900d800e15cc
entsprach dem kopierten Testquelltext. Alle drei Kommandos lieferten
im isolierten Entwicklungscontainer 0 mit leerem stderr als root und
nobody. JSON-Feldmengen geprüft, ohne Kontenwerte aufzuzeichnen.
Kein vollständiger lokaler Checkout (GitHub-DNS-Auflösung fehlgeschlagen),
codex-start, natives Ansible, reales SSH oder physische Abnahme.
Bookworm zuerst; Python 3 und GNU coreutils erforderlich, bestehende
Nicht-root-Leserechte. CI-Regressionstest prüft exakte argv,
Quelltextgleichheit, Ein-Ziel-Runner und Pflicht-/Optional-Flags.

| Vorgeschlagener Laborfall (nicht ausgeführt) | Erwartete Beobachtung |
| --- | --- |
| Freigegebene gewöhnliche und UID-0-Konten | Numerische UIDs beobachten; mit unabhängig freigegebener Baseline vergleichen |
| Primäre GID und explizite sudo/wheel-Mitgliedschaft | Beides beobachten; secctl für strukturierte Kandidaten verwenden |
| Zusätzliche sudoers-Richtlinie oder entferntes Verzeichniskonto | Keine Aussage über vollständige wirksame Rechte |
| Fehlende sudo-Pfade | Optionaler Fehler, partielle Nachweise; kein Unbedenklichkeitsurteil |
| Unlesbare/übergroße oder nicht parsbare Kontendatei | Pflichtabfrage schlägt fehl; keine vollständige erfolgreiche Diagnose; zusätzliche secctl-Validierung bleibt separat |
| Gleichzeitige Änderungen oder Symlinks | Keine atomare oder unabhängige Integritätsgarantie |
| Konten- und Richtlinienzustand vorher/nachher | Keine absichtlichen Änderungen |

Als Nächstes: unbekannte autorisierte SSH-Schlüssel im bestehenden Geltungsbereich des aktuellen Kontos.

## 0.33.3 — unerwartete autorisierte SSH-Schlüssel

0.33.2 bestand alle drei Push-Workflows. Neues eigenständiges
diagnose/security/authorized-keys nutzt zwei exakte vorhandene
secctl-Abfragen aus security_probes.py. Keine neue CLI, Abhängigkeit,
Zeitplanung oder Paketinstallation auf dem Ziel.

    playbookctl run diagnose/security/authorized-keys lab01 -g --source-root . --confirm-diagnostic --format json

Beide Abfragen verwenden ein festes python3 -I -c Argument und
20 Sekunden äußeres Zeitlimit. Der eingebettete Quelltext ist durch
den überprüften Runner fixiert; Regressionstests prüfen die Gleichheit
mit den bestehenden Abfragen.

1. Pflicht: SSH_KEYS_PROBE. Liest ausschließlich die standardmäßige
   .ssh/authorized_keys des effektiven Remote-Kontos, mit Öffnen ohne
   Symlink-Auflösung für Verzeichnis und Datei, Eigentümer- und
   Schreibberechtigungsprüfungen sowie einer regulären Datei mit genau
   einem Hardlink. Liest höchstens 128 KiB plus ein Byte zur
   Größenprüfung und akzeptiert höchstens 512 erkannte oder nicht
   unterstützte Zeilen ohne Leerzeilen/Kommentare. Liefert Kontoname,
   Dateimodus, erkannte Schlüsseltypen, SHA-256-Fingerabdrücke der
   dekodierten Blobs, Optionsindikatoren und Anzahl nicht unterstützter/
   fehlerhafter Zeilen. Keine absichtliche Ausgabe roher Schlüsselblobs,
   Kommentare oder Optionen.
2. Optional: SSH_CONFIG_PROBE. Führt standardmäßiges /usr/sbin/sshd -T
   mit 10 Sekunden Subprozess-Zeitlimit aus und liefert ausschließlich
   bereits zugelassene Einstellungen wie permitrootlogin,
   pubkeyauthentication, passwordauthentication, strictmodes und
   authenticationmethods. Keine vollständige Konfiguration,
   benutzerdefinierten AuthorizedKeysFile-Pfade, externen Kommandos
   oder privaten Hostschlüssel ausgeben. Nicht-root-Zugriff kann
   verweigert werden; keine Abfrage des laufenden Daemons.

Fehler der Pflichtabfrage einschließlich fehlender Datei sind keine
erfolgreichen leeren Beobachtungen. Optionaler Fehler bedeutet
partielle Nachweise. Eine vorhandene leere Datei kann eine erfolgreiche
leere records-Liste ergeben; unsupported_lines ungleich 0 bedeutet
eine unvollständige Liste, auch bei Exitcode 0.
Der allgemeine Playbook-Runner meldet reduziertes JSON als stdout,
ohne zusätzliche strukturierte secctl-Validierung. Für validierte
Metadaten das vorhandene unabhängige Kommando nutzen:

    secctl ssh-keys -g lab01 --format json

Erkannte Fingerabdrücke mit einer unabhängig freigegebenen
kontenspezifischen Baseline vergleichen. Eine Abweichung ist ein
Untersuchungsanlass, kein Nachweis eines unberechtigten oder verwendeten
Schlüssels. Keine automatische Baseline-Erstellung, kein Vergleich/
Update, Anmeldetest, Schlüsselentfernung oder Kontensperre.
Ausschließlich das effektive Diagnosekonto wird beobachtet.
Andere Konten, abweichende Schlüsseldateien, SSH-Zertifizierungsstellen,
AuthorizedKeysCommand, Match-Blöcke und benutzerdefinierte
Dienstkonfiguration sind nicht abgedeckt. Der Parser ist keine
vollständige authorized_keys-Grammatik oder kryptografische
Schlüsselvalidierung. Der Optionsindikator beschreibt keine
Einschränkungen. Übergeordnete Home-Pfade, ACLs und gleichzeitige
Änderungen werden nicht vollständig geprüft. NSS-Auflösung der
effektiven UID kann den konfigurierten Anbieter verwenden.
Keine zusätzlichen Rechte allein für erfolgreiche Abfragen gewähren.
Keine absichtlichen Konfigurationsänderungen; gewöhnliche
Zugriffszeit-Effekte und SSH-/Ansible-Protokollierung sind möglich.
Nachweise privat halten.

Lokale Testdateien (keine echten Kontendateien): SHA-256 der Abfrage
5f32011d07754a7883632a9632422898ed643e7aa667c5d5c0d84eeed54f594d
entspricht dem kopierten Quelltext. Ausschließlich der Home-Pfad
wurde durch ein temporäres Verzeichnis ersetzt; der isolierte
Kindprozess bestand sechs Fälle: erwarteter Fingerabdruck und
Schwärzung einschließlich einer nicht unterstützten Zeile, leere
Datei, übergroße Datei, für Gruppe/andere beschreibbare Datei,
fehlende Datei und Symlink. Keine tatsächliche Standard-Daemon-
Konfigurationsabfrage lokal getestet. Zusätzliche Regressionstests
decken leere, übergroße, beschreibbare und fehlende Dateien ab;
bestehender Test prüft Schwärzung und Symlink.
Kein vollständiger lokaler Git-Checkout (DNS-Auflösung fehlgeschlagen),
codex-start, natives Ansible oder reale SSH-/VM-Abnahme.
Bookworm zuerst; Python 3, GNU timeout und bestehende Rechte;
installierter OpenSSH-Server optional für Konfigurationsnachweise.

| Vorgeschlagener Laborfall (nicht ausgeführt) | Erwartete Beobachtung |
| --- | --- |
| Freigegebene und zusätzliche synthetische öffentliche Schlüssel | Fingerabdrücke für unabhängigen Baseline-Vergleich |
| Eingeschränkter Schlüssel und nicht unterstützter Eintrag | Optionsindikator, Anzahl nicht unterstützter Zeilen; keine Optionsinhalte |
| Leere gegenüber fehlender/unsicherer Datei | Leere Beobachtung gegenüber Fehler der Pflichtabfrage |
| Standard-sshd -T verweigert | Partielle Nachweise, keine automatische Rechteerhöhung |
| Benutzerdefinierter Dienst, CA, anderes Konto oder Schlüsselquelle | Keine Aussage zur wirksamen Autorisierung |
| Schlüssel- und Konfigurationsinhalte vorher/nachher | Keine absichtlichen Änderungen |

Als Nächstes: verdächtige Prozesse und Autostart mit eingegrenzten passiven Beobachtungen.

## 0.33.4 — verdächtige Prozesse und systemd-Autostart

0.33.3 bestand alle drei Push-Workflows. Neues eigenständiges
diagnose/security/process-autostart nutzt den bestehenden Ein-Ziel-Runner.

    playbookctl run diagnose/security/process-autostart lab01 -g --source-root . --confirm-diagnostic --format json

Vier feste Beobachtungen mit je 20 Sekunden Zeitlimit:
- Pflicht: ps -eo pid,ppid,ruid,euid,stat,comm --sort=pid.
  Sichtbare Prozess- und Elternprozess-ID, numerische reale/effektive
  UID, Zustand und Kommandoname; keine vollständigen Argumente,
  Umgebung oder Speicherinhalte.
- Optional: systemctl --no-pager --no-legend --full list-unit-files
  --type=service,timer,socket,path. Alle sichtbaren Zustände der
  System-Unit-Dateien, nicht nur aktivierte Units. Enabled bedeutet
  nicht aktuell laufend; static/disabled können durch Abhängigkeiten
  oder Trigger aktiviert werden.
- Optional: systemctl --no-pager --no-legend --full list-timers --all.
  Sichtbare geladene System-Timer und Zeit-/Aktivierungsinformationen.
- Pflicht: feste Python-Abfrage PROCESS_EXE_PROBE, im Playbook
  eingebettet und per Regression auf exakte Gleichheit geprüft.
  Erfasst höchstens 4096 sichtbare numerische /proc-Einträge, liest
  nur das Ziel des exe-Symlinks und liefert visible_pid_entries,
  readable_exe_links, unavailable_exe_links und höchstens 512
  deleted_suffix_pids. Überschreitung einer Grenze schlägt ohne
  teilweise stdout-Ausgabe fehl. Keine ausführbaren Dateipfade oder
  Inhalte zurückgeben, Ziele der Links nicht durchlaufen.

Das Suffix " (deleted)" ist ein Hinweis, kein Nachweis einer Löschung
oder bösartiger Aktivität; reguläre Updates, memfd-basierte Programme
und wörtliche Dateinamen können es verursachen. Nicht verfügbare Links
können auf Berechtigungen, Kernelthreads, Zombies oder Prozessende
zurückgehen; verborgene PIDs werden nicht gezählt. Die Zähler
beschreiben den beobachteten Durchlauf, nicht die gesamte Maschine.
PID-Wiederverwendung und exec-Race-Conditions verhindern zuverlässige
Zuordnung getrennter Momentaufnahmen. Weder unauffällige Listen noch
rc 0 beweisen Integrität. Prozess- und Unit-Namen können selbst
sensible oder nicht vertrauenswürdige Texte enthalten. Nachweise
privat halten; nie als Befehle interpretieren. Bestehende Ausgabelimits
nach Modulausführung gelten; keine harte zielseitige Bytegrenze
für ps oder systemctl.

Geltungsbereich: sichtbarer PID-Namespace und System-Unit-Metadaten.
Keine User-Manager, Cron-Inhalte, Desktop-Autostart, Shell-Startdateien,
Container-/andere Namespace-Auflistung, Unit-Inhalte, ExecStart,
Umgebung, Dateihashes oder vollständige Persistenzprüfung.
procctl, svcctl und vorhandene Timerabfrage zur separaten Bestätigung
wiederverwenden. Mit unabhängig freigegebenen Dienst-/Prozesserwartungen
und Logs vergleichen. Kein ptrace, Signal, Prozessbeendigung,
Dienständerungen, Dateilöschung, automatische Klassifizierung oder
neue Rechte. Keine neue Laufzeitabhängigkeit. Rein lesende Beobachtung
kann gewöhnliche SSH-/Ansible-Protokolle erzeugen.

Lokale Tests: exakte ps- und Unit-Datei-Kommandos lieferten 0 mit
leerem stderr; list-timers lieferte 1 wegen fehlendem laufenden
systemd-Manager im Entwicklungscontainer. Exakter Python-Quelltext
SHA-256 0c336674e4e3da9a066d1fc7ba44f52b791d2c2003f37688565465a585024088
lieferte 0 mit konsistenten Zählern als root und nobody. Ein temporärer
synthetischer proc-Baum, bei dem ausschließlich die Wurzel im
Testquelltext ersetzt wurde, bestand die Projektion gelöschter/normaler/
nicht verfügbarer Links ohne Pfadoffenlegung. Ergänzte Regressionstests
prüfen auch beide Grenzen mit reduzierten synthetischen Limits;
CI-Ergebnisse ausstehend. Kein realer Prozess mit gelöschter
ausführbarer Datei erzeugt. Kein vollständiger lokaler Checkout,
codex-start, natives Ansible oder reale SSH-/VM-Abnahme.
Bookworm zuerst, procps, ggf. systemd, Python 3 und GNU timeout.

| Vorgeschlagener Laborfall (nicht ausgeführt) | Erwartete Beobachtung |
| --- | --- |
| Freigegebene gewöhnliche/root-Prozesse | Sichtbare reale und effektive UID und Elternprozess-Metadaten |
| Entbehrliche ausführbare Datei während Ausführung gelöscht | Suffix-Hinweis falls lesbar; kein Kompromittierungsurteil |
| Anderes Konto oder Prozessende während Beobachtung | Nicht verfügbaren Link zählen; verborgene PIDs bleiben unbekannt |
| Enabled, static, disabled oder ausgelöste System-Unit | Zustand melden, keine Persistenz oder Aktivität ableiten |
| Fehlender systemd-Manager | Optionaler Fehler; partielle Nachweise |
| Zu viele PIDs/Links oder Timeout | Fehler ohne vollständige erfolgreiche Diagnose |
| Cron oder benutzerverwalteter Autostart | Ausdrücklich außerhalb der Abdeckung |
| Konfiguration vorher/nachher | Keine absichtlichen Änderungen |

Als Nächstes: Integritätswarnungen und Beweismittelerhalt; vorhandenes
sasd_integrity.py und freigegebene private Berichte wiederverwenden,
niemals Baselines zurücksetzen.

## 0.33.5 — Integritätswarnungen und Beweismittelerhalt

0.33.4 bestand alle drei Push-Workflows. Das vorhandene Stammprojekt
sasd_integrity.py führt bereits AIDE, debsums, debsecan,
check-support-status und needrestart sowie optionale Scanner aus
und schreibt seinen privaten JSON-Bericht der Version 1.
Dieses Berichtsformat wiederverwenden; nicht allein wegen einer
Warnung erneut Scanner starten. Siehe ../../docs/INTEGRITY.md
(relativ zum Dokumentationsverzeichnis der Toolbox).

### Entfernte Beobachtungen

Neues eigenständiges diagnose/security/integrity-alert verwendet
den überprüften Ein-Ziel-Diagnoserunner:

    playbookctl run diagnose/security/integrity-alert lab01 -g --source-root . --confirm-diagnostic --format json

Drei feste native Abfragen, jeweils auf 20 Sekunden begrenzt:
- Optional: systemctl show für exakt sasd-integrity.service,
  begrenzt auf Id, LoadState, ActiveState, SubState, Result,
  ExecMainCode und ExecMainStatus.
- Optional: list-timers für sasd-integrity.timer, aidecheck.timer
  und aide.timer; dieselbe Timer-Auswahl wie secctl integrity.
- Pflicht: stat für den exakten Pfad
  /var/lib/sasd-security/integrity.json ohne Auflösung eines
  abschließenden Symlinks: Dateityp, UID, GID, Modus, Größe,
  mtime und ctime in Epochensekunden.

Keine entfernte Abfrage von Berichtsinhalten. Fehlender Bericht
oder verweigerter Metadatenzugriff führt zum Fehler der Pflichtabfrage;
fehlender Manager oder fehlgeschlagene Timerabfrage bedeutet partielle
Nachweise. Erfolgreiches stat eines Symlinks liefert Metadaten,
keinen gültigen Bericht. Timerzustand belegt keinen Prüflauf;
Dienstzustand und Dateizeitstempel sind keine Scannerergebnisse,
kein Aktualitäts- oder Authentizitätsnachweis. integrity-full.json
des Stammprojekts und abweichende Pfade liegen außerhalb der
Remote-Abfrage. Keine beliebigen Pfade oder Extra-Vars.

### Separate lokale Berichtsprojektion

Für eine ausdrücklich freigegebene private lokale Kopie, die bereits
durch ein separat autorisiertes Verfahren zum Beweismittelerhalt
beschafft wurde:

    python3 src/sasd_admin/integrity_report.py /private/integrity-copy.json

Aus dem Toolbox-Checkout ausführen oder python3 -m
sasd_admin.integrity_report mit installiertem Paket verwenden.
Das Hilfsprogramm ist kein installierter Konsoleneinstiegspunkt,
keine Remote-Operation oder Zeitplanung. Es beschafft niemals den
Originalbericht vom Ziel, verändert dessen Modus, ruft sudo auf,
startet Scanner oder aktualisiert die Baseline. Sensible Berichte
nicht in Git kopieren oder pauschalen Zugriff gewähren. Original
und Herkunft separat sichern; das Hilfsprogramm implementiert
keine forensische Beschaffung oder Beweismittelkette.

Das Hilfsprogramm akzeptiert einen vertrauenswürdigen lokalen Pfad
in einem vom Operator kontrollierten Verzeichnis. Öffnen ohne
Auflösung eines abschließenden Symlinks; reguläre Datei mit genau
einem Hardlink im Eigentum des effektiven Benutzers, Modus 0400
oder 0600. Höchstens 256 KiB plus ein Byte lesen und Deskriptormetadaten
vor/nach dem Lesen vergleichen. Übergeordnete Pfade werden nicht
unabhängig validiert; keine Sandbox gegen manipulierte Dateisysteme
oder privilegierte konkurrierende Schreibvorgänge. Lesen kann die
Zugriffszeit beeinflussen. Die Ausgabe ist eine reduzierte JSON-
Projektion von Schema 1 mit validiertem UTC-Zeitstempel, gemeldetem
Status, bekannten Scannernamen und einzelnem Status/Exitcode oder
Timeout-Grund. Fehlende Scanner bleiben not-installed; error bleibt
error; finding bleibt finding. Der Gesamtstatus des Erzeugers kann
auch bei fehlenden Scannern ok sein; all_listed_checks_returned
wird separat ausgewiesen. Auch true bedeutet weder, dass alle
optionalen Prüfungen liefen, noch dass jeder Scanner erfolgreich war.
Keine Scannerzusammenfassungen oder beliebigen Quellfelder ausgeben.
Doppelte JSON-Schlüssel, nicht unterstütztes Schema, widersprüchlichen
Gesamtstatus, fehlende Pflichtscanner, unbekannte Scanner,
unerwartete Felder und baseline_updated ungleich false zurückweisen.
Exitcode 0 bedeutet erfolgreiche Projektion, keinen sauberen Host;
Exitcode 3 bedeutet nicht verfügbaren oder ungültigen Bericht.
Quellauthentizität und Systemintegrität bleiben ausdrücklich
unverifiziert. Keine automatische Aktualitätsschwelle,
Risikobewertung, Beweismittellöschung, Baseline-Aktualisierung
oder SCR-Integration.

### Tests und verbleibende Abnahme

Das exakte lokale Hilfsprogramm mit SHA-256
ca1c185ca0d3d09fe78be77941f2c0342aead221296b0aaf5665d4a352529319
bestand synthetische Testfälle: gültige Projektion und Schwärzung,
fehlender Scanner, Timeout, widersprüchlicher Status, ungültiges
Schema/Zeitstempel/Baseline/Abdeckung, doppelter Schlüssel, unsicherer
Modus, Symlink, Hardlink, FIFO, fehlende und zu große Datei.
Regressionstests prüfen die Playbook-argv und das lokale Hilfsprogramm.
Die drei nativen Remote-Abfragen lieferten im Entwicklungscontainer
1 (kein systemd-Manager und kein SASD-Bericht); kein echter
Zielbericht oder Scanner wurde geöffnet bzw. ausgeführt.
CI ausstehend. Die DNS-Auflösung von GitHub verhinderte einen
vollständigen lokalen Checkout; codex-start und native Ansible-/SSH-
Abnahme nicht ausgeführt.

| Vorgeschlagener Laborfall (nicht ausgeführt) | Erwartete Beobachtung |
| --- | --- |
| Bekannter Dienst und Timer auf entbehrlichem Bookworm | Exakte Metadaten mit Konsole vergleichen |
| Bericht fehlt oder nicht zugänglich | Pflichtfehler, kein Unbedenklichkeitsurteil |
| Geschützter Bericht Modus 0600 | Kein Remote-Lesen oder Berechtigungswechsel |
| Synthetischer Befund, Timeout oder fehlender Scanner | Unterschiedliche Status in freigegebener lokaler Kopie erhalten |
| Veralteter oder gefälschter Bericht | Keine Authentizitäts-/Aktualitätsaussage |
| Gleichzeitige Änderung oder fehlerhafte Datei | Erkannte Inkonsistenz zurückweisen; keine Rohausgabe |
| Baseline und Bericht vorher/nachher | Keine absichtlichen Schreibvorgänge, Löschung oder Scannerlauf |

Als Nächstes: Zertifikatsfehler; certctl und verifyctl wiederverwenden.

## 0.33.6 — Zertifikats- und TLS-Störungen

0.33.5 bestand alle drei Push-Workflows. Kein neues Playbook nötig:
certctl und verifyctl liefern bereits einzeln aufrufbare Zertifikats-,
Laufzeit- und vertrauensgeprüfte TLS-/HTTPS-Beobachtungen. Die konkrete
Lücke ist der explizite Vergleich des ausgelieferten Endzertifikat-
Fingerabdrucks mit einer unabhängig freigegebenen Erwartung.

    certctl inspect -g lab01 --file /etc/ssl/certs/lab.pem --format json
    verifyctl certificate -g lab01 --file /etc/ssl/certs/lab.pem --minimum-days 30 --format json
    certctl tls -g lab01 --port 8443 --name lab.example --format json
    certctl tls -g lab01 --port 8443 --name lab.example --expect-sha256 <approved-64-hex-digits> --format json
    verifyctl https -g lab01 --port 8443 --name lab.example --path / --expect-status 200 --format json

Den gesamten Platzhalter durch den unabhängig freigegebenen 64-stelligen
hexadezimalen SHA-256-Digest des DER-Endzertifikats ersetzen.
Die Kommandos sind unabhängig, keine automatisch ausgeführte Folge.
Nur ausdrücklich freigegebenes Inventarziel und Endpunkt verwenden.
Dateiabfragen benötigen eine zugängliche reine Zertifikatsdatei in
den bereits unterstützten Pfaden, kein kombiniertes Bündel mit
privatem Schlüssel wie das Pi-hole-Deployment-Bundle. Bei Bedarf
separat freigegebene öffentliche Zertifikatskopie nutzen; kein
automatisches Kopieren oder Rechtevergabe.

Die zusätzliche certctl-tls-Option ist ausschließlich einschränkend.
Bestehende Python-TLS-Ketten- und Hostnamenprüfungen bleiben verpflichtend,
kein neuer CA-Import, Vertrauens-Override oder unsichere Beobachtung.
Der tatsächliche Fingerabdruck stammt aus demselben verifizierten
Handshake. Kindprozessergebnis strikt validieren, einschließlich
doppelter JSON-Schlüssel, Exit-/Status-Konsistenz, Erfolgsfeldmenge,
boolescher Vertrauens-/Namensnachweise und SHA-256-Format.
Dry-Run und ungültige Erwartungen initiieren keine Verbindung.
Exitcode 0 plus explizites data.verification_passed=true mit dieser
Option verlangt passenden Fingerabdruck, aktuelle Gültigkeit und
vertrauensgeprüfte Identität. Exitcode 7 mit false bezeichnet eine
beobachtete Abweichung; fehlgeschlagener Handshake lässt den Vergleich
unbekannt (null), Fehler vor Berichtserstellung können Vergleichsfelder
auslassen. Ohne Option wird keine Fingerabdruckerwartung geprüft.
Normale TLS-Fehler behalten ihren Diagnosestatus.
Keine automatische Datei-/Live-Zuordnung, keine Ableitung unberechtigten
Austauschs aus einer Abweichung, kein Nachweis aller Lastverteilungs-
instanzen, des TLS-Widerrufs oder der Anwendungsfunktion.
Zeitquelle ist die Controller-Uhr; bei strittiger Gültigkeit unabhängige
Zeitnachweise prüfen. Interne CA muss bereits als vertrauenswürdig
konfiguriert sein. Keine Dienst-Reloads, Erneuerung, Schlüsselverwaltung,
DNS-Änderung oder SCR-Integration. HTTPS-GET ist separate ausdrücklich
freigegebene Beobachtung, nicht Bestandteil von certctl tls.

| Vorgeschlagener Laborfall (in diesem Inkrement nicht ausgeführt) | Erwartete Beobachtung |
| --- | --- |
| Gültiges freigegebenes Zertifikat und vertrauenswürdiger Endpunkt mit demselben Endzertifikat | Explizite Fingerabdruckverifikation erfolgreich |
| Anderes vertrauenswürdiges Zertifikat derselben Identität | Fingerabdruckabweichung, Exitcode 7 |
| Abgelaufenes oder noch nicht gültiges Dateizertifikat | Bestehende Gültigkeitsbeobachtung/Schwelle unterscheidet es |
| Nicht vertrauenswürdige Kette, abgelaufener Peer oder falscher Hostname | Handshake scheitert; Fingerabdruck umgeht Vertrauen nicht |
| Ungültiger Fingerabdruck oder Vorschau | Keine Verbindung |
| Fehlerhaftes oder doppeltes Kindprozessergebnis | Zurückweisen; keine erfolgreiche Verifikation |
| Dateiprüfung erfolgreich, Endpunkt abweichend | Getrennte Beobachtungen; Deployment, SNI oder Lastverteilung untersuchen |
| Vertrauenswürdiges TLS, aber falsche HTTP-Antwort | Separate Anwendungsverifikation |

Regressionstests ergänzt für exakte Erwartung, Abweichung, ungültige
Argumente und Vorschau, Vertrauensfehler und fehlerhafte Nachweise;
bestehenden entbehrlichen OpenSSL-Loopback-Test erweitert.
Vollständiger lokaler Git-Checkout erneut wegen DNS-Auflösung
fehlgeschlagen; keine vollständige lokale Testsuite, kein codex-start
oder tatsächliche SSH-/VM-Abnahme ausgeführt. CI ausstehend.
Keine neue CLI-Kommando-ID, kein Playbook, keine Laufzeitabhängigkeit
oder Zieländerung. Als Nächstes: Phase-C-Konsolidierung; keine
betriebliche Abnahme behaupten.

## 0.33.7 — Prüfung der Entwicklungsintegration

Siehe [Phase-C-Integrationsprüfung](PHASE-C-INTEGRATION-REVIEW.de.md) und [englische Fassung](PHASE-C-INTEGRATION-REVIEW.md) für Störungsmatrix, Sicherheitsgrenzen, SCR-Zuständigkeit und offene Abnahme. Keine betriebliche Abnahme; vor explizitem Merge CI und exakten PR-Diff prüfen.
