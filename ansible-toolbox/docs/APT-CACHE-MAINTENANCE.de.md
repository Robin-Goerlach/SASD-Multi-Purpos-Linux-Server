<!-- Deutsche Übersetzung von APT-CACHE-MAINTENANCE.md; Quellstand: 06751a0d5e93b0b8b6f398aabf90f9b4b4978a72. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# H05 — Veraltete APT-Downloadarchive (0.31.4)

Implementierungskandidat, keine abgenommene oder für Produktion freigegebene Operation. Ausschließlich eine entbehrliche Debian-12-VM (Bookworm) mit APT 2.6.x. Kein playbookctl apply. Keine umfassende Rechtevergabe, automatische Ausführung oder Bereitstellung.

## Umfang und Begründung

Natives apt-get autoclean statt apt-get clean verwenden: Der Bookworm-Quellcode der Version 2.6.1 zeigt, dass clean auch lists/partial und Binärcaches berührt. Autoclean übernimmt die native Sperre des Downloadarchivs und entfernt zwischengespeicherte Archive, die anhand der lokal verfügbaren Metadaten als nicht mehr herunterladbar eingestuft werden. APT::Clean-Installed=false schützt zusätzlich Archive installierter Versionen. Keine Paketinstallation/-entfernung, Metadatenaktualisierung, erzwungene Sperrentfernung, Dienständerungen oder manuelles rm. Dateinamen der Binärcaches sind ausdrücklich leer, um keine Erzeugung von Binärcaches anzufordern. APT-Konfiguration, Metadaten und lokale Programme müssen vertrauenswürdig, standardkonform und vom Laboroperator überprüft sein, einschließlich Binary::apt-get-Überschreibungen und nativem Sperrverhalten.

Referenzen:
- https://manpages.debian.org/bookworm/apt/apt-get.8.en.html
- https://manpages.debian.org/bookworm/apt/apt.conf.5.en.html
- https://github.com/Debian/apt/blob/2.6.1/apt-private/private-download.cc

Autoclean gewinnt möglicherweise keinen Speicherplatz zurück. Zwischengespeicherte Pakete können für Offline-Neuinstallation, Rollback oder als Beweismittel wertvoll sein; nicht auf einem isolierten Host, einem Cache mit unersetzlichen Downloads oder bei veralteten/nicht überprüften Metadaten ausführen. Gelöschte Archive können nicht wiederhergestellt werden, sofern sie nicht separat gesichert wurden. Entbehrlichkeit und einen praktikablen erneuten Download- oder Wiederherstellungsweg ausdrücklich bestätigen.
Das Ziel muss sich im Ruhezustand befinden: keine konkurrierenden APT-/dpkg-, Download-, Konfigurations-, Mount- oder Cacheverzeichnisänderungen; Dienste nicht automatisch stoppen. Vorprüfungen sind Beobachtungen und können TOCTOU- oder privilegierte Race Conditions nicht ausschließen. Native Sperren ersetzen dieses Wartungsfenster nicht. Dies ist keine Sicherheits-Sandbox oder operationsspezifische sudo-Berechtigungsgrenze.

## Manuelle Labornutzung

Aus einem vertrauenswürdigen passenden Checkout genau eine unabhängig verifizierte VM in sasd_targets auswählen; einen wiederherstellbaren Snapshot erstellen. Einen bereits freigegebenen Operator mit separat genehmigtem Root-Ausführungskontext verwenden (z. B. interaktives become ausschließlich auf dieser entbehrlichen VM). Keine neuen sudoers-Einträge. Niemals alarmgelieferte Variablen, beliebige Tags, start-at-task oder skip-tasks verwenden. Eine private JSON-Datei außerhalb von Git verwenden; ausschließlich Beispielwerte:

    {
      "sasd_allow_apt_cache_cleanup": true,
      "sasd_apt_disposable_lab": true,
      "sasd_apt_cache_disposable": true,
      "sasd_apt_lab_host": "lab01",
      "sasd_apt_expected_mount": "/",
      "sasd_apt_min_available_bytes": 1073741824
    }

Boolesche Werte und Byte-Schwellwert müssen JSON-Booleans bzw. eine Ganzzahl sein, keine Zeichenketten.
Der Pfad muss der exakt beobachtete Mount sein, kein angenommenes /.
Die Freigabevariablen dienen der Fehlervermeidung, nicht der Autorisierung.
Niemals global für alle Hosts setzen.

Zuerst mit bestehendem pkgctl cache-size und diskctl usage/mounts untersuchen.
Ausschließlich für die freigegebene entbehrliche VM, nativer Check-Modus:

    ansible-playbook -i /secure/lab.yml playbooks/maintain/filesystem/apt-cache-cleanup.yml --limit lab01 --become --ask-become-pass -e @/secure/apt-lab.json --check

Check-Modus führt ausschließlich die aufgeführten Vorprüfungen und Anfangsmessungen durch; keine APT-Bereinigung oder APT-Simulation, kein Änderungstask, keine Erfolgsaussage. Nach Prüfung ausschließlich für das separat freigegebene entbehrliche Laborexperiment ohne --check wiederholen. Keine pauschale sudo-Freigabe erteilen; diese Befehle nicht gegen Produktion oder inf01 verwenden.

Das native Play erfordert genau einen Host und Mount, ein positives Kapazitätsziel, Root-Kontext, Debian 12 und APT 2.6.x. Es prüft herkömmliche Cachekonfiguration, eine root-eigene, für Gruppe/andere nicht beschreibbare Verzeichniskette, Verzeichnisse ohne Symlinks, keine verschachtelten Cache-Mounts, ausschließlich root-eigene .deb-Dateien/Lockdatei mit jeweils einem Hardlink sowie ein leeres partial-Verzeichnis. Es weist benutzerdefinierte Anordnungen und nicht unterstützte Namen zurück, anstatt zu raten. Prüfungen sind kein atomarer Nachweis; während des Experiments sind keine Konfigurations- oder Pfadänderungen zulässig. Das Bereinigungskommando verwendet keinen beliebigen Pfad. Timeout je Abfrage 20 s, natives autoclean 60 s; Abbruch/Fehler können einen teilweise veränderten Cache hinterlassen. Keine Wiederholung. Gewöhnliche temporäre Root-Ansible-Dateien/Logs und Abfragenebenwirkungen sind möglich.

Wenn die beobachteten verfügbaren Bytes den angeforderten Schwellwert bereits erreichen, Bereinigung überspringen. Andernfalls autoclean einmal versuchen; der native Task kennzeichnet bei Aufruf vorsorglich changed, nicht als Beweis zurückgewonnener Bytes. Mount, df und du nach versuchter Bereinigung auch bei nativem Exitcode ungleich 0 erneut beobachten, sofern das Ziel erreichbar bleibt. Nativen rc, Bytes vor/nach der Operation und Kapazitätsbedingung separat melden; sowohl Kommandoerfolg (falls versucht) als auch Erreichen des Schwellwerts verlangen. Keine Erfolgsaussage bei fehlender Nachprüfung. Konkurrierende Belegungen können df beeinflussen; ein beobachtetes Delta beweist keine Verursachung durch die Maßnahme.

Abschließend aus einem separaten bestehenden Nicht-root-Diagnoseinventar auf demselben bestätigten Host verifizieren, dabei denselben exakten Mount und Schwellwert einsetzen:

    verifyctl filesystem -g lab01 --mount / --min-available-bytes 1073741824 --format json

Exitcode 0 UND explizit data.verification_passed=true verlangen. Diese separate Beobachtung wird nicht automatisch vom Playbook ausgelöst.

## Laborabnahmematrix — noch nicht ausgeführt

| Fall | Erwartetes Ergebnis |
| --- | --- |
| Fehlendes Opt-in, falscher Host, falsches OS/Version, nicht freigegebener Root-Kontext | Vor Aktion zurückweisen |
| Unerwarteter Cachepfad, Symlink, verschachtelter Mount, nicht leeres partial | Vor Aktion zurückweisen |
| Check-Modus mit gültigen Eingaben | Ausschließlich Beobachtungen, Cache unverändert |
| Kapazitätsschwellwert bereits erreicht | Keine native Bereinigung |
| Veraltetes Archiv im entbehrlichen Cache, Schwellwert erreichbar | Native Bereinigung, tatsächliche Bytes unabhängig verifizieren |
| Keine veralteten Archive oder unzureichender Gewinn | Kein fälschlicher Kapazitätserfolg |
| Native Archivsperre gehalten | Nativer Fehler; keine erzwungene Entsperrung oder Wiederholung |
| Nativer Timeout oder Status ungleich 0 | Nachprüfung soweit möglich; Fehler, partielle Änderung möglich |
| Mountidentität oder Nachprüfung verändert/nicht verfügbar | Fehler/unbekannt, keine Wiederholung |
| Datenbank installierter Pakete und Kontroll-Dateien außerhalb des Caches | Unabhängige Vor-/Nachnachweise vergleichen; unverändert |

Snapshots und einen bewusst vorbereiteten entbehrlichen APT-Cache mit kontrollierten Metadaten verwenden, keine echten Cache-Daten. Keine Sperrdateien zum Test konkurrierender Zugriffe erzeugen oder löschen; eine tatsächliche native Sperre in einer entbehrlichen Testkonstellation halten. Exakten Commit, Versionen, Paketdatenbank vor/nach der Operation, Listenmetadaten, Cachedateiinventar, natives Ergebnis, unabhängige Verifikation und alle Fehler dokumentieren. Snapshot zwischen Fällen wiederherstellen. Kein Abnahmeanspruch durch Syntax- oder statische Tests. DNF/Zypper und weitere Debian-Versionen bleiben separat.

## 0.31.11 Überprüfte Mount- und Aktionsnachweise

Check-Modus meldet nun mount_identity (Mount-ID, major:minor, Ziel).
Vor Apply sasd_apt_expected_mount_identity als exakte JSON-Zeichenkette aus der unabhängig überprüften Vorschau hinzufügen. Dies ist auch dann erforderlich, wenn das Kapazitätsziel bereits erreicht ist. Apply vergleicht die vollständige Beobachtung und prüft sie unmittelbar vor der Aktion und danach erneut. Ein übereinstimmender Mountname allein ist unzureichend. Dies sind Namespace-lokale Beobachtungen, keine atomare Sperre oder Schutz gegen Remount-Race-Conditions; das Wartungsfenster bleibt verpflichtend. Eine übersprungene Bereinigung wird nur akzeptiert, wenn die anfängliche Kapazitätsbedingung bereits erfüllt war. Eine erwartete Aktion muss ausgeführt worden sein und 0 zurückgegeben haben. Die tatsächliche abschließende Kapazitätsbedingung bleibt erforderlich. Für Gruppe/andere beschreibbare Archivdateien werden nun zurückgewiesen.\n