# Integrität, Schwachstellen- und Malwareprüfungen

Die Werkzeuge ergänzen einander; keines beweist allein, dass ein laufendes System sauber ist. Berichte verlassen den Host zeitnah. Bei ernsthaftem Verdacht wird das Bootmedium nicht weiter verändert, sondern offline abgebildet und der Server aus einem bekannten Stand neu aufgebaut.

## Aufgaben

| Werkzeug | Aufgabe | Rhythmus |
| --- | --- | --- |
| AIDE | Dateien und Metadaten gegen saubere Referenz prüfen | täglich |
| debsecan | bekannte Schwachstellen installierter Debian-Pakete | täglich |
| debsums | Paketdateien gegen Debian-Prüfsummen | wöchentlich |
| needrestart | alte Prozesse, Bibliotheken und Kernel nach Updates | nach APT und täglich |
| check-support-status | Pakete mit eingeschränktem Sicherheitssupport | wöchentlich |
| Lynis | Konfigurations- und Härtungsaudit | monatlich/nach Änderungen |
| rkhunter | bekannte Rootkit-Spuren und Auffälligkeiten | wöchentlich |
| chkrootkit | zweite Meinung oder Verdachtsfall | monatlich/bei Verdacht |
| ClamAV | gezielte Signaturprüfung von Eingangsverzeichnissen | wöchentlich |

Optionale Pakete:

```bash
sudo apt install --no-install-recommends lynis rkhunter chkrootkit \
  clamav clamav-freshclam
```

Ein permanenter ClamAV-On-Access-Scanner ist für den AP nicht vorgesehen. Der Host verarbeitet keine Mailanhänge oder Dateifreigaben; ein Daemon würde RAM, I/O und Angriffsfläche erhöhen. Gescannt werden nur die im Sicherheitsinventar freigegebenen Staging-Pfade. Systemdateien werden bei einem Treffer niemals automatisch gelöscht.

## AIDE-Baseline

Die erste Datenbank entsteht ausschließlich nach sauberer Installation und vollständiger Abnahme. Eine Kopie wird schreibgeschützt außerhalb von `inf01` gespeichert. Ein Prüflauf aktualisiert die Baseline niemals automatisch. Nach einer geplanten Änderung werden Differenz, Paketprotokoll und Git-Commit geprüft; erst dann wird eine neue Referenz bewusst freigegeben.

Veränderliche Pi-hole-Datenbanken, Journale, DHCP-Leases, `/proc`, `/sys`, `/dev` und `/run` gehören nicht in die statische Baseline.

## Orchestrator

```bash
sudo python3 sasd_integrity.py \
  --config /root/sasd-site/security.json \
  --output /var/lib/sasd-security/integrity.json

sudo python3 sasd_integrity.py --include-optional \
  --config /root/sasd-site/security.json \
  --output /var/lib/sasd-security/integrity-full.json
```

Nicht installierte optionale Werkzeuge werden als solche gemeldet. Ausgabe und lokale Berichte benötigen Modus 0600. Vollständige Lynis- und Scannerberichte können sensible Systeminformationen enthalten und werden nicht öffentlich committed.
