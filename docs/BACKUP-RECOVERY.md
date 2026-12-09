# Backup, Wiederherstellung und Incident Response

## Sicherungsumfang

- lokale Inventare unter `/root/sasd-site`, getrennt von Git und verschlüsselt,
- `/etc/sasd-ap` und `/etc/sasd-pihole`,
- Pi-hole-Konfiguration und lokale DNS-Einträge,
- interne Zertifikate und Schlüssel nur in einem gesondert verschlüsselten Geheimnis-Backup,
- AIDE-Referenzdatenbank,
- Paketliste, Git-Commit, Betriebssystem- und Firmwarestand,
- zentrale Logs und Prüfberichte auf dem Logserver.

Das Backup-Ziel und die Verschlüsselung sind noch festzulegen. Das Repository bereitet dafür Restic vor; der Beispielhost `backup01` ist eine Reservierung. Zugangsdaten liegen als systemd-Credentials oder root-lesbare Datei außerhalb des Repositorys. Ein Backup gilt erst nach einem Restore-Test als vorhanden.

```bash
sudo install -m 0600 config/backup.example.json /root/sasd-site/backup.json
sudoedit /root/sasd-site/backup.json
python3 sasd_backup.py validate --config /root/sasd-site/backup.json

sudo python3 sasd_backup.py check --config /root/sasd-site/backup.json
sudo python3 sasd_backup.py backup --config /root/sasd-site/backup.json \
  --output /var/lib/sasd-security/backup.json
sudo python3 sasd_backup.py retention-preview \
  --config /root/sasd-site/backup.json
```

`retention-preview` löscht nichts. Eine tatsächliche Prune-/Forget-Operation ist absichtlich nicht automatisiert. Der initiale Repository-Aufbau und SSH-Hostschlüsselabgleich erfolgen kontrolliert an der Konsole. Die Datenbank `pihole-FTL.db` ist im Beispiel ausgeschlossen, weil sie Abfragehistorie enthält und sich ständig ändert; eine bewusste Datenschutz- und Wiederherstellungsentscheidung kann das ändern.

## Wiederaufbau

1. Neues oder nachweislich gelöschtes Bootmedium verwenden.
2. Unterstütztes Debian minimal installieren und vollständig aktualisieren.
3. Repository klonen und Git-Commit dokumentieren.
4. `codex-start.sh` und Bestandsaufnahme ausführen.
5. AP, Pi-hole, Härtung, Monitoring und Logging stufenweise anwenden.
6. Geheimnisse ausschließlich aus dem verschlüsselten Backup zurückholen.
7. Client-, Neustart-, Logging- und Rückbautests wiederholen.

## Sicherheitsvorfall

Bei AIDE-Abweichung, unbekanntem Listener, unerklärlicher Root-Anmeldung oder Rootkit-Befund:

1. Nicht automatisch „bereinigen“ und keine Baseline aktualisieren.
2. WLAN/AP kontrolliert stoppen; Ethernet je nach Lage trennen.
3. Zeitpunkt und externe Logs sichern.
4. Bootmedium nicht weiter verändern; möglichst blockweise abbilden.
5. Analyse von einem vertrauenswürdigen System aus durchführen.
6. Zugangsdaten und Zertifikate widerrufen beziehungsweise rotieren.
7. `inf01` aus bekanntem Stand neu aufbauen statt einem kompromittierten System weiter zu vertrauen.

Physischer Schutz, hochwertige SD/SSD, stabile Stromversorgung und ein vorbereitetes Ersatzmedium gehören zum Betriebskonzept. LUKS schützt einen unbeaufsichtigt startenden Pi nur mit zusätzlichem sicherem Schlüsselmechanismus; Secure Boot ist eine modellabhängige eigene Ausbaustufe.
