# Zentrale Protokollierung

Lokale Protokolle allein sind nach einer Kompromittierung nicht vertrauenswürdig. `inf01` sendet deshalb ausgehend an einen separaten Logserver. Der Server darf keine Administrationsverbindung zurück zu `inf01` benötigen.

## Entscheidung

- `journal-upload`: bevorzugt für einen reinen Debian/systemd-Logserver; strukturierte Journalfelder bleiben erhalten.
- `rsyslog` mit RELP/TLS: bevorzugt für eine spätere heterogene Umgebung mit OPNsense, Switches und anderen Syslog-Geräten.

UDP/514 und unverschlüsseltes TCP sind ausgeschlossen. Die Beispielwerte für `mon01` sind Reservierungen, keine Behauptung, dass dieser Host bereits existiert.

```bash
sudo install -m 0600 config/logging.example.json /root/sasd-site/logging.json
sudoedit /root/sasd-site/logging.json
python3 sasd_logging.py validate --config /root/sasd-site/logging.json
python3 sasd_logging.py render --config /root/sasd-site/logging.json \
  --output-dir local/logging-rendered
```

Für `journal-upload` wird auf Client und Server das Debian-Paket `systemd-journal-remote` benötigt. Für rsyslog werden je nach Modus `rsyslog`, `rsyslog-gnutls` und `rsyslog-relp` benötigt. Gerenderte rsyslog-Dateien werden vor Installation mit `rsyslogd -N1` geprüft.

Eine eigene interne Logging-CA signiert je ein Server- und Clientzertifikat. Der CA-Schlüssel bleibt offline. Pi-hole-Webzertifikate werden nicht wiederverwendet. Der Logserver lauscht ausschließlich auf seiner R&D-Adresse und erlaubt den Port nur von registrierten Quelladressen; die gegenseitige Zertifikatsprüfung bleibt die eigentliche Authentifizierung.

Übertragen werden Kernel-, systemd-, SSH-, hostapd-, DHCP-, Firewall-, auditd-, Update-, Health- und Integritätsereignisse. Einzelne Pi-hole-Abfragen werden aus Datenschutzgründen nicht standardmäßig zentralisiert. AIDE/Lynis/rkhunter schreiben nur Zusammenfassungen ins Journal; Vollberichte werden geschützt archiviert.

Auditd-Dateien sind kein automatischer Bestandteil des Journals. Kritische Auditereignisse benötigen einen geprüften auditd-Dispatcher beziehungsweise einen separaten Remote-Audit-Pfad.

Bei Serverausfall bleiben Einträge begrenzt lokal gepuffert. Speichergrenzen verhindern ein volles Root-Dateisystem. Nach Aktivierung wird eine eindeutige Testmeldung erzeugt und ihr Eingang auf dem Server kontrolliert; anschließend wird ein Serverausfall samt Nachlieferung getestet.
