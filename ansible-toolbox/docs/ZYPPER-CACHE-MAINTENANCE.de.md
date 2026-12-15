<!-- Deutsche Übersetzung von ZYPPER-CACHE-MAINTENANCE.md; Quellstand: 06751a0d5e93b0b8b6f398aabf90f9b4b4978a72. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# H05 — Zypper-Paketdownloadcache (0.31.6)

Nicht abgenommener Implementierungskandidat für genau eine entbehrliche openSUSE-Leap-16.0-VM mit exakt Zypper 1.14.93 (dokumentierter Ausgangsstand, keine Empfehlung zum Downgrade). Andere Versionen und libzypp-Distributionspatches benötigen Überprüfung. Keine Produktionsausführung, kein playbookctl apply, keine sudoers-Freigabe. Debian-Bookworm-Abnahme bleibt zuerst erforderlich.

## Umfang

Der native Standard von clean betrifft Paketcaches, nicht die Metadatenoptionen -m, -M oder -a. Zwischengespeicherte RPMs können weiterhin herunterladbare oder installierte Versionen umfassen. Ausdrücklich bestätigen, dass alle betroffenen Repository-Cacheinhalte entbehrlich sind, keine Offline-/Wiederherstellungsabhängigkeit besteht, und einen VM-Snapshot erstellen.
Anders als APT autoclean keine Garantie, dass ausschließlich veraltete Archive entfernt werden. Zypper kann auch separate Dateien aus Installations-/Download-only-Vorgängen in /var/cache/zypper/RPMS bereinigen; dieser Kandidat verweigert dort sämtliche Einträge, prüft das übergeordnete Verzeichnis, Verzeichnistyp und Eigentümerschaft und weist Mounts im separaten Bereich zurück. Er kann ein leeres Verzeichnis entfernen. Der Standard-Paketcachebaum darf ausschließlich root-eigene Verzeichnisse und reguläre *.rpm-Dateien mit jeweils einem Hardlink enthalten, keine für Gruppe/andere beschreibbaren Einträge oder Symlinks. Nicht-RPM-Dateien einschließlich .keep_packages und .no_auto_prune werden zurückgewiesen, nicht entfernt.
Aufbewahrungsmarker nicht umgehen, um diesen Kandidaten auszuführen.
Verschachtelte Paketcache-Mounts werden zurückgewiesen. Die feste Paketcache-Überschreibung ist keine Validierung jedes konfigurierten Caches oder Repositorys. Vertrauenswürdige zypp-Konfiguration, Repository-Aliase, installierte Programme, Sperrbehandlung und Pfade manuell überprüfen, einschließlich benutzerdefinierter/temporärer Speicherorte.
VM im Ruhezustand verlangen: keine konkurrierende Paketoperation, Mount-, Verzeichnis- oder Konfigurationsänderungen. Native Zypper-/libzypp-Synchronisation wird ohne Umgehung verwendet; tatsächliche Sperrkonkurrenz und Timeout-Verhalten bleiben Labortests. Keine manuelle Entsperrung, Metadatenaktualisierung, Installation, Entfernung oder Wiederholungen.
Keine Netzwerk-Sandbox; gewöhnliche native Logs, Sperren und abgeleitete Daten können geschrieben werden. Beobachtende Schutzprüfungen schließen Race Conditions nicht aus.

Referenzen:
- https://manpages.opensuse.org/Leap-16.0/zypper/zypper.8.en.html
- https://github.com/openSUSE/zypper/blob/master/src/commands/repos/clean.cc
Der Upstream-master-Kommandoquellcode ist eine ergänzende Quelle, kein Nachweis des libzypp-Verhaltens der exakt installierten Version.

## Manuelle Labornutzung

Vertrauenswürdiger Checkout, exakter unabhängig verifizierter entbehrlicher Inventarhost, separat freigegebener Root-Kontext, Snapshot und private JSON-Datei.
Nur Beispiel:

    {
      "sasd_allow_zypper_cache_cleanup": true,
      "sasd_zypper_disposable_lab": true,
      "sasd_zypper_cache_disposable": true,
      "sasd_zypper_lab_host": "lab01",
      "sasd_zypper_expected_mount": "/",
      "sasd_zypper_min_available_bytes": 1073741824
    }

Tatsächlichen Mount und Schwellwert bestätigen. Keine globale Freigabe, alarmgelieferten Werte, Überschreibung interner Variablen oder übersprungenen Tasks. Zuerst bestehendes pkgctl cache-size und diskctl usage/mounts verwenden. Ausschließlich für die entbehrliche VM:

    ansible-playbook -i /secure/lab.yml playbooks/maintain/filesystem/zypper-cache-cleanup.yml --limit lab01 --become --ask-become-pass -e @/secure/zypper-lab.json --check

Check-Modus beobachtet OS und installierte RPM-Version, Pfade und Inhalte, Mounts, df/du; kein Zypper-Aufruf oder Sperrübernahme. Je Kommandoabfrage 20 s; native Bereinigung 60 s. Die Aktion ist fest vorgegeben: Zypper non-interactive, no-refresh, no-cd, explizites Standard-pkg-cache-dir, clean. Ausschließlich nach unabhängiger Prüfung und separater Freigabe auf dieser entbehrlichen VM ohne --check wiederholen. Bereinigung überspringen, wenn Ziel bereits erreicht. Nativen Status und Kapazität vor/nach der Operation unabhängig melden. Ein Versuch beweist keine zurückgewonnenen Bytes; das Delta kann andere Aktivitäten widerspiegeln. Das Mountziel allein ist keine vollständige Dateisystemidentität. Exitcode ungleich 0 oder fehlende Nachweise führen zum Fehler; partielle Änderungen bei Timeout möglich. Wiederherstellung ausschließlich aus Snapshot oder Backup. Keine automatische Wiederholung.

Unabhängig mit demselben tatsächlichen Mount und Kapazitätsziel verifizieren:

    verifyctl filesystem -g lab01 --mount / --min-available-bytes 1073741824 --format json

Exitcode 0 UND explizit data.verification_passed=true verlangen.

## Laborabnahme (nicht ausgeführt)

| Fall | Erwartung |
| --- | --- |
| Fehlende Freigabe, falsches Ziel, OS, Version oder Konto | Zurückweisen |
| Symlink, verschachtelter Mount, Hardlink, unerwarteter Eigentümer | Zurückweisen |
| Aufbewahrungsmarker oder Nicht-RPM-Datei | Zurückweisen; Datei erhalten |
| Separates RPMS-Verzeichnis befüllt oder unsicher | Zurückweisen; Downloads erhalten |
| Gültiger Check-Modus | Kein Zypper-Aufruf |
| Schwellwert bereits erreicht | Keine Bereinigung |
| Entbehrliche Repository-RPMs | Native Entfernung ausschließlich von Paketarchiven; unabhängig verifizierte Kapazität |
| Leerer Cache oder unzureichender Gewinn | Kein fälschlicher Kapazitätserfolg |
| Tatsächliche native Sperre gehalten | Fehler/Timeout ohne erzwungene Entsperrung |
| Nativer Fehler/Timeout oder nicht verfügbare Nachprüfung | Fehler/unbekannt; keine Wiederholung |
| Installierte RPM-Datenbank, raw-/solv-Metadaten und unbeteiligte Dateien | Unabhängiger Vor-/Nachvergleich |

Exakte Versionen, natives Ergebnis, Kapazität und Dateiinventar, Metadaten und Zustand installierter Pakete dokumentieren. Snapshot zwischen Fällen wiederherstellen. Keine tatsächliche Bereinigung in CI, keine Abnahme von Leap 15.x/Tumbleweed oder anderen Versionen. Natives Pfad-/Sperrverhalten und reales SSH bleiben offen.

## 0.31.11 Überprüfte Mount- und Aktionsnachweise

Check-Modus meldet nun mount_identity (Mount-ID, major:minor, Ziel).
Vor Apply sasd_zypper_expected_mount_identity als exakte JSON-Zeichenkette aus der unabhängig überprüften Vorschau hinzufügen. Dies ist auch dann erforderlich, wenn das Kapazitätsziel bereits erreicht ist. Apply vergleicht die vollständige Beobachtung und prüft sie unmittelbar vor der Aktion und danach erneut. Ein übereinstimmender Mountname allein ist unzureichend. Dies sind Namespace-lokale Beobachtungen, keine atomare Sperre oder Schutz gegen Remount-Race-Conditions; das Wartungsfenster bleibt verpflichtend. Eine übersprungene Bereinigung wird nur akzeptiert, wenn die anfängliche Kapazitätsbedingung bereits erfüllt war. Eine erwartete Aktion muss ausgeführt worden sein und 0 zurückgegeben haben. Die tatsächliche abschließende Kapazitätsbedingung bleibt erforderlich.
