<!-- Deutsche Übersetzung von DELETED-OPEN-LOG.md; Quellstand: e166b485469aabb934f0f401b1f95af38dbaa052. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# H15 — Wiederöffnung eines gelöschten synthetischen Logs (0.31.10)

Ausschließlich Implementierungskandidat: entbehrliche Debian-12-VM, feste sasd-lab-reopen.service. Keine Behandlung realer Logs, Produktionsbereitstellung, kein playbookctl apply, keine beliebige PID/Signale, neue sudoers-Freigabe oder Restart.
Das Playbook löscht, kürzt, erzeugt oder rotiert niemals ein Log.
Das Schließen der letzten Referenz auf einen Inode ohne Verzeichniseintrag zerstört den Zugriff auf dessen Inhalt. Dies ist hier AUSSCHLIESSLICH für unabhängig bestätigte synthetische entbehrliche Testdaten mit separat erhaltenen Nachweisen zulässig.
Reale Logs, forensische Beweismittel und unbekannte Erzeuger liegen außerhalb des Umfangs.

## Testkonstellation und Vertrag

examples/log-reopen/reopen_fixture.py und sasd-lab-reopen.service überprüfen. Der unprivilegierte Python-Writer öffnet eine bestehende private reguläre Datei, schreibt ausschließlich synthetische Markierungen auf FD 3 und behandelt seine eigene dokumentierte SIGHUP-Wiederöffnung. Er öffnet zuerst die Ersatzdatei und verweigert einen alten Inode mit noch vorhandenen Links, denselben Inode, ein anderes Gerät oder eine unsichere Ersatzdatei. Er erzeugt oder kürzt niemals Dateien. Das feste ExecReload der Unit signalisiert ausschließlich ihren eigenen Hauptprozess. Kein allgemeines privilegiertes Hilfsprogramm. SHA-256-Pins, root-eigene Pfadketten, reguläre Testdateien mit genau einem Hardlink, active/running-Zustand, statische Unit, keine Drop-ins/ausstehenden Reloads/OnFailure/OnSuccess und keine beobachteten ausstehenden Jobs sind erforderlich. Wirksame Abhängigkeiten, Aliase, Trigger, Konsolenzugriff und exakte VM-Identität unabhängig prüfen. Kein anderer Akteur darf während des Experiments Pfade, Konfiguration, Prozess oder Mounts verändern (der normale synthetische Writer läuft weiter). Diese Prüfungen sind nicht atomar und keine Berechtigungsgrenze.

Das Playbook beobachtet den exakten gelöschten Pfad /proc/MainPID/fd/3, einen regulären alten Inode ohne Links, einen unterschiedlichen Ersatz auf demselben Gerät, beide mit UID/GID 65534 und Modus 0600, sowie festes Verzeichnis/freigegebenen Mount. Apply verlangt überprüfte alte/neue Geräte- und Inode-Werte sowie Mount-ID aus der Vorschau; Zustand und Inode-Metadaten unmittelbar vor nativem Reload erneut prüfen. Ausschließlich ein Reload mit 30 s Timeout; kein Reset, Wiederholen oder Job-Abbruch. Timeout kann veränderten Zustand hinterlassen.
Nach zwei begrenzten Wartezeiten verlangen unabhängige stat-Beobachtungen dieselbe Dienst-Invocation, den neuen Inode in FD 3 und benannter Datei sowie Wachstum der Ersatzdatei. Erfolgreicher Reload allein reicht nicht aus. Dies beweist ausschließlich, dass der beobachtete Testdateideskriptor gewechselt hat und Schreibvorgänge weiterliefen; andere Prozesse oder Kernel-Referenzen könnten den alten Inode weiterhin halten. df vor und nach der Aktion meldet verfügbare Bytes, nicht Kausalität oder globale Inode-Freigabe. Kein Urteil über Kapazitätserfolg. Bei Kapazitätsproblemen unabhängiges verifyctl filesystem mit tatsächlichem Mount und Schwellwert verwenden.

## Manuelle Laborvorbereitung (ausschließlich Konsole, Snapshot)

Auf der entbehrlichen VM prüfen, dass keine bestehenden Pfade/Dienste kollidieren. Exakte Unit und Skript manuell, root:root 0644, unter /etc/systemd/system/sasd-lab-reopen.service und /usr/local/lib/sasd-lab-reopen/reopen_fixture.py bereitstellen. Root-eigene Verzeichnisse 0755; /var/log/sasd-lab-reopen muss root:root 0755 sein.
Eine bestehende fixture.log mit Eigentümer nobody:nogroup (65534:65534), 0600, ohne weitere Links außer ihrem Namen vorbereiten. Konto-IDs prüfen und systemd-analyze verify ausführen, anschließend ausschließlich auf der VM diesen Testdienst manuell laden/starten. Nicht für den Bootvorgang aktivieren (enable). Synthetischen Writer und FD 3 bestätigen. Synthetische Nachweise bei Bedarf erhalten, den Zustand einer gelöschten offenen Datei manuell herstellen, indem AUSSCHLIESSLICH der entbehrliche Testlog-Verzeichniseintrag entfernt und ein unterschiedlicher leerer Ersatz unter demselben Pfad mit demselben Eigentümer/Modus vorbereitet wird. Für dieses Experiment darf kein reales Log verwendet werden. Ausreichende Datenträgerkapazität sicherstellen. Diese Vorbereitungen nicht auf inf01 oder einem realen Diensthost ausführen.
Snapshot zwischen Fällen wiederherstellen.

Privates JSON-Beispiel (keine globalen oder alarmgelieferten Variablen verwenden):

    {
      "sasd_allow_deleted_open_log": true,
      "sasd_reopen_disposable_lab": true,
      "sasd_reopen_fixture_reviewed": true,
      "sasd_reopen_synthetic_only": true,
      "sasd_reopen_evidence_preserved": true,
      "sasd_reopen_quiescent": true,
      "sasd_reopen_lab_host": "lab01",
      "sasd_reopen_unit": "sasd-lab-reopen.service",
      "sasd_reopen_expected_mount": "/"
    }

Bestehendes diskctl open-deleted, svcctl status/dependencies und logctl für private Nachweise verwenden. Tatsächlichen Mount und Host bestätigen. Ausschließlich auf der ausdrücklich freigegebenen VM mit vertrauenswürdigem Checkout und separatem Root-Kontext:

    ansible-playbook -i /secure/lab.yml playbooks/maintain/logging/deleted-open-log.yml --limit lab01 --become --ask-become-pass -e @/secure/reopen-lab.json --check

Check-Modus beobachtet ausschließlich; kein Reload. Vorschau unabhängig prüfen, dann sasd_reopen_expected_old und sasd_reopen_expected_new (JSON-Arrays aus Gerät, Inode) und sasd_reopen_expected_mount_identity (exakte Zeichenkette) aus der überprüften Beobachtung aufnehmen. Ruhezustand und separate Freigabe vor Wiederholung ohne --check auf dieser VM bestätigen. Niemals Tasks überspringen oder interne Variablen überschreiben. Normale Logs und temporäre Ansible-Dateien können geschrieben werden. 20 s Kommandoabfragen; gewöhnliche stat-/Transportgrenzen. Kein Rollback außer Snapshot oder Backup. Wiederholung nach erfolgreicher Wiederöffnung weist den fehlenden gelöschten Pfad zurück; dies ist keine wiederholte Bereinigungsschleife.

    verifyctl service -g lab01 --unit sasd-lab-reopen.service --format json
    verifyctl filesystem -g lab01 --mount / --min-available-bytes 1073741824 --format json

Tatsächlichen Schwellwert und Mount verwenden; Exitcode 0 UND explizit data.verification_passed=true für die angegebene Bedingung verlangen. Zustandsprüfung allein beweist kein Logging. diskctl open-deleted unabhängig erneut prüfen; eingeschränkte Sichtbarkeit und lsof rc 1 bleiben mehrdeutig.

## Laborabnahme (nicht auf VM ausgeführt)

| Fall | Erwartung |
| --- | --- |
| Fehlende Freigabe, falscher Host/OS/Unit/Konto, nicht synthetische Nachweise | Zurückweisen |
| Veränderte Unit/Skript, unerwartete Pfade, Drop-ins oder Jobs | Zurückweisen |
| Kein gelöschter Deskriptor, alte Datei noch verlinkt, falscher Ersatz | Zurückweisen |
| Symlink/Hardlink oder unerwarteter Mount | Zurückweisen |
| Gültiger Check-Modus | Nur Identitäten, kein Reload |
| Falsche Vorschauidentität | Zurückweisen |
| Zulässiges synthetisches Log wieder öffnen | Dieselbe PID/Invocation, FD wechselt, Schreibvorgänge laufen weiter |
| Nativer Timeout/Ergebnis ungleich 0 | Fehler/unbekannt, keine Wiederholung |
| Kein Deskriptorwechsel, kein Wachstum, Prozessneustart | Fehler |
| Andere offene Referenzen oder unzureichende Bytes | Keine Aussage zur Kapazitätsfreigabe |
| Andere Dateien und reale Logs | Unverändert; unabhängige Momentaufnahmen vergleichen |

Lokale Tests prüfen einen entbehrlichen Prozess in einem temporären Verzeichnis, nicht systemd oder tatsächliches SSH. Exakte Versionen, Geräte- und Inode-IDs vor/nach der Aktion, PID, nativen Status, Dateiwachstum und Kapazitätsnachweise dokumentieren. Reale dienstspezifische Wiederöffnung (nginx, rsyslog usw.) erfordert separate Anbieterprüfung und Nachweisrichtlinie; durch diesen Kandidaten wird keine unterstützt. Keine H15-Abnahme behauptet. Konsolidierung ist der nächste Entwicklungsblock.

## 0.31.11 Konsolidierung

Numerische Mount-ID und major:minor validieren und sowohl Verzeichnis- als auch Ersatzdatei-Mount unmittelbar vor Reload erneut beobachten. Remounts unter gleichem Namen können die Identität ändern; Beobachtungen bleiben nicht atomar und Namespace-lokal.
