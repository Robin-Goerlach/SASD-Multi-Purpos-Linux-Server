# Überwachung und Fail-closed-Verhalten

`sasd_health.py` ist ein lesender Prüfer. Er kontrolliert Forwarding, Firewalltabelle, Schnittstellen, Bridges, erwartete Ports, SASD-Units, Speicherplatz, Temperatur und Zertifikatslaufzeit. Sein JSON-Bericht enthält keine Passphrasen, Schlüssel oder Prozessumgebungen.

```bash
sudo install -d -m 0700 /var/lib/sasd-security
sudo python3 sasd_health.py --config /root/sasd-site/security.json \
  --output /var/lib/sasd-security/health.json
```

Exitcodes: `0` ist in Ordnung, `1` enthält Warnungen, `2` enthält kritische Abweichungen oder einen Ausführungsfehler.

## Alarmstufen

- Kritisch: Forwarding aktiv, Firewall fehlt, Schnittstelle oder Kernservice fehlt, erwarteter Port fehlt, Zertifikat abgelaufen, Root-Dateisystem über der kritischen Schwelle.
- Warnung: zusätzlicher Listener, bald ablaufendes Zertifikat, hoher Speicherverbrauch oder Temperatur.

Der spätere externe Empfänger alarmiert nach drei fehlenden Minuten-Heartbeats. Ein Ausfall des Logservers stoppt den AP nicht. Eine bestätigte Verletzung einer Netzwerkinvariante kann dagegen Fail-closed auslösen: AP-Ziel an der lokalen Konsole stoppen und das WLAN bis zur Prüfung nicht automatisch neu starten. Automatische Reparatur beliebiger Konfigurationen ist ausdrücklich nicht vorgesehen.

Der Hardware-Watchdog wird erst nach Prüfung von `/dev/watchdog0`, StartLimit und einem kontrollierten Hängertest aktiviert. Mehrere Watchdog-Neustarts führen in einen deaktivierten AP-Zustand statt in eine Endlosschleife.

Zusätzlich werden zentral beobachtet: erfolgreiche SSH-Anmeldungen, hostapd-Abbrüche, DHCP-Pool, Pi-hole-SERVFAIL und Rate-Limits, Zeitsynchronisation, APT-Fehler, erforderliche Neustarts, Kernel-/I/O-Fehler und Unterspannung. WLAN-Jamming lässt sich nicht verhindern; Abbruchspitzen können nur erkannt werden.
