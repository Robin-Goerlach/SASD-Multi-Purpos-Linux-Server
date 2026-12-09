# Zertifikate und DNS-01

Die Pi-hole-Weboberfläche ist intern und wird nicht für eine HTTP-01-Challenge veröffentlicht. Für ein öffentlich vertrauenswürdiges Zertifikat wird DNS-01 verwendet. Dazu muss der autoritative Anbieter von `sasd.de` eine API oder eine delegierte `_acme-challenge`-Zone bereitstellen. Anbieter, API und Berechtigung sind reale Standortdaten und werden nicht geraten.

Der ACME-Client erhält nur das Recht, TXT-Einträge unter `_acme-challenge.pihole.kle.rnd.sasd.de` zu ändern. Token und Accountschlüssel liegen außerhalb von Git. Vor dem Ausrollen erzeugt der Provider-Hook ein kombiniertes PEM-Bundle aus vollständiger Zertifikatskette und privatem Schlüssel.

```bash
sudo python3 sasd_certificate.py check \
  --source /root/sasd-site/pihole-next.pem \
  --domain pihole.kle.rnd.sasd.de

sudo python3 sasd_certificate.py deploy --console \
  --source /root/sasd-site/pihole-next.pem \
  --domain pihole.kle.rnd.sasd.de \
  --target /etc/pihole/tls.pem
```

Das Werkzeug prüft Namen, Mindestrestlaufzeit sowie die Übereinstimmung von Zertifikat und privatem Schlüssel. Das Deployment ist atomar, legt höchstens eine bewusste `.previous`-Sicherung an und lädt `pihole-FTL` neu. Die Sicherung muss nach erfolgreicher Abnahme geschützt archiviert oder bewusst entfernt werden, bevor das nächste Zertifikat ausgerollt wird.

Der Health-Checker warnt vor Ablauf. Nach jedem Wechsel werden Browser-Vertrauen, Name, Kette, DNS, HTTPS und Pi-hole-Administration von einem WLAN-Client geprüft.
