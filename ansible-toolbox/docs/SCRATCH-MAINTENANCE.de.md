<!-- Deutsche Übersetzung von SCRATCH-MAINTENANCE.md; Quellstand: e166b485469aabb934f0f401b1f95af38dbaa052. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# H06 — Eine explizit freigegebene temporäre Arbeitsdatei (0.31.7)

Nicht abgenommener Implementierungskandidat für eine entbehrliche Debian-12-VM. Keine Produktionsausführung, kein playbookctl apply, keine neue sudoers-Freigabe oder automatische Bereinigung. Das bestehende tmpfiles-Beispiel bleibt unverändert:
d /tmp/sasd-remediation 0700 root root -
Es wird durch dieses Playbook nicht installiert.

## Vertrag

Ausschließlich eine bestehende reguläre Datei mit genau einem Hardlink, root:root, Modus 0600, direkt im bestehenden Verzeichnis /tmp/sasd-remediation mit root:root und 0700 ist zulässig. Exakter Basisname released-<ASCII identifier>.scratch (1–64 Zeichen für den Identifikator, erstes Zeichen alphanumerisch, weitere alphanumerisch, Unterstrich oder Bindestrich). Kein Glob-Muster, beliebiger Pfad, Unterverzeichnis, Symlink, Hardlink, keine Spezialdatei oder rekursive Entfernung. Kein Alterskriterium. Der Name beweist NICHT die Freigabe. Der Operator muss unabhängig feststellen, dass ein bekannter Erzeuger seine Arbeit beendet hat oder ruht, alle Verbraucher die Datei freigegeben haben und es sich um entbehrliche temporäre Arbeitsdaten handelt, niemals Logs, Beweismittel, Benutzerdaten oder Backups. Keine tatsächliche Erzeugerintegration vorhanden. Wenn die Freigabe nicht festgestellt werden kann, Datei unangetastet lassen.

Das Ziel muss während des gesamten Vorschau-/Apply-Fensters ruhen: keine Änderungen durch Erzeuger/Verbraucher, keine Verzeichnis-, Mount- oder Dateiänderungen, keine konkurrierende tmpfiles-Bereinigung. Kein Stoppen oder Beenden von Prozessen. Natives lsof prüft die exakte Datei mit Root-Sichtbarkeit, aktiviert Warnungen ausdrücklich (+w), verwendet Feldausgabe (-F p statt -t, das Warnungen unterdrückt) und verlangt rc 1, leere Ausgabe und keine Warnungen. Siehe https://man7.org/linux/man-pages/man8/lsof.8.html.
Das ist lediglich ergänzender Nachweis: rc 1 ist mehrdeutig, Namespaces und Race Conditions können offene Referenzen verbergen. Die Abwesenheit zukünftiger Zugriffe lässt sich damit nicht beweisen. Fehlendes lsof oder unerwartete Antwort führen zur sicheren Verweigerung. Root-Kontext muss separat freigegeben sein; kein implizites become. Dies ist keine Sicherheitsgrenze gegenüber einem privilegierten oder konkurrierenden Writer.

## Manuelle Labornutzung

Eine verifizierte entbehrliche Bookworm-VM mit Snapshot, vertrauenswürdigem Checkout, GNU coreutils, util-linux findmnt, lsof, Ziel-Python und Ansible verwenden. Eine entbehrliche Testdatei mit dokumentiertem Namen und Berechtigungen auf der VM vorbereiten; für erste Tests keine Datei einer realen Arbeitslast verwenden. Bestehende diskctl- und procctl-Nachweise untersuchen. Private Freigabe-JSON außerhalb von Git halten. Beispiel nach Bestätigung des tatsächlichen Mounts und Ziels:

    {
      "sasd_allow_scratch_cleanup": true,
      "sasd_scratch_disposable_lab": true,
      "sasd_scratch_producer_quiescent": true,
      "sasd_scratch_file_released": true,
      "sasd_scratch_lab_host": "lab01",
      "sasd_scratch_name": "released-fixture.scratch",
      "sasd_scratch_expected_mount": "/",
      "sasd_scratch_min_available_bytes": 1073741824
    }

Nur für die bestätigte entbehrliche VM:

    ansible-playbook -i /secure/lab.yml playbooks/maintain/filesystem/tmp-scratch-cleanup.yml --limit lab01 --become --ask-become-pass -e @/secure/scratch-lab.json --check

Check-Modus beobachtet ausschließlich; kein unlink. Er meldet file_identity (Gerät, Inode, logische Bytes, mtime, ctime) und mount_identity (Mount-ID, major:minor, Ziel). Tatsächliche Werte überprüfen und exakte JSON-Werte sasd_scratch_expected_identity (Array, numerische Werte erhalten) und sasd_scratch_expected_mount_identity (Zeichenkette) zur privaten Freigabe hinzufügen. Sie sind für Apply erforderlich. Keine fiktiven Werte oder globale Freigabe übernehmen. Lebenszyklus und Ruhezustand unabhängig erneut bestätigen, dann nur mit separater Freigabe ohne --check auf dieser VM wiederholen. Niemals interne Variablen überschreiben, Tasks überspringen oder alarmgelieferte Variablen einspeisen.

Sind bereits genügend Bytes verfügbar, unlink überspringen. Andernfalls Dateiidentität erneut prüfen und ausschließlich unlink -- <exact file> einmal aufrufen. Kein rekursives rm oder Löschen des übergeordneten Verzeichnisses. Pfadprüfungen sind nicht atomar; ein privilegierter konkurrierender Austausch kann mit unlink in eine Race Condition geraten. Das Ruhefenster ist verpflichtend. Kommandos haben 20 Sekunden Timeout; stat/Ansible-Transport haben ihre gewöhnlichen Grenzen. Dateiinhalte werden nicht gelesen. Normale Logs und temporäre Ansible-Dateien können geschrieben werden.

Nach der Aktion bei erfolgtem Versuch Abwesenheit der Datei, dieselben Mount-Nachweise und tatsächlich verfügbare Bytes prüfen. Nativen rc und Kapazität separat melden. Ein erfolgreiches unlink gibt möglicherweise keinen Speicherplatz frei (offene Referenzen, Dateisystembelegung, andere Aktivitäten). Ein Delta beweist keine Verursachung. Fehlende Nachweise bedeuten Fehler oder unbekannt. Keine automatische Wiederholung, kein Rollback außer Snapshot oder Backup. Unabhängig mit tatsächlichem Mount und Schwellwert verifizieren:

    verifyctl filesystem -g lab01 --mount / --min-available-bytes 1073741824 --format json

Exitcode 0 UND explizit data.verification_passed=true verlangen.
Ein wiederholtes Apply nach Löschung weist die fehlende Datei zurück; dies ist keine idempotente Massenbereinigungsschleife.

## Abnahmematrix — nicht auf einer VM ausgeführt

| Fall | Erwartung |
| --- | --- |
| Fehlende Freigabe, falscher Host/OS/Konto, Erzeuger ruht nicht | Zurückweisen |
| Pfadüberschreitung, Glob-Muster, Zeilenumbruch oder falsches Suffix | Vor Abfragen zurückweisen |
| Fehlender Pfad oder unerwarteter Verzeichnismodus | Zurückweisen |
| Symlink, Hardlink, Spezialdatei, falscher Eigentümer/Modus | Zurückweisen |
| Datei-Mount oder veränderte Mountidentität | Zurückweisen oder unbekannt |
| Offene Datei oder nicht verfügbares lsof | Zurückweisen |
| Gültiger Check-Modus | Identität melden; keine Löschung |
| Falsche freigegebene Identität oder veränderte Datei | Zurückweisen |
| Schwellwert bereits erreicht | Kein unlink |
| Zulässige freigegebene Testdatei und unzureichende Kapazität | Ein unlink; andere Dateien unverändert |
| Nativer Fehler, unzureichende Bytes, fehlende Nachprüfung | Fehler/unbekannt, keine Wiederholung |

Exakte Versionen, Nachweise der Erzeugerfreigabe, private Identitäten, natives Ergebnis und unabhängige Kapazität, Kontrolldateien und Verzeichnisidentität dokumentieren. Snapshot zwischen Fällen wiederherstellen. Noch keine Integration des Erzeugerlebenszyklus oder konkurrierender Zugriffe, tatsächliches SSH oder Produktionsabnahme.

## 0.31.11 Konsolidierung

Verzeichnis- und exakten Datei-Mount unmittelbar vor unlink erneut prüfen. Ein übersprungenes unlink ist nur gültig, wenn der anfängliche Kapazitätsschwellwert bereits erreicht war; andernfalls tatsächlichen Aufruf mit Exitcode 0 und Abwesenheit der Datei verlangen. Keine atomare Garantie, keine automatische Wiederholung.
