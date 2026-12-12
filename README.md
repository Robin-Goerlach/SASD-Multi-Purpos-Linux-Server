# SASD Multi-Purpos Linux Server

> **Archived development snapshot — 12 December 2026.** This branch is retained for historical reference only. The controlled remediation research continues independently at [SASD Controlled Remediation](https://github.com/Robin-Goerlach/SASD-Controlled-Remediation). The active Ansible Operations Toolbox follows its separate original scope in [main](https://github.com/Robin-Goerlach/SASD-Multi-Purpos-Linux-Server/tree/main/ansible-toolbox) after integration. Do not merge this archive into the active toolbox or deploy its experimental recovery code. The original, unchanged archive snapshot is [aaf377e01926](https://github.com/Robin-Goerlach/SASD-Multi-Purpos-Linux-Server/commit/aaf377e019269fb50cc4716478d80d42eef205bc).


Installationsgrundlage für `inf01.kle.rnd.sasd.de`, den Infrastrukturserver des SASD-R&D-Netzes in Kleve. Der erste Ausbau richtet auf einem dedizierten Raspberry Pi mit Debian oder Raspberry Pi OS Lite einen abgesicherten WLAN-Access-Point ein. Empfohlen wird **Debian 13 (Trixie)**. Für den vorhandenen Pi ist **Debian 12 (Bookworm)** als Einstieg vorgesehen, sofern Betriebssystem und Firmware Sicherheitsupdates erhalten.

## Netzwerkprofil

| Funktion | Vorgabe im Beispiel |
| --- | --- |
| Kabel zum R&D-Switch | `eth0`, vorhandene Konfiguration im Netz `192.168.20.0/24` |
| WLAN | `wlan0`, SSID `SASD-RND`, Deutschland, 2,4 GHz, Kanal 6 |
| Pi im WLAN | `192.168.21.1/24` |
| WLAN-DHCP | `192.168.21.100–149`, Lease 12 Stunden |
| Administration | OpenSSH auf `192.168.21.1:22`, öffentlicher Schlüssel eines vorhandenen Nicht-root-Kontos |
| Optionaler Sprungserver | Explizit eingetragene private IPv4-Ziele am Kabel, jeweils TCP-Port 22 |

Das WLAN bildet ein eigenes Netz. DHCP verteilt weder ein Standardgateway noch einen DNS-Server. Clients verbinden sich mit dem Pi über seine WLAN-IP. Das Kabel lässt sich unabhängig für Updates und Verbindungen des Pi zu R&D-Servern verwenden. Verkehr zwischen Netzschnittstellen wird verworfen. Ein zentraler DNS- und DHCP-Dienst für das **kabelgebundene** R&D-Netz, ein WLAN-Internetzugang und eine spätere Desktop-/Server-Trennung wären eigene Ausbaustufen.

Die optionale zweite Ausbaustufe integriert eine native Pi-hole-v6-Installation. DHCP bleibt bei dem getrennten `dnsmasq`-Dienst. Pi-hole übernimmt DNS, Filterung, lokale Namen und die HTTPS-Verwaltung ausschließlich auf der WLAN-Adresse. Das zugehörige [Pi-hole-Handbuch](docs/PIHOLE.md) beschreibt Installation, Aktivierung, Abnahme, Zertifikate und Rückbau.

Weitere, getrennt aktivierbare Ausbaustufen bereiten [Härtung](docs/HARDENING.md), [Integritätsprüfungen](docs/INTEGRITY.md), [Monitoring](docs/MONITORING.md), [zentrale Protokollierung](docs/CENTRAL-LOGGING.md), [Zertifikate](docs/CERTIFICATES.md) sowie [Backup und Wiederherstellung](docs/BACKUP-RECOVERY.md) vor. Standortabhängige Werte wie Logserver, interne CA, DNS-Provider und Backup-Ziel bleiben Inventardaten außerhalb von Git.

Die WLAN-Konfiguration verwendet WPA2-Personal mit CCMP, optionalen geschützten Management-Frames und Client-Isolation. Die nftables-Regeln lassen am WLAN ausschließlich DHCP, Ping zum Pi und SSH zum Pi zu. Am Kabel sind Antworten auf ausgehende Verbindungen und der für die Adresskonfiguration nötige Verkehr erlaubt. Automatische APT-Updates werden aktiviert, automatische Neustarts bleiben aus.

## Einstieg

Nach dem Klonen kann Codex mit einer getesteten, rein lesenden Bestandsaufnahme beginnen:

```bash
./codex-start.sh
codex
```

Die ausführliche Arbeitsreihenfolge und ein geeigneter Startauftrag stehen im [Codex-Runbook](docs/CODEX-RUNBOOK.md). `AGENTS.md` wird als verbindliche Arbeitsanweisung im Repository mitgeführt.

1. [Installations- und Abnahmehandbuch](docs/INSTALLATION.md) an der lokalen Konsole öffnen.
2. [Beispielinventar](config/site.example.json) kopieren und Schnittstellen, Adressen und Benutzer am echten Pi bestätigen.
3. Das Ziel mit `check` prüfen, anschließend `apply` ausführen und die Abnahme von einem WLAN-Client durchführen.

Für Pi-hole werden das [AP-Profil mit DNS](config/site.pihole.example.json), das [Pi-hole-Inventar](config/pihole.example.json) und `sasd_pihole.py` verwendet. Die Pi-hole-Software selbst stammt unverändert aus dem offiziellen Pi-hole-Projekt.

Für Codex enthält [AGENTS.md](AGENTS.md) die Reihenfolge und die Grenzen der Installation. Die Logik steckt in `sasd_ap.py` und benötigt für die Generierung nur Python 3 und `systemd-escape`. Für die Aktivierung kommen die Debian-Systemprogramme aus dem Handbuch hinzu.

Generierung auf einer Linux-Entwicklungsmaschine prüfen:

```bash
python3 -m unittest discover -s tests -v
```

Sicherheitsinventare und zentrale Protokollierung ohne Zieländerung prüfen:

```bash
python3 sasd_security.py validate --config config/security.example.json
python3 sasd_logging.py validate --config config/logging.example.json
python3 sasd_backup.py validate --config config/backup.example.json
```
