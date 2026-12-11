# Was-wäre-wenn-Katalog

Die in catalog.json registrierten 31 Erstimplementierungen sind vom folgenden Ausbaukatalog zu unterscheiden. Alle Maßnahmen sind einzeln aufrufbar zu konzipieren. D = Diagnose, W = begrenzte Wartung, F = explizite menschliche Freigabe bzw. manuelle Durchführung. Keine automatische Steuerung in dieser Bibliothek.

| Ereignis | Vorzubereitende Werkzeuge | Klasse |
|---|---|---|
| Root voll | Wachstum, Inodes, Mounts, gelöschte offene Dateien, Cachegrößen, Journal, Backup-Spool, Core-Dumps | D |
| /tmp oder /var/tmp voll | Alter/Größe, Mounts, Prozesszuordnung, ausdrücklich freigegebene Anwendungs-Spools | D/F |
| Inodes erschöpft | Verzeichnisse nach Dateianzahl, viele kleine Dateien, Mail-/Cache-Spools | D |
| /var/log wächst | logrotate-Konfiguration prüfen, verantwortlichen Dienst ermitteln, Rotation mit vorher bestätigter Policy | D/F |
| APT/DNF/Zypper-Cache groß | Cache messen; distro-spezifische Downloadcache-Bereinigung | D/W |
| Journal zu groß | Disk usage, Aufbewahrung prüfen, Export und freigegebenes Vacuum; Beweissicherung beachten | D/F |
| Gelöschte offene Dateien | lsof +L1, PID/Unit ermitteln, dienstspezifischer kontrollierter Reload | D/F |
| Dateisystem read-only | Kernelmeldungen, Mountstatus, SMART, RAID; keine automatische Remount-/fsck-Aktion | D/F |
| LVM-Pool voll | lvs, vgs, pvs, thin pool data/metadata; Erweiterungsplan ohne Änderungen | D/F |
| RAID degraded | mdadm, /proc/mdstat, Controllerstatus, Ersatzplan | D/F |
| SMART/NVMe-Fehler | SMART/NVMe-Health, Fehlertrend; keine langen Selbsttests ohne Freigabe | D |
| Hohe CPU-Last | Load pro CPU, vmstat, pidstat, PSI, cgroup, iowait, steal, IRQ | D |
| CPU-intensive Batchjobs | bekannte Unit/cgroup prüfen, temporäres CPUQuota/renice nach Freigabe | D/F |
| RAM knapp | MemAvailable, RSS/PSS, cgroups, Slab, Swap, PSI | D |
| OOM | Kerneljournal, betroffene Unit, Limits, Restart-Policy und Speicherkonfiguration | D/F |
| Swap/Thrashing | si/so, PSI, Swapgeräte, I/O; kein swapoff unter Last | D |
| Prozesse/Zombies zu viele | Elternprozess, PID-Limits, TasksMax, Threads, FD-Limits | D |
| I/O-Latenz | iostat, pidstat -d, PSI, Queue, NFS-Wartezustände | D |
| Übertemperatur | Sensoren, Throttling, Lüfterstatus, Raspi-Unterspannung | D |
| Dienst ausgefallen | Status, Journal, Abhängigkeiten, Konfigurationsprüfung | D |
| Dienst hängt | kontrollierter Healthcheck, StartLimit, Neustart nur benannter und zugelassener Unit | D/F |
| Port belegt | Listener, Unit, Socket-Aktivierung | D |
| Apache/Nginx defekt | configtest, Zertifikate, Listener, Worker/Backends, HTTP-Healthcheck | D |
| PHP-FPM erschöpft | Poolstatus, Queue, slowlog, Limits | D |
| MariaDB/PostgreSQL gestört | lokale Healthchecks, Connections, Locks, Replikation, Platz, Read-only-SQL; keine Query-Kills | D |
| DB-Transaktionslog wächst | WAL/binlog, Replication Slots, Backupstand; keine manuelle Dateilöschung | D/F |
| Container unhealthy | Docker/Podman Status, Health, Ressourcen, begrenzter Logzugriff, kein Docker-Socket für unprivilegierte Diagnose ohne Prüfung | D |
| Container-Storage voll | Images/Volumes zuordnen, Nutzungsanalyse; kein pauschales prune | D/F |
| Container hängt | freigegebener einzelner Container mit App-Healthcheck | F |
| DNS gestört | DNS-Auflösung für erlaubte Testnamen, lokale/Upstream-Resolver, Cache, DNSSEC, Latenz | D |
| DHCP-Pool erschöpft | Lease-Statistik, Pool, Konflikte; keine ungezielte Lease-Löschung | D |
| DNS/Pi-hole ausgefallen | systemd, upstream, FTL, Port 53, DNS-Abfragen | D |
| NFS/CIFS hängt | Mount/Server/Netzstatus mit Timeout, offene Dateien; kein erzwungenes Unmount | D/F |
| Paketverlust / Link down | ip, ethtool, Fehlerzähler, Link, kontrollierte interne Ping-Tests | D |
| Netzwerk langsam | Duplex, MTU, Drops, Retransmits, Interface-Zähler, genehmigter Bandbreitentest | D |
| IP-Konflikt | ARP/Neighbor-Tabelle, DHCP-Leases, lokale Logs | D |
| Route falsch | ip route/rule, Vergleich mit Sollwerten; keine automatische Änderung | D/F |
| WLAN-Abbrüche | hostapd-Status, Treiber, Signal, Clients ohne unnötige personenbezogene Logs | D |
| Zeitabweichung | chrony/timesyncd Offset und Quellen; kein großer Zeitsprung ohne Freigabe | D/F |
| Zertifikat läuft ab | lokale Laufzeit, TLS-Handshake, Chain, Name; Erneuerung nur bestehendes geprüftes ACME-Profil | D/F |
| SSH-Probleme | Listener, sshd -t, Auth-Logs, Hostkey-Fingerprint; keine automatische Firewallöffnung | D |
| Firewallabweichung | nftables-Regelsatz und Sollvergleich; Änderungen gemäß Root-AGENTS nur mit Konsole | D/F |
| Integritätsalarm | Status, unabhängige Baseline, Zeitstempel, Beweissicherung; kein automatisches Akzeptieren | D |
| Sicherheitsvorfall | gezielte, datenschutzgerechte Erfassung; keine Logbereinigung/Restart zur Spurenvernichtung | D/F |
| Updates fehlgeschlagen | Paketstatus, Locks, Repository-Konfiguration, TLS, letzter Lauf; keine Lockdateien löschen | D |
| Reboot erforderlich | Kernel-/Paketstatus, Uptime, Dienstabhängigkeiten; Wartungsfreigabe | D/F |
| Backup ausgefallen | letzter Erfolg, Exitcode, Repository erreichbar, Retention-Preview, Restore-Test | D |
| Backup-Ziel voll | Kapazität, Aufbewahrungsvorschau, verifizierter Restore; Prune nur gesondert bestätigt | D/F |
| Logging ausgefallen | rsyslog/journald, Queue, Zielerreichbarkeit, TLS, Verlustindikatoren | D |
| Monitoring-Agent fehlt | Dienststatus, Port, Authentisierung, Konfiguration; kein blindes Neuinstallieren | D |
| Host unerreichbar | vom Controller aus DNS/ICMP/TCP prüfen; Out-of-band-Konsole, kein blindes Reboot | D/F |
| Hypervisor überlastet | KVM/libvirt CPU, RAM, Storage, Steal und VM-Status; keine ungefragte VM-Abschaltung | D |
| Dateideskriptoren erschöpft | /proc/sys/fs/file-nr, systemd LimitNOFILE, Prozess-FDs | D |
| Festplattenquoten erreicht | User-/Projektquota und belegte Daten; kein Löschen fremder Dateien | D/F |
| Core-Dump-Spool voll | coredumpctl list, Größe, Aufbewahrung, Beweissicherung | D/F |

## Reihenfolge

Die [Entscheidung vom 11.12.2026](docs/ORIGINAL-SCOPE-RETURN.md) bestätigt diesen Katalog erneut als aktive Arbeitsgrundlage. Bestehende experimentelle Wiederherstellungslogik bleibt unverändert erhalten; weitere Entwicklung und spätere Extraktion erfolgen getrennt. Bestehende gesperrte Wartungsaktionen bleiben gesperrt.

1. Diagnose auf Debian-Labormaschine prüfen (auch fehlende Tools und Rechte).
2. APT-Cache und exklusiven Scratch-Ordner in Wegwerf-VM mit Check-Modus, Vorbedingungen und Negativtests prüfen.
3. DNF/Zypper, service-spezifische Diagnose, LVM/RAID/SMART, Netzwerk-DNS-Test und cgroup-Pressure ergänzen.
4. App-spezifische Playbooks mit fachlichen Healthchecks und separater Freigabe vorbereiten. Keine allgemeine Prozess-Tötung, Loglöschung, Firewallreparatur oder Reboot-Automatik.
