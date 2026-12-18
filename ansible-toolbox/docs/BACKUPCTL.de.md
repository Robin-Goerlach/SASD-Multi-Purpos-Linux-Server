<!-- Deutsche Übersetzung von BACKUPCTL.md; Quellstand: ab457c48bfa278291738f3088df96c8889c38704. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# backupctl 0.13.0 – aufgezeichnete Backup- und Wiederherstellungsnachweise

Rein lesender Diagnoseclient. Keine Repository-Verbindung, Passwörter, Backup-Ausführung, Wiederherstellung, Prune-Bereinigung, Unlock, Aufbewahrungsänderung oder automatische Verifikationsaufgabe. Bestehendes sasd_backup.py bleibt der eigentliche Restic-Runner. Keine neue Abhängigkeit. Ein separater vertrauenswürdiger Publisher ist erforderlich; kein Publisher wird automatisch installiert oder zeitgesteuert ausgeführt.

    backupctl status -g lab01
    backupctl age -g lab01 --job lab-system
    backupctl verify-age -g lab01 --max-hours 48 --job lab-system
    backupctl restore-status -g lab01 --format json

| Kommando | Zurückgegebene Nachweise |
| --- | --- |
| status | letzter Backup-Versuch, letzter Erfolg, Prüf- und Wiederherstellungsnachweise |
| age | Alter des letzten aufgezeichneten erfolgreichen Backups |
| history | begrenzte chronologisch aufgezeichnete Historie |
| errors | fehlgeschlagene/partielle Ereignisse mit festen Fehlerkategorien |
| capacity | zuletzt gemeldete Kapazität und Alter, null falls fehlend |
| repositories | undurchsichtige Repository-IDs, keine URLs oder Zugangsdaten |
| verify | letzte aufgezeichnete Integritätsprüfung, keine Live-Prüfung |
| restore-status | letzter aufgezeichneter Wiederherstellungstest und Übereinstimmung der Snapshot-ID |
| verify-age | explizite Altersprüfung des jüngsten erfolgreichen Backups, Erfolg des jüngsten Versuchs und Aktualität der Veröffentlichung |

Alle verwenden denselben festen Bericht auf dem gewählten Host:
 /var/lib/sasd-backup-evidence/status.json.
Der Bericht und sein unmittelbares Verzeichnis müssen root gehören; das Verzeichnis darf nicht durch Gruppe/andere beschreibbar sein, die Datei muss regulär sein, genau einen Hardlink besitzen, darf kein Symlink, nicht für andere zugänglich oder durch die Gruppe beschreibbar sein. Maximal 256 KiB. Empfohlen: Verzeichnis 0750 und Bericht 0640, dedizierte freigegebene Leser. Kein pauschales sudo und keine Änderung der Berechtigungen privater Backup-Konfigurationen/Berichte. Der Leser verwendet festen zielseitigen Python-Code und keinen Aufruferpfad. Keine Attestierung der ACLs übergeordneter Verzeichnisse oder der Remote-Host-Integrität; Host und Publisher müssen vertrauenswürdig sein.

## Nachweisvertrag und Veröffentlichung

Siehe examples/backup-evidence.example.json (ausschließlich synthetisch; niemals als tatsächlichen Nachweis bereitstellen). Version 1 akzeptiert bis zu 32 Jobs und 50 aufgezeichnete Ereignisse je Job; chronologische UTC-Zeitpunkte, explizite Ergebnisse success/failed/partial, Snapshot-Identifikatoren, Prüf-/Wiederherstellungsabdeckung (unknown/metadata/subset/full), grobe Fehlerkategorien, optional unabhängig beobachtete Kapazität. Kein Freitext, Ziele, Pfade, Kommandoausgaben, Zugangsdaten oder beliebige Felder. Identifikatoren sind nicht geheime Aliase; keine Zugangsdaten darin kodieren.
Eine erfolgreiche Wiederherstellung erfordert einen Snapshot-Identifikator, aber der Client kann nicht feststellen, ob der Test tatsächlich stattgefunden hat. Fehlende Daten bleiben null/unknown. Ein übereinstimmender Snapshot-Identifikator wird nur gemeldet, wenn eine erfolgreiche aufgezeichnete Wiederherstellung zum Zeitpunkt des aufgezeichneten Backups oder danach liegt; selbst dann müssen Umfang und Herkunft bewertet werden. Kurze IDs können kollidieren. Kein Nachweis aktueller Wiederherstellbarkeit, Repository-Aktualität, Authentizität oder Vollständigkeit. Berichtszeitstempel werden mit der UTC-Uhr des Controllers verglichen; eine Veröffentlichung in der Zukunft führt zum Fehler.

Das lokale Hilfsprogramm sasd-backup-evidence validiert eine explizit ausgewählte JSON-Datei oder konvertiert einen älteren erfolgreichen sasd_backup.py-Backup-Bericht mit genau einer intakten Restic-Zusammenfassung einschließlich snapshot_id:

    sasd-backup-evidence validate --file candidate.json > validated.json
    sasd-backup-evidence from-restic --file /path/to/private-backup-report.json \
        --job lab-system --repository-id lab-repository > candidate.json

Konvertierung nur als bereits freigegebener lokaler Backup-Operator auf einer vertrauenswürdigen Installation mit privaten Ausgabedateien (umask 077) durchführen. Dem Remote-Diagnosekonto niemals Lesezugriff auf den privaten Altbericht gewähren. Die Konvertierung erstellt einen Ein-Ereignis-Bericht, keine Zusammenführung der Historie; sie leitet keine Prüfung, Wiederherstellung, fehlgeschlagenen Versuche, vollständige Abdeckung oder Kapazität ab. Altberichte zeichnen ausschließlich erfolgreiche Kommandos auf und können abgeschnittene Ausgaben enthalten. Eine fehlende Zusammenfassung wird zurückgewiesen. Ein vertrauenswürdiger standortspezifischer Publisher muss reale Ereignisse einschließlich Fehlern und Wiederherstellungstests zusammenführen und Aktualisierungen nach Validierung atomar veröffentlichen. Ein veralteter Bericht kann keinen neuen nicht aufgezeichneten Fehler zeigen.
Für eine kontrollierte Installation an der lokalen Konsole den validierten Bericht im freigegebenen Zielverzeichnis mit root-Eigentümerschaft und Modus 0640 vorbereiten und anschließend innerhalb dieses Verzeichnisses atomar umbenennen. Eine bereits freigegebene Lesergruppe verwenden; niemals den Schutz ursprünglicher Backup-Geheimnisse oder Berichte lockern. Keinen neueren Bericht oder Mehr-Job-Bericht mit einem einzelnen konvertierten Ereignis überschreiben. Dieses Inkrement implementiert keinen Historien-Writer oder automatisierten Publisher. Keine root-Kommandos aus einem durch Benutzer beschreibbaren Quellcode-Checkout ausführen.

## Ausführung und Einschränkungen

Geltungsbereichsoptionen vor/nach dem Kommando, ein explizites aktives Ziel, Nicht-root-SSH-Konto, --format json und gemeinsame Exitcodes. Standard-Controller-Frist 30 Sekunden, Remote-Frist 20 Sekunden. Fehlender Bericht oder Berechtigungsfehler ist ein Abfragefehler, kein gesundes Backup. Fehlerhafte Berichte werden zurückgewiesen, ohne den Rohinhalt weiterzugeben. Exitcode 0 bedeutet abgeschlossene Beobachtung; verify-age verlangt zusätzlich einen erfolgreichen letzten aufgezeichneten Backup-Versuch und Alter/Veröffentlichung innerhalb von --max-hours (1..87600). Nicht gemeldete Fehler sind nicht sichtbar. Eine Live-Integritäts-/Wiederherstellungsprüfung, Anbieteradapter für Borg/andere Werkzeuge, Kapazitätserfassung und Aufbewahrungsrichtlinie bleiben getrennte Arbeiten. Restic-spezifische Konvertierung ruft Restic nicht auf und liest keine Passwörter.

Tests: synthetische gültige/ungültige Berichte, veraltete/fehlgeschlagene Fälle, keine Offenlegung roher Ausgaben, festes Register, native lokale Ansible-Testkonstellation mit fehlendem Bericht und Installationslebenszyklus. Tatsächlicher Zugriff auf root-eigene Berichte und Ende-zu-Ende-Abnahme des Backup-Erzeugers, des physischen Ziels sowie der Wiederherstellung stehen weiterhin aus.

## H35 – optionale Kapazitätsanforderung (0.34.0)

    backupctl verify-age -g lab01 --job lab-system --max-hours 48 --min-available-bytes 1073741824

Die optionale positive Mindestgröße in Bytes (1..2^64-1) ergänzt die
bestehende verify-age-Prüfung. Der letzte Sicherungsversuch muss erfolgreich
sein; Backup, Veröffentlichung und Kapazitätsmessung dürfen nicht älter als
--max-hours sein. Gemeldeter freier Speicher muss mindestens der Grenze
entsprechen; Gesamtkapazität muss positiv sein. Fehlende oder veraltete
Kapazitätsdaten, fehlgeschlagene/partielle Sicherungen und zu wenig Platz
liefern verification_failed / Exitcode 7. Alle ausgewählten Jobs müssen
bestehen; --job beschränkt die Prüfung auf eine exakte ID. Die Ausgabe
enthält Messung, Alter und capacity_requirement_passed. Zeitgrenzen werden
anhand exakter UTC-Zeitdifferenzen geprüft. --dry-run validiert lokal ohne
Zielkontakt. Ohne die Option gilt der bisherige Prüfumfang. Die Daten sind
nur veröffentlichte Nachweise, keine Live-Messung, keine Authentizitäts- oder
Wiederherstellbarkeitsgarantie. Keine Kapazitätserfassung, Sicherung,
Wiederherstellung, Aufbewahrungsänderung oder Löschung.
