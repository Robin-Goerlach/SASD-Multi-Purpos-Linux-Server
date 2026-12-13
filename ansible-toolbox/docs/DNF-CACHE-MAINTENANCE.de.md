<!-- Deutsche Übersetzung von DNF-CACHE-MAINTENANCE.md; Quellstand: 06751a0d5e93b0b8b6f398aabf90f9b4b4978a72. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# H05 — DNF-Paketdownloadcache (0.31.5)

Nicht abgenommener Implementierungskandidat für entbehrliche Rocky-Linux-9-VMs mit DNF 4.14.x. Keine Produktionsausführung, kein playbookctl apply, keine sudoers-Freigabe. Debian-Bookworm-Abnahme bleibt die erste Labor-Freigabebedingung.

DNF clean packages entfernt zwischengespeicherte Paketarchive, einschließlich möglicherweise weiterhin herunterladbarer RPMs und RPMs installierter Versionen. Anders als APT autoclean wählt es nicht ausschließlich veraltete Downloads aus. Niemals auf Offline-Hosts, Wiederherstellungscaches oder unersetzlichen Archiven verwenden. Entbehrlichkeit bestätigen und Snapshot erstellen.
Keine Deinstallation, clean all, Metadatenaktualisierung, manuelles rm oder automatische Wiederholung.
Upstream-DNF-4.14-clean.py wählt Paketdateinamenmuster aus und übernimmt Metadaten-, Download- und RPM-Datenbanksperren. Distributionspatches und tatsächliches Sperrverhalten erfordern Labortests. Feste cachedir/persistdir, Cache-only-Modus, deaktivierte Plugins und exit_on_lock sind keine Sandbox. Gewöhnliche Logs, Sperren und Persistenzdaten können geschrieben werden. Vertrauenswürdige DNF-Konfiguration, Repository-Konfiguration, Programme, Sperrpfade und herkömmliche Cacheanordnung separat überprüfen. Die Cache-Überschreibung ist kein Test der ursprünglichen Konfiguration.
Keine konkurrierenden DNF-/RPM- oder Mount-/Konfigurationsänderungen; ausschließlich VM im Ruhezustand.
Vorprüfungen können privilegierte Race Conditions nicht ausschließen.

Referenzen:
- https://dnf.readthedocs.io/en/latest/command_ref.html
- https://github.com/rpm-software-management/dnf/blob/4.14.0/dnf/cli/commands/clean.py
- https://github.com/rpm-software-management/dnf/blob/4.14.0/dnf/repo.py

## Manuelles Laborverfahren

Vertrauenswürdiger Checkout, exakt verifizierter entbehrlicher Host, separat freigegebener Root-Kontext, Snapshot und private JSON-Datei außerhalb von Git. Nur Beispiel:

    {
      "sasd_allow_dnf_cache_cleanup": true,
      "sasd_dnf_disposable_lab": true,
      "sasd_dnf_cache_disposable": true,
      "sasd_dnf_lab_host": "lab01",
      "sasd_dnf_expected_mount": "/",
      "sasd_dnf_min_available_bytes": 1073741824
    }

Tatsächlichen Mount und Schwellwert bestätigen. Keine Freigaben global setzen, internen Variablen überschreiben, Tasks überspringen oder alarmgelieferte Werte verwenden.
Zuerst bestehendes pkgctl cache-size und diskctl usage/mounts verwenden.
Ausschließlich für die freigegebene entbehrliche VM:

    ansible-playbook -i /secure/lab.yml playbooks/maintain/filesystem/dnf-cache-cleanup.yml --limit lab01 --become --ask-become-pass -e @/secure/dnf-lab.json --check

Check-Modus beobachtet OS, installierte RPM-Version, Verzeichnisketten, Cachebaum, Mount und df/du; kein DNF-Aufruf oder native Sperrübernahme. Die Baumprüfung weist nicht root-eigene Einträge, für Gruppe/andere beschreibbare Einträge, Symlinks, Spezialdateien und reguläre Dateien mit mehreren Hardlinks zurück. Legitime ungewöhnliche Anordnungen können zurückgewiesen werden. Keine automatischen Berechtigungsänderungen. Abfragen 20 s, Aktion 60 s.
Ausschließlich nach unabhängiger Prüfung und separater Freigabe ohne --check auf der entbehrlichen VM wiederholen. Überspringen, wenn Kapazitätsziel bereits erreicht. Nativen Status und Kapazität vor/nach der Operation unabhängig melden. Ein Versuch beweist keine veränderte Byte-Anzahl; das Mountziel ist keine vollständige Mountidentitätsgarantie. Timeout oder Fehler können partielle Änderungen hinterlassen. Kein Rollback außer Snapshot oder separatem Backup. Separat auf demselben bestätigten Host verifizieren:

    verifyctl filesystem -g lab01 --mount / --min-available-bytes 1073741824 --format json

Exitcode 0 UND explizit data.verification_passed=true verlangen. Fehlende Nachprüfung bedeutet unbekannt. Das Delta kann andere Aktivitäten widerspiegeln.

## Laborabnahme (nicht ausgeführt)

| Fall | Erwartung |
| --- | --- |
| Fehlende Freigabe, falsches Ziel, OS, Version oder Konto | Zurückweisen |
| Symlink, verschachtelter Mount, Hardlink, unerwarteter Eigentümer | Zurückweisen |
| Gültiger Check-Modus | Kein DNF-Aufruf |
| Schwellwert bereits erreicht | Keine Bereinigung |
| Entbehrliche zwischengespeicherte RPMs | Native Entfernung ausschließlich von Paketarchiven und unabhängiges Kapazitätsziel |
| Leerer Cache oder unzureichender Gewinn | Kein fälschlicher Erfolg |
| Tatsächliche native Sperre gehalten | Fehler, keine erzwungene Entsperrung |
| Nativer Timeout oder Fehler | Nachprüfung soweit erreichbar, Fehler/unbekannt |
| Veränderte Mounts oder fehlende Nachprüfung | Fehler/unbekannt |
| Installierte RPM-Datenbank, Metadaten, unbeteiligte Dateien | Unabhängiger Vor-/Nachvergleich |

Exakte Versionen, Cachedateiinventar, nativen rc, Kapazität, Metadaten und Paketzustand dokumentieren. Snapshot zwischen Fällen wiederherstellen. Keine Bereinigung in CI ausgeführt. AlmaLinux, andere DNF-Versionen und Zypper bleiben separate Validierungsziele.

## 0.31.11 Überprüfte Mount- und Aktionsnachweise

Check-Modus meldet nun mount_identity (Mount-ID, major:minor, Ziel).
Vor Apply sasd_dnf_expected_mount_identity als exakte JSON-Zeichenkette aus der unabhängig überprüften Vorschau hinzufügen. Dies ist auch dann erforderlich, wenn das Kapazitätsziel bereits erreicht ist. Apply vergleicht die vollständige Beobachtung und prüft sie unmittelbar vor der Aktion und danach erneut. Ein übereinstimmender Mountname allein ist unzureichend. Dies sind Namespace-lokale Beobachtungen, keine atomare Sperre oder Schutz gegen Remount-Race-Conditions; das Wartungsfenster bleibt verpflichtend. Eine übersprungene Bereinigung wird nur akzeptiert, wenn die anfängliche Kapazitätsbedingung bereits erfüllt war. Eine erwartete Aktion muss ausgeführt worden sein und 0 zurückgegeben haben. Die tatsächliche abschließende Kapazitätsbedingung bleibt erforderlich.
