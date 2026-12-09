# Härtung des Infrastrukturservers

Diese Stufe ergänzt den isolierten Access Point. Sie wird erst nach einer erfolgreichen AP- und Pi-hole-Abnahme aktiviert. `sasd_security.py` verändert das Ziel nicht selbst, sondern validiert ein Inventar, prüft Pakete und rendert überprüfbare Dateien in ein Staging-Verzeichnis.

## Bedrohungsmodell

Berücksichtigt werden Funkteilnehmer, ein kompromittierter WLAN-Client, Geräte am Ethernet-Uplink, gestohlene SSH-Schlüssel, verwundbare Netzwerkdienste, Konfigurationsdrift, ein manipuliertes Bootmedium sowie Ausfälle von SD-Karte, Stromversorgung oder Systemzeit. Der Rechner bleibt ein Host und wird nicht zum Router: kein NAT, keine Bridge und kein Forwarding.

## Vorbereitung

```bash
sudo apt install --no-install-recommends apparmor apparmor-utils auditd aide \
  debsums debsecan debian-security-support needrestart

sudo install -d -m 0700 /root/sasd-site
sudo install -m 0600 config/security.example.json /root/sasd-site/security.json
sudoedit /root/sasd-site/security.json

python3 sasd_security.py validate --config config/security.example.json
sudo python3 sasd_security.py check --config /root/sasd-site/security.json
python3 sasd_security.py render --config config/security.example.json \
  --output-dir local/security-rendered
```

Das Rendering enthält sysctl-, journald- und auditd-Regeln, vorsichtige systemd-Drop-ins sowie Health- und Integritätstimer. Codex vergleicht jeden gerenderten Wert mit dem Zielsystem. Die systemd-Drop-ins müssen mit `systemd-analyze verify` und einem Neustarttest geprüft werden, bevor sie nach `/etc/systemd/system/` übernommen werden. SSH erhält absichtlich weniger Einschränkungen, da PAM, Benutzerwechsel und Sitzungen funktionieren müssen.

Die Pfadzuordnung des Staging-Verzeichnisses ist ausdrücklich:

| Gerendert | Ziel | Modus |
| --- | --- | --- |
| `security/security.json` | `/etc/sasd-security/security.json` | 0600 |
| `libexec/sasd-health` | `/usr/local/libexec/sasd-health` | 0755 |
| `libexec/sasd-integrity` | `/usr/local/libexec/sasd-integrity` | 0755 |
| `sysctl/*.conf` | `/etc/sysctl.d/` | 0644 |
| `journald/*.conf` | `/etc/systemd/journald.conf.d/` | 0644 |
| `audit/*.rules` | `/etc/audit/rules.d/` | 0600 |
| `systemd/*.service`, `*.timer` | `/etc/systemd/system/` | 0644 |
| `systemd/drop-ins/UNIT.d/*.conf` | `/etc/systemd/system/UNIT.d/` | 0644 |

Codex legt vor jeder Übernahme eine root-lesbare Sicherung vorhandener gleichnamiger Dateien an. Danach werden `sysctl --system`, `augenrules --check`, `systemd-analyze verify`, `systemctl daemon-reload` und zuerst manuelle Einzelläufe ausgeführt. Timer werden erst nach erfolgreichen Einzelläufen aktiviert. Das Rendering selbst besitzt absichtlich kein pauschales `apply`, weil Härtungs-Drop-ins auf der realen Treiber-, PAM- und Pi-hole-Version getestet werden müssen.

## AppArmor

Vorhandene Profile zuerst mit `aa-status` prüfen. Neue Profile beginnen im Complain-Modus. AP-Start, DHCP-Lease, SSH, Pi-hole, Updates, Zertifikatswechsel und Rückbau werden getestet; erst danach darf ein Profil einzeln in den Enforce-Modus wechseln. AppArmor-Ablehnungen werden zentral protokolliert.

## SSH-Rollen

Das Grundprofil erlaubt nur einen Administrator. Sobald `ssh_jump_targets` gesetzt werden, verlangt das Inventar ein zweites Konto ohne sudo und interaktive Shell. Es erhält einen eigenen Schlüssel, `AllowTcpForwarding local`, `PermitOpen` nur zu freigegebenen IP-Adressen auf Port 22 und kein Agent-, X11-, Tunnel- oder Remote-Forwarding. Das Administrationskonto erhält kein TCP-Forwarding. Eine normale Administratorshell kann weiterhin selbst ausgehende Programme starten und bleibt deshalb ausschließlich einem voll berechtigten Administrator vorbehalten.

## WLAN

Das vorhandene WPA2-CCMP-Profil bleibt die kompatible Basis. WPA3-SAE mit verpflichtenden Protected Management Frames wird nur aktiviert, wenn WLAN-Karte, Treiber und Arbeitslaptop es in einer getrennten Abnahme zuverlässig unterstützen. WPS bleibt aus; eine versteckte SSID ist keine Sicherheitsmaßnahme. Für mehrere voneinander widerrufbare Geräte ist später EAP-TLS eine eigene Ausbaustufe.

## Grenzen und bewusst nicht aktivierte Werkzeuge

Fail2ban kann als Zusatz einzelne wiederholte Anmeldeversuche bremsen, ist bei Schlüsselpflicht und enger Firewall aber keine Hauptschutzschicht. Es erkennt weder gestohlene Schlüssel noch Dienstlücken, DNS-Missbrauch oder Konfigurationsdrift. CrowdSec, Suricata und schwere SIEM-Komponenten werden nicht auf `inf01` installiert; der Host routet keinen Clientverkehr und soll klein bleiben.

Eine ausgehende Default-Drop-Firewall ist vorbereitetes Ziel, aber noch nicht gerendert: DNS-Upstream, NTP, Debian-/Pi-hole-Updates, Logserver und Backupziel müssen zuerst real feststehen. Bis dahin wird keine scheinpräzise Egress-Regel erzeugt, die Updates blockiert oder einen erfundenen Endpunkt freigibt.

## Abnahme

- `sysctl` zeigt Forwarding und Redirects im Sollzustand.
- `systemd-analyze security` wird für jede SASD-Unit archiviert.
- `aa-status` zeigt nur getestete Enforce-Profile.
- AP, DHCP, DNS, SSH und HTTPS funktionieren nach Neustart.
- WLAN- und Ethernet-Portscan zeigen ausschließlich geplante Dienste.
- Rückbau und lokale Konsolenerreichbarkeit sind getestet.
