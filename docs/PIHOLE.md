# Pi-hole als DNS-Dienst für das SASD-R&D-WLAN

Pi-hole ist eine Software-Suite für ein vorhandenes Linux. Diese Ausbaustufe installiert keine eigene Distribution und bildet Pi-hole nicht nach. Der offizielle Installer bringt `pihole-FTL`, Weboberfläche, Filterdatenbank und Werkzeuge in das laufende Debian ein. `sasd_pihole.py` übernimmt danach ausschließlich die SASD-spezifische Konfiguration.

## 1. Aufgabenverteilung

| Komponente | Aufgabe |
| --- | --- |
| `hostapd` | WLAN-Access-Point |
| `sasd-dhcp.service` | DHCP nur auf `wlan0`, ohne DNS-Funktion |
| `pihole-FTL.service` | DNS, lokale Einträge, Filterung und HTTPS-Weboberfläche |
| nftables | DNS und HTTPS nur aus dem WLAN zulassen |

Pi-hole-DHCP bleibt deaktiviert. Der bereits isolierte DHCP-Dienst verteilt `192.168.21.1` als DNS-Server. Das WLAN erhält weiterhin kein Standardgateway. Pi-hole kann öffentliche Namen über seinen kabelgebundenen Uplink auflösen, die WLAN-Clients erhalten dadurch allein noch keinen Internetzugang.

## 2. AP-Profil vorbereiten

Für eine neue Installation das Pi-hole-fähige AP-Beispiel verwenden:

```bash
sudo install -d -m 0700 /root/sasd-site
sudo install -m 0600 config/site.pihole.example.json /root/sasd-site/site.json
sudoedit /root/sasd-site/site.json
```

Es ergänzt gegenüber dem isolierten Grundprofil:

```json
"wlan_dns_server": "192.168.21.1",
"wlan_admin_https_port": 8443
```

Dadurch verteilt DHCP die AP-Adresse als DNS-Server. Die Firewall erlaubt aus `192.168.21.0/24` DNS auf TCP/UDP 53 und die HTTPS-Verwaltung auf TCP 8443. Am Kabel werden diese eingehenden Ports nicht freigegeben.

Wenn das Grundprofil bereits aktiv ist, muss es für die Änderung an der lokalen Konsole kontrolliert zurückgebaut und mit dem Pi-hole-fähigen Inventar neu angewendet werden. Dabei wird das WLAN kurzzeitig unterbrochen:

```bash
sudo python3 sasd_ap.py rollback --console
sudo python3 sasd_ap.py check \
  --site /root/sasd-site/site.json \
  --passphrase-file /root/sasd-site/wifi.pass
sudo python3 sasd_ap.py apply --console \
  --site /root/sasd-site/site.json \
  --passphrase-file /root/sasd-site/wifi.pass
```

## 3. Offizielles Pi-hole installieren

Der Pi braucht dafür über `eth0` funktionierende Paketquellen, DNS-Auflösung und eine korrekte Systemzeit. Lade den offiziellen Installer zunächst lesbar herunter. Verwende keine unkontrollierte Pipe in eine Root-Shell.

```bash
sudo install -d -m 0755 /usr/local/src
cd /usr/local/src
sudo git clone --depth 1 https://github.com/pi-hole/pi-hole.git Pi-hole
sudo git -C Pi-hole rev-parse HEAD | sudo tee /root/sasd-site/pihole-installer.commit
sudo less "Pi-hole/automated install/basic-install.sh"
sudo bash "Pi-hole/automated install/basic-install.sh"
```

Im Installer gelten diese Entscheidungen:

- `wlan0` als Pi-hole-Schnittstelle auswählen.
- Die bereits aktive statische Adresse `192.168.21.1` beibehalten.
- Weboberfläche installieren.
- Pi-hole-DHCP nicht aktivieren.
- Einen vorläufigen Upstream wählen. Das SASD-Inventar setzt ihn anschließend deklarativ.

Der Installer darf einen selbst signierten TLS-Schlüssel erzeugen. Die AP-Firewall sperrt DNS und Webzugriff von `eth0` auch während der anschließenden Konfiguration.

## 4. SASD-Inventar anpassen

```bash
sudo install -m 0600 config/pihole.example.json /root/sasd-site/pihole.json
sudoedit /root/sasd-site/pihole.json
```

Das Beispiel enthält:

- FRITZ!Box `192.168.20.254` als vorläufigen Upstream-DNS,
- `pihole.kle.rnd.sasd.de` als Web-Domain,
- `inf01`, `rndpc01` und `fritz01` als lokale DNS-Namen,
- `dns.kle.rnd.sasd.de` und `jump.kle.rnd.sasd.de` als CNAME-Aliase.

Nur tatsächlich vorhandene Geräte eintragen. Das Inventar enthält keine Passwörter, privaten Schlüssel oder DNS-API-Zugangsdaten. Für lokale A/PTR-Zuordnung steht der wichtigste Name eines Gerätes in dessen `names`-Liste an erster Stelle.

## 5. Prüfen und aktivieren

```bash
python3 sasd_pihole.py validate --site config/pihole.example.json

sudo python3 sasd_pihole.py check \
  --site /root/sasd-site/pihole.json

sudo python3 sasd_pihole.py apply --console \
  --site /root/sasd-site/pihole.json

sudo python3 sasd_pihole.py verify \
  --site /root/sasd-site/pihole.json
```

`apply` sichert die vorhandene `/etc/pihole/pihole.toml`, setzt ausschließlich dokumentierte Pi-hole-v6-Konfigurationswerte und bindet `pihole-FTL` an den Lebenszyklus der WLAN-Adresse. Bei einem erkennbaren Fehler wird die ursprüngliche Pi-hole-Konfiguration wiederhergestellt.

Konfiguriert werden unter anderem:

```text
DNS-Schnittstelle    wlan0
DNS-Modus            BIND
DNS-Port             192.168.21.1:53 TCP/UDP
Pi-hole-DHCP         aus
Weboberfläche        192.168.21.1:8443 HTTPS
Web-ACL              localhost und 192.168.21.0/24
Lokale Domain        kle.rnd.sasd.de
```

## 6. Abnahme vom WLAN-Client

Nach einer neuen DHCP-Lease muss der Client `192.168.21.1` als DNS-Server anzeigen. Unter Windows:

```powershell
ipconfig /all
nslookup inf01.kle.rnd.sasd.de 192.168.21.1
nslookup pihole.kle.rnd.sasd.de 192.168.21.1
```

Beide Namen müssen `192.168.21.1` liefern. Die Weboberfläche ist zunächst mit dem selbst signierten Pi-hole-Zertifikat erreichbar:

```text
https://pihole.kle.rnd.sasd.de:8443/admin/
```

Zusätzlich am Pi prüfen:

```bash
sudo python3 sasd_pihole.py status
sudo ss -lntup '( sport = :53 or sport = :8443 )'
sudo journalctl -b --no-pager -u pihole-FTL
```

Anschließend neu starten und DNS, HTTPS, DHCP, SSH und die fehlende Weiterleitung zwischen WLAN und LAN erneut prüfen.

## 7. Let’s Encrypt

Für `pihole.kle.rnd.sasd.de` ist eine DNS-01-Challenge vorgesehen. `inf01` braucht dafür keine öffentliche Webfreigabe. Der öffentliche autoritative DNS-Anbieter für `sasd.de` muss den temporären TXT-Eintrag unter `_acme-challenge.pihole.kle.rnd.sasd.de` bereitstellen. Der lokale Pi-hole-Eintrag zeigt weiterhin auf `192.168.21.1`.

Die konkrete ACME-Automatisierung hängt von der API des DNS-Anbieters ab und ist deshalb noch nicht festgelegt. Verwende eingeschränkte API-Zugangsdaten oder delegiere `_acme-challenge` an eine separate Validierungszone. Zugangsdaten gehören nicht in dieses Repository.

Pi-hole erwartet für `webserver.tls.cert` eine PEM-Datei, die Zertifikatskette und privaten Schlüssel enthält. Der anbieterunabhängige Deploy-Hook ersetzt sie atomar mit für den Benutzer `pihole` lesbaren Rechten und lädt anschließend `pihole-FTL` neu. Vorher werden Zertifikatsname, Gültigkeit und Übereinstimmung von öffentlichem und privatem Schlüssel geprüft.

Der anbieterunabhängige Prüf- und Deploy-Teil ist in [CERTIFICATES.md](CERTIFICATES.md) und `sasd_certificate.py` umgesetzt. Offen bleibt ausschließlich die anbieterspezifische Erzeugung des DNS-01-TXT-Eintrags.

## 8. Rückbau

Zuerst das AP-Grundprofil ohne DNS-Verteilung wieder aktivieren. So erhalten neue WLAN-Leases keinen stillgelegten DNS-Server. Anschließend die SASD-Pi-hole-Konfiguration entfernen:

```bash
sudo python3 sasd_pihole.py rollback --console
```

Der Rückbau stellt die vor der SASD-Integration gesicherte `pihole.toml` wieder her, entfernt die systemd-Abhängigkeit und startet `pihole-FTL` mit seiner vorherigen Konfiguration. Die Pi-hole-Software und ihre Daten bleiben installiert. Eine vollständige Deinstallation erfolgt nur bewusst mit dem offiziellen Pi-hole-Werkzeug.

## Referenzen

- [Offizielle Pi-hole-Installation](https://docs.pi-hole.net/main/basic-install/)
- [Pi-hole-Voraussetzungen und Ports](https://docs.pi-hole.net/main/prerequisites/)
- [Pi-hole-FTL-Konfiguration](https://docs.pi-hole.net/ftldns/configfile/)
- [Pi-hole-TLS-Konfiguration](https://docs.pi-hole.net/api/tls/)
- [Let’s Encrypt DNS-01](https://letsencrypt.org/docs/challenge-types/)
