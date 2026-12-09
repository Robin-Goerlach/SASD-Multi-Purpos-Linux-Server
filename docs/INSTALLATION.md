# Installation und Abnahme auf dem Raspberry Pi

## 1. Debian auswählen und vorbereiten

Bei einer Neuinstallation ein zum konkreten Modell passendes Debian-13-Minimalsystem oder Raspberry Pi OS Lite auf Debian-13-Basis verwenden. Den vorhandenen Bookworm-Pi kann man für diesen Aufbau weiterverwenden. Vor einer Neuinstallation oder einem Versionsupgrade das Bootmedium und vorhandene Konfigurationen sichern. Das AP-Skript installiert und partitioniert kein Betriebssystem.

Installiere zunächst mit Monitor und Tastatur oder serieller Konsole. Das Kabel steckt am R&D-Switch, die WLAN-Karte ist für den AP reserviert. Debian- und gegebenenfalls Raspberry-Pi-Paketquellen passend zur installierten Version kontrollieren. Für Updates und das Herunterladen der Pakete braucht der **Pi selbst** vorübergehend oder dauerhaft eine funktionierende Internetroute und DNS-Auflösung. Wenn dein R&D-Netz aktuell isoliert ist, dafür einen kontrollierten temporären kabelgebundenen Zugang verwenden.

```bash
cat /etc/os-release
ip -br link
ip -br address
ip route
sudo apt update
sudo apt upgrade
sudo apt install --no-install-recommends git python3 iproute2 iw rfkill \
  hostapd dnsmasq-base nftables openssh-server unattended-upgrades
```

Der Paketdienst von OpenSSH kann bereits nach der Installation starten. Das Paket deshalb am dedizierten Pi auf einem vertrauenswürdigen Anschluss installieren. Der eigene SSH-Dienst des Projekts bindet nur an die WLAN-Adresse.

```bash
iw dev
rfkill list
systemctl list-unit-files 'ssh*' 'hostapd*' 'dnsmasq*' 'nftables*'
sudo nft list ruleset
sudo apt-cache policy
```

Als Hostnamen kannst du `inf01.kle.rnd.sasd.de` setzen. Bei einer Namensänderung den lokalen Eintrag in `/etc/hosts` passend zu Voll- und Kurzname aktualisieren. Der Hostname allein erzeugt keinen DNS-Eintrag.

```bash
sudo hostnamectl set-hostname inf01.kle.rnd.sasd.de
```

### WLAN und kollidierende Dienste

- Die WLAN-Karte muss für `iw` sichtbar sein und AP-Modus anbieten. Das Funkland muss dem Aufstellort entsprechen. Wenn das System WLAN sperrt, Ursache mit `rfkill list` prüfen und nur die vom Pi für den AP vorgesehene WLAN-Sperre aufheben. Das Beispiel setzt das Funkland `DE` im hostapd-Profil.
- NetworkManager darf das Kabel weiter betreuen. Beim ersten Setzen des Profils eine bestehende **WLAN**-Verbindung trennen und deren automatische Wiederverbindung für diesen Adapter ausschalten. Das Projekt legt anschließend für genau diese WLAN-Schnittstelle eine Unmanaged-Regel an.
- Bei systemd-networkd den WLAN-Adapter bereits vor `check` von allgemeinen `.network`-Matches ausnehmen. Bei ifupdown dessen WLAN-Eintrag aus der Schnittstellenkonfiguration entfernen. Ein eigenständiges `dhcpcd.service` ist in diesem Profil nicht unterstützt. Der Vorabtest prüft außerdem nach bereits belegten DHCP-/SSH-Ports und einem belegten oder überlappenden AP-Netz.
- Der Pi ist für dieses Profil ein dedizierter Host. `check` erwartet kein aktives bestehendes Firewall-Regelwerk und kein Forwarding. Ein vorkonfiguriertes Firewall-Konzept erst bewerten, bevor du den Pi für dieses Profil freigibst.
- Falls die Debian-Standarddienste für SSH aktiv oder für den Start aktiviert sind, schalte sie für den **dedizierten** Pi an der lokalen Konsole ab. Deren Zustand dokumentieren, falls er beim vollständigen Wiederherstellen gebraucht wird. Die Paketdienste für hostapd oder nftables genauso behandeln, wenn sie in der Bestandsaufnahme als aktiv oder aktiviert auftauchen.

```bash
# Nur ausführen, wenn die jeweilige Unit vorhanden ist und ersetzt werden soll.
sudo systemctl disable --now ssh.socket
sudo systemctl disable --now ssh.service
```

## 2. Schlüssel, Inventar und WLAN-Passphrase anlegen

Lege für das im Inventar eingetragene Konto einen **öffentlichen** SSH-Schlüssel in dessen `~/.ssh/authorized_keys` ab. Verwende Modus 0700 für `~/.ssh` und 0600 für `authorized_keys`, jeweils im Eigentum dieses Kontos. Der private Schlüssel verbleibt auf dem Laptop. Hostschlüssel des Pi und den Ed25519-Fingerabdruck an der Konsole prüfen.

```bash
sudo ssh-keygen -A
ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
git clone https://github.com/Robin-Goerlach/SASD-Multi-Purpos-Linux-Server.git
cd SASD-Multi-Purpos-Linux-Server
sudo install -d -m 0700 /root/sasd-site
sudo install -m 0600 config/site.example.json /root/sasd-site/site.json
sudoedit /root/sasd-site/site.json
sudo sh -c 'umask 077; set -C; openssl rand -hex 24 > /root/sasd-site/wifi.pass'
```

Passe mindestens Benutzernamen und Schnittstellennamen an. Prüfe, dass das WLAN-Netz sich weder am Pi noch am Laptop mit einem bestehenden Netz überschneidet. Den Kanal bei Bedarf an den Aufstellort anpassen. Teile die Passphrase lokal mit den berechtigten WLAN-Nutzern. Auch der aus der Passphrase abgeleitete Schlüssel in `/etc/sasd-ap/hostapd.conf` ist geheim. Die optionalen Felder `wlan_dns_server` und `wlan_admin_https_port` bleiben für das isolierte Grundprofil auf `null`. Für Pi-hole gilt anschließend [PIHOLE.md](PIHOLE.md).

Optional `ssh_jump_targets` im Inventar mit den tatsächlich berechtigten IPv4-Zieladressen füllen. Dafür ist zwingend ein separates `jump_user` mit eigenem öffentlichen Schlüssel, ohne sudo und mit `/usr/sbin/nologin` oder `/bin/false` als Shell erforderlich. Das Administrationskonto erhält kein TCP-Forwarding. Beispiel für den bisherigen R&D-Rechner, **wenn dort SSH laufen soll**:

```bash
sudo useradd --create-home --shell /usr/sbin/nologin sasdjump
sudo install -d -o sasdjump -g sasdjump -m 0700 /home/sasdjump/.ssh
sudo install -o sasdjump -g sasdjump -m 0600 /dev/null /home/sasdjump/.ssh/authorized_keys
sudoedit /home/sasdjump/.ssh/authorized_keys
```

```json
"jump_user": "sasdjump",
"ssh_jump_targets": ["192.168.20.251"]
```

Der Pi prüft dabei den Weg zum Ziel über den konfigurierten kabelgebundenen Anschluss. OpenSSH begrenzt das Sprungkonto auf lokales TCP-Forwarding zu den wörtlich angegebenen IP-Adressen und Port 22. Interaktive Sitzungen enden über `ForceCommand /bin/false`. Das Konto bleibt trotzdem nur für ausdrücklich berechtigte Nutzer bestimmt; Zielserver authentifizieren den weitergeleiteten Benutzer weiterhin selbst.

## 3. Prüfen und aktivieren

```bash
sudo python3 sasd_ap.py check --site /root/sasd-site/site.json \
  --passphrase-file /root/sasd-site/wifi.pass
sudo python3 sasd_ap.py apply --console --site /root/sasd-site/site.json \
  --passphrase-file /root/sasd-site/wifi.pass
sudo python3 sasd_ap.py status
```

`check` prüft das Zielsystem sowie nftables- und dnsmasq-Syntax. Bei der Aktivierung prüft OpenSSH seine eigene Konfiguration vor dem Start. Das Skript richtet eine eigene Firewall-Tabelle ein, startet die fünf AP-Dienste und aktiviert den Start beim Booten erst nach erfolgreichen lokalen Dienstprüfungen. Ein erkennbarer Startfehler löst einen Rückbauversuch aus. `--console` dokumentiert, dass lokaler Zugriff besteht. Es ersetzt keine physische Rückfallkonsole.

Für eine unveränderte aktive Konfiguration kann `apply` erneut ausgeführt werden. Für Änderungen an Inventar oder Passphrase zuerst an der Konsole zurückbauen und anschließend neu anwenden. Das unterbricht das WLAN.

## 4. Abnahme

| Prüfen | Sollzustand |
| --- | --- |
| WLAN verbinden | SSID sichtbar, Anmeldung mit der Passphrase funktioniert |
| IPv4-Details am WLAN-Client | Adresse im DHCP-Pool, kein über WLAN empfangenes Standardgateway und kein DNS-Server |
| SSH aus dem WLAN | `ssh robin@192.168.21.1`, Konto ggf. anpassen. Hostschlüssel mit der Konsole vergleichen. |
| SSH-Passwortanmeldung | Server bietet ausschließlich Public-Key-Authentifizierung an |
| Isolierung | Ein zweiter WLAN-Client kann den ersten nicht direkt erreichen. Tests mit aktiver Client-Firewall getrennt bewerten. |
| Schutz am Kabel | Vom R&D-Netz aus ist TCP 22 am Pi nicht erreichbar. Ein DHCP-Verbindungsversuch am Kabel erhält keine Antwort von diesem Pi. |
| Trennung der Netze | Bei einem Client mit nur diesem WLAN kein direkter Zugriff auf R&D-Hosts oder das Internet. Die Kabelverbindung des Pi selbst funktioniert entsprechend ihrer bestehenden Konfiguration. |
| Optionaler Sprung | `ssh -J sasdjump@192.168.21.1 user@192.168.20.251` für ein freigegebenes Ziel. Für einen anderen Host oder Port verweigert OpenSSH den TCP-Sprung. |
| Paketupdates | APT-Timer vorhanden. `sudo unattended-upgrade --dry-run --debug` zeigt erwartete Debian-Sicherheitsquellen und bei Bedarf konfigurierte Herstellerquellen. |
| Neustart | Pi startet mit anliegendem Kabel. WLAN, DHCP und Schlüsselanmeldung nach Neustart erneut prüfen. |

Ein Gerät kann das WLAN als Netzwerk ohne Internet melden. Für die Abnahme WLAN beibehalten, gegebenenfalls andere Netzadapter am **Testclient** trennen. Prüfe DNS, Updates und Systemzeit des Pi getrennt vom WLAN, über seinen vorhandenen Uplink.

```bash
sudo nft list table inet sasd_ap
sudo journalctl -b --no-pager -u sasd-ap-firewall -u sasd-hostapd -u sasd-dhcp -u sasd-sshd
systemctl list-timers 'apt-daily*'
```

## 5. Rückbau an der Konsole

```bash
sudo python3 sasd_ap.py rollback --console
```

Der Rückbau stoppt die AP-Dienste, entfernt ihre Startkonfiguration, die AP-Adresse, die eigene Firewall-Tabelle und die zusätzlich angelegten NetworkManager- und APT-Dateien. Pakete, Leases, Benutzer, SSH-Schlüssel, das externe Inventar und manuelle Vorarbeiten bleiben erhalten. Den zuvor dokumentierten Zustand der Debian-Paketdienste und des WLAN-Adapters bei Bedarf separat wiederherstellen. Nach einem unterbrochenen Installationslauf zuerst `status` und das Journal ansehen, dann mit `rollback` aufräumen. Wenn ein Rückbau fehlschlägt, an der Konsole die gemeldete Ursache beheben und ihn wiederholen.

## 6. Sicherheitsstufen vor dem produktiven Betrieb

Nach erfolgreicher Grundabnahme folgen [Härtung](HARDENING.md), [Integritätsprüfungen](INTEGRITY.md), [Monitoring](MONITORING.md), [zentrale Protokollierung](CENTRAL-LOGGING.md) sowie [Backup und Wiederherstellung](BACKUP-RECOVERY.md). Diese Stufen werden zuerst unter `local/` gerendert und am echten Pi geprüft. Beispielnamen für Log- und Backupserver sind keine aktiven Ziele. Ohne externe Logs, Integritätsbaseline und getestete Wiederherstellung gilt der Host nicht als vollständig produktionsreif.

## Referenzen

- [Debian-Veröffentlichungen und Laufzeiten](https://www.debian.org/releases/)
- [Debians Hinweis zu Bookworm LTS](https://www.debian.org/News/2026/20260712)
- [Debian-Manpage zu dnsmasq](https://manpages.debian.org/trixie/dnsmasq-base/dnsmasq.8.en.html)
- [Debian-Manpage zu sshd_config](https://manpages.debian.org/trixie/openssh-server/sshd_config.5.en.html)
- [NetworkManager.conf](https://networkmanager.pages.freedesktop.org/NetworkManager/NetworkManager/NetworkManager.conf.html)
