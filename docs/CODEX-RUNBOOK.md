# Codex-Runbook nach dem Klonen

Dieses Runbook macht aus dem Repository einen sicheren Einstiegspunkt für Codex auf `inf01.kle.rnd.sasd.de`. Die Root-Datei `AGENTS.md` wird von Codex als Arbeitsanweisung gelesen. `codex-start.sh` prüft den Repository-Stand und erstellt anschließend eine rein lesende Bestandsaufnahme des Rechners.

## 1. Repository klonen und Codex starten

```bash
git clone https://github.com/Robin-Goerlach/SASD-Multi-Purpos-Linux-Server.git
cd SASD-Multi-Purpos-Linux-Server
./codex-start.sh
codex
```

Geeigneter erster Auftrag an Codex:

```text
Lies AGENTS.md und docs/CODEX-RUNBOOK.md vollständig. Werte
local/host-facts.json aus. Prüfe zuerst nur lesend, ob dieser Rechner für das
SASD-AP-Profil mit Pi-hole geeignet ist. Nenne Abweichungen und arbeite danach
die zulässigen Vorbereitungsschritte ab. apply und rollback dürfen ausschließlich
an der lokalen Konsole ausgeführt werden.
```

## 2. Bedeutung der Bestandsaufnahme

`sasd_host_inventory.py` sammelt keine Umgebungsvariablen, MAC-Adressen, Passwörter, privaten Schlüssel oder WLAN-Passphrasen. Erfasst werden nur die für die Planung benötigten Fakten:

- Debian-Version, Kernel, Rechner- und Modellbezeichnung,
- Schnittstellen und IP-Adressen,
- IPv4- und IPv6-Routen,
- WLAN-Schnittstellen, AP-Fähigkeit und verfügbare Funkkanäle,
- aktives Forwarding, vorhandene nftables-Tabellen und belegte Ports,
- relevante systemd-Dienste und installierte Debian-Pakete,
- Git-Commit und Sauberkeit des Arbeitsbaums.

Die Datei liegt unter `local/` und wird durch `.gitignore` ausgeschlossen. Sie darf nicht committed werden.

Die Klassifikation in der JSON-Datei ist eine Orientierung. Sie erteilt keine Freigabe für Änderungen. Vor einer Installation muss Codex die Rohdaten prüfen, insbesondere Schnittstellennamen, Funkfähigkeit, Routing, konkurrierende Dienste und bestehende Firewallregeln.

## 3. Sollzustand der ersten vollständigen Ausbaustufe

| Bereich | Sollwert |
| --- | --- |
| Hostname | `inf01.kle.rnd.sasd.de` |
| Kabel | vorhandener Uplink über `eth0` in `192.168.20.0/24` |
| WLAN | `wlan0`, SSID `SASD-RND`, AP-Modus |
| WLAN-Adresse | `192.168.21.1/24` |
| WLAN-DHCP | `192.168.21.100–149` |
| Standardgateway im WLAN | keines |
| DNS im WLAN | Pi-hole auf `192.168.21.1:53` |
| Pi-hole-Weboberfläche | `192.168.21.1:8443`, nur aus dem WLAN |
| Routing/NAT/Bridge | ausgeschaltet |
| Administration | SSH-Schlüssel, kein Passwort und kein Root-Login |

Diese Beispielwerte müssen mit der tatsächlichen Hardware und den vorhandenen Netzen abgeglichen werden. Eine Überschneidung des WLAN-Netzes mit einem Netz des Laptops oder Uplinks ist ein Blocker.

## 4. Arbeitsreihenfolge für Codex

1. `AGENTS.md`, `README.md`, `docs/INSTALLATION.md` und bei gewünschtem DNS `docs/PIHOLE.md` lesen.
2. Tests und Bestandsaufnahme ausführen:

   ```bash
   ./codex-start.sh
   ```

3. `local/host-facts.json` auswerten. Fehlende Programme dürfen in diesem Schritt noch nicht stillschweigend installiert werden.
4. Feststellen, ob Codex auf dem Zielserver oder auf einer Entwicklungsmaschine läuft. Außerhalb eines Debian-systemd-Zielhosts nur Inventare generieren und Tests ausführen.
5. Für den Zielserver lokale Inventare aus den Beispielen vorbereiten. Geheimnisse bleiben außerhalb des Repositories:

   ```text
   /root/sasd-site/site.json
   /root/sasd-site/pihole.json
   /root/sasd-site/wifi.pass
   ```

6. Öffentlichen SSH-Schlüssel und SSH-Hostschlüsselfingerabdruck an der Konsole prüfen.
7. Mit `validate` zunächst nur das Inventar prüfen.
8. Benötigte Debian-Pakete nach dem Installationshandbuch installieren und anschließend `check` ausführen.
9. `apply --console` nur bei tatsächlich verfügbarer lokaler Rückfallkonsole ausführen.
10. Client-Abnahme, Journalprüfung und Neustartabnahme vollständig durchführen.
11. Danach die getrennten Sicherheitsstufen aus `HARDENING.md`, `INTEGRITY.md`, `MONITORING.md` und `CENTRAL-LOGGING.md` vorbereiten. Gerenderte Dateien zunächst unter `local/` prüfen; keine fremden `/etc`-Dateien überschreiben.

## 5. Wann Codex anhalten muss

Codex nimmt keine Netzänderung vor, wenn mindestens einer dieser Punkte ungeklärt ist:

- `eth0` oder `wlan0` existiert nicht oder bezeichnet ein anderes Gerät,
- der WLAN-Treiber meldet keinen AP-Modus,
- `192.168.21.0/24` überschneidet sich mit einer bestehenden Route,
- Forwarding, eine fremde Firewall oder ein anderer DHCP-/SSH-Dienst ist aktiv,
- der vorgesehene Administrator besitzt noch keinen geprüften öffentlichen SSH-Schlüssel,
- die lokale Konsole ist für Aktivierung und Rückbau nicht verfügbar,
- das Zielsystem erfüllt die unterstützte Debian-/Raspberry-Pi-OS-Basis nicht.

Codex beschreibt dann den konkreten Befund und die notwendige Entscheidung. Es deaktiviert keine unbekannten Bestandsdienste auf Verdacht.

## 6. Profile auswählen

Für den isolierten Access Point ohne DNS:

```text
config/site.example.json
```

Für Access Point, WLAN-DHCP und Pi-hole-DNS:

```text
config/site.pihole.example.json
config/pihole.example.json
```

Pi-hole wird erst nach dem funktionsfähigen AP installiert. Das offizielle Pi-hole-Projekt liefert die Software. `sasd_pihole.py` übernimmt danach die SASD-spezifische Bindung, lokale DNS-Einträge, HTTPS-Port, Dienstreihenfolge, Prüfung und Rückbausicherung.

## 7. Abschlussbericht von Codex

Der Abschlussbericht nennt mindestens:

- verwendeten Git-Commit,
- Betriebssystem, Pi-Modell und erkannte Schnittstellen,
- tatsächlich verwendete IP-Bereiche und Ports,
- installierte und gestartete Dienste,
- Ergebnisse von `check`, `verify`, Client- und Neustartabnahme,
- bewusst noch nicht aktivierte Funktionen,
- offene Hardware- oder DNS-Anbieterprüfungen.

Eine erfolgreiche Skriptausführung allein gilt nicht als vollständige Abnahme.

## 8. Sicherheitsstufen nach der AP-Abnahme

```bash
python3 sasd_security.py validate --config config/security.example.json
python3 sasd_security.py render --config config/security.example.json \
  --output-dir local/security-rendered

python3 sasd_logging.py validate --config config/logging.example.json
python3 sasd_logging.py render --config config/logging.example.json \
  --output-dir local/logging-rendered
```

Die Beispielwerte für `mon01`, Zertifikate und Scanpfade sind vor Ort zu bestätigen. `render` verändert das Zielsystem nicht. Codex vergleicht die Dateien mit Betriebssystemversion, Paketen und Dienstbedarf, prüft Units und Syntax und installiert sie anschließend kontrolliert an der lokalen Konsole. Ein Sicherheitsbericht nennt ausdrücklich jede nur gerenderte, noch nicht aktivierte Maßnahme.
