<!-- Deutsche Übersetzung von DISKCTL.md; Quellstand: 4dcd7c38d74ec1df1c90f72938251035b985a117. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# diskctl 0.6.0 – erstes Inkrement M07

Kleine, unabhängige, rein lesende Abfragen mit dem gemeinsamen Ansible-Executor für ein einzelnes Ziel. Dasselbe Paket wie für inventory und hostctl installieren. Keine zusätzliche Python-Abhängigkeit, Rechteerhöhung, Zeitplanung oder Monitoring-Integration.

Beispiele (einen vorhandenen freigegebenen Testhost wählen):

    diskctl usage -g lab01
    diskctl -g inodes lab01
    diskctl devices lab01 -g --format json
    diskctl mounts --profile lab lab01
    diskctl top -H lab01
    diskctl tmp-usage -g lab01
    diskctl open-deleted -g lab01
    diskctl readonly -g lab01

Alle Geltungsbereichsoptionen, Zeitlimits und Exitcodes entsprechen hostctl. Ausschließlich genau ein aktiver Inventarhost; SSH-Hostschlüsselprüfung und Nicht-root-Konto erforderlich. Die Befehle benötigen auf dem Ziel Python, GNU timeout und env sowie coreutils/util-linux oder optional lsof. Nichts wird automatisch installiert. Zielkommandos haben eine Frist von 20 Sekunden; das Controller-Timeout beträgt standardmäßig 30 Sekunden.

| Kommando | Bedeutung und Einschränkungen |
| --- | --- |
| usage | df für lokale Dateisysteme, POSIX-Format, Byte-Einheiten; schließt die von df als entfernt erkannten Dateisystemtypen aus |
| inodes | df für lokale Inode-Belegung; manche Dateisysteme besitzen keine herkömmliche Inode-Verwaltung |
| devices | lsblk-JSON, flache Geräteliste, Größe in Bytes; kein SMART-Zustandstest |
| mounts | findmnt-JSON, eingehängte Ziele, Dateisystemtypen und ausschließlich mountbezogene VFS-Flags |
| readonly | dieselbe Abfrage; filtert das exakte mountbezogene ro-Flag; dessen Fehlen beweist kein beschreibbares Dateisystem |
| top | du -x -B1 -d1 /, unsortierte Verzeichnissummen, kann erheblichen I/O verursachen und unlesbare Pfade auslassen; -x schließt Bind-Mounts desselben Geräts nicht aus |
| tmp-usage | df für die Dateisysteme, die /, /tmp, /var/tmp enthalten; keine tatsächlichen Verzeichnisgrößen; kann dasselbe Dateisystem mehrfach anzeigen |
| open-deleted | lsof -nP +L1; durch die Sichtbarkeit des Kontos eingeschränkt, rc 1 mehrdeutig (keine sichtbaren Treffer oder Fehler), kein Nachweis der Abwesenheit |

df und du bleiben als native stdout-Ausgabe erhalten und werden nicht durch Aufteilen an Leerzeichen geparst (dies kann Mount-/Dateinamen verfälschen). devices gibt eine geparste Sammlung zurück; mounts und readonly geben normalisierte Datensätze ohne rohe stdout-Ausgabe zurück. Seit 0.26.0 enthält das Feld options ausschließlich VFS-Flags; Quelle und dateisystemspezifische Optionen werden nicht mehr erfasst. Dies ist eine Änderung des Ausgabeformats vor Version 1.0. Kommando-Returncodes und stderr bleiben verfügbar. Der Remote-Timeout-Code 124 wird auf Toolbox-Code 6 abgebildet. Teilergebnisse bleiben Fehler; keine automatische Wiederholung oder Bereinigung. Erfolgreiche Ausführung ist keine Aussage darüber, ob Kapazität oder Mountzustand unbedenklich sind. Mountoptionen, Gerätenamen, Dateipfade und Prozessnamen können sensibel sein; Ergebnisse schützen und nicht an öffentliche Logs senden.

## Beziehung zu bestehenden Playbooks

- disk.usage und disk.inodes sind einzelne Grundbausteine; filesystem/disk-usage.yml bleibt eine kombinierte Störungsdiagnose einschließlich Mountinformationen.
- disk.top ist eine einzelne Verzeichnisaufschlüsselung; filesystem/root-breakdown.yml kombiniert Root-Kapazität und Aufschlüsselung.
- disk.tmp-usage erfasst absichtlich nur mit geringem Aufwand die Dateisystemkapazität; filesystem/tmp-usage.yml fragt zusätzlich Verzeichnisgrößen ab.
- disk.devices, disk.mounts und disk.open-deleted bieten einzeln aufrufbare Alternativen zu den bestehenden mehrstufigen Playbooks für Blockgeräte und gelöschte Dateien.

Kein bestehendes Playbook wird entfernt. Diese festen Kommandodefinitionen bei der Konsolidierung der Playbook-Implementierungen nach funktionaler Abnahme wiederverwenden. SMART-/NVMe-Zustand, RAID/LVM, rekursive Inode-Analyse, gerätespezifisches Berechtigungsmodell, tatsächliche Größe temporärer Verzeichnisse und verifizierte Bereinigung bleiben Folgearbeiten. Kein uneingeschränktes sudo, keine allgemeine Datenträgerbereinigung, kein fsck und keine Mountänderungen.

CI prüft den nativen Callback und ressourcenschonende Befehle mit einem entbehrlichen lokalen Testinventar, nicht über Produktions-SSH. du/lsof werden in Unit-Tests ausschließlich hinsichtlich fester Befehle und Fehlerbehandlung geprüft. Die SSH-Abnahme für Debian/Rocky/openSUSE und Ressourcenlimits unter ungünstigen Bedingungen stehen weiterhin aus.


## Optionaler Hardwarezustand (0.7.0)

    diskctl health -g lab01 --device /dev/sda
    diskctl nvme -g lab01 --device /dev/nvme0

Der erste Befehl führt `smartctl -j -H` aus; der zweite liest das NVMe-SMART-Log mit `nvme smart-log --output-format=json`. Nur explizite herkömmliche Namen vollständiger Datenträger/NVMe-Geräte werden akzeptiert; keine Partitionen, Device-Mapper-Pfade, beliebigen Geräteflags oder Scans. Die Geräteidentität muss separat geprüft werden. Keine Selbsttests, Schreibzugriffe, Konfigurationsänderungen oder Paketinstallation. Das bestehende Remote-Konto muss bereits über den erforderlichen Gerätezugriff verfügen; kein umfassendes sudo oder Geräte-Gruppenrechte allein deshalb vergeben, damit Abfragen gelingen. Ein Lesezugriff kann einen ruhenden Datenträger aufwecken. Native SMART-Exitbits und JSON bleiben erhalten; ein von null verschiedener Code wird nicht stillschweigend in Erfolg umgewandelt. Erfolgreiche NVMe-Kommandoausführung ist keine Zustands-Garantie; das Feld für kritische Warnungen wird separat gemeldet. JSON kann Seriennummern enthalten; Ergebnisse privat halten. Physische Hardware und tatsächliche Berechtigungen werden durch CI nicht getestet; Tests simulieren SMART-/NVMe-Zustände und prüfen die Validierung.

Referenzen: https://manpages.debian.org/bookworm/smartmontools/smartctl.8.en.html und https://manpages.opensuse.org/Leap-15.6/nvme-cli/nvme-smart-log.1.en.html
