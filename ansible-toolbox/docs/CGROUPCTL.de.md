<!-- Deutsche Übersetzung von CGROUPCTL.md; Quellstand: 4dcd7c38d74ec1df1c90f72938251035b985a117. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# cgroupctl 0.23.0 – Cgroup v2 und ressourcenschonende Ressourcenstichproben

    cgroupctl info -g lab01
    cgroupctl tree -g lab01
    cgroupctl cpu -g lab01 --group /system.slice/example.service
    cgroupctl memory -g lab01 --group /system.slice/example.service
    cgroupctl limits -g lab01 --group /system.slice/example.service
    cgroupctl pressure -g lab01 --group /system.slice/example.service
    cgroupctl oom -g lab01 --group /system.slice/example.service
    cpuctl sample -g lab01 --format json

11 Cgroup-Kommandos: info, list, tree, cpu, memory, io, pids, limits, pressure, events, oom. Ein explizites Inventarziel, festes Ansible-Kommando mit Python-Standardbibliothek auf dem Ziel, kein zusätzliches Paket. Standardgruppe ist die sichtbare Wurzel. Nur exakte herkömmliche Pfadkomponenten, keine beliebigen Dateinamen oder Pfadüberschreitungen. Keine Symlink-Verzeichnisse oder Symlinks als letzte Dateipfadkomponente. Standardmäßiger cgroup2-Mount unter /sys/fs/cgroup erforderlich, über mountinfo geprüft. Nur der sichtbare Namespace des Aufrufers wird beobachtet; keine Suche nach alternativen v1-/Hybrid-Mounts. Zielkernel und Verzeichnisstruktur müssen vertrauenswürdig sein; die Prüfungen sind keine atomare, gegen Race Conditions geschützte Dateisystemgrenze gegenüber privilegierten Änderungen.

List/tree sind auf 256 Gruppen und Tiefe 8 begrenzt; nicht unterstützte Namen oder abgeschnittene Ergebnisse ergeben unvollständig (7). Keine Prozessaufzählung oder Lesezugriffe auf Argumente einzelner Prozesse. Attribut-Lesevorgänge sind auf je 16 KiB begrenzt. Fehlende optionale Felder sind null und werden einzeln aufgeführt; fehlen alle, ergibt sich 5. Berechtigungs-/Formatfehler führen zum Fehlschlag. CPU-Quota und -Periode verwenden Mikrosekunden; max bedeutet auf dieser Ebene unbegrenzt, nicht effektiv unbegrenzte Ressourcen. Grenzen übergeordneter Gruppen werden nicht ausgewertet. Speichergrößen sind Bytes; pids zählt Tasks, nicht zwangsläufig Prozesse. CPU-Abrechnung und Speicherereignisse sind kumulativ, möglicherweise hierarchisch. OOM-Ereignisse beweisen kein aktuelles OOM; Stichproben und Geltungsbereich vergleichen. PSI- und I/O-Felder behalten native Texte/Einheiten; keine fälschlich normalisierten Raten. Keine Controller-Aktivierung, Task-Verschiebungen, Prozessbeendigungen, Schreibzugriffe auf Ressourcenlimits, systemd-Konfiguration oder automatische Reparatur.

cpuctl sample ist eine Ein-Sekunden-Intervallmessung aus /proc/stat und /proc/vmstat mit gemessener monotoner Laufzeit. Acht sich gegenseitig ausschließende CPU-Abrechnungskategorien (guest bereits in user/nice enthalten); keine Doppelzählung. Ungültige/abnehmende CPU-Zähler führen zum Fehler, anstatt Werte zu begrenzen. Iowait ist näherungsweise. Kontextwechsel, Interrupts, Prozesserzeugungen, Swap-Seiten und Major Faults sind Raten pro Sekunde; fehlende/zurückgesetzte Zähler ergeben null. Ausführbare und blockierte Tasks sind Momentaufnahmen zum Messende. Keine datenträgerspezifische Intervallauslastung oder automatischen Schwellwerte; bestehende cpuctl io-statistics (optionales sysstat), Pressure-Abfragen und svcctl resources bleiben verfügbar. Procfs- und Cgroup-Sichten können in Containern abweichen. Stichproben verursachen Aufwand; kein permanenter Agent oder Scheduler.

Tests verwenden synthetische Cgroup-Bäume, Mount-Erkennung, Verweigerung von Symlinks/Pfadüberschreitungen, Zähler-Testdaten, native lokale Host-Stichproben und lokalen Ansible-Callback. Die tatsächliche Abnahme von Cgroup v2 auf Zielsystemen, älteren Kerneln, systemd/SSH und Leistung steht weiterhin aus.

Referenzen:
https://docs.kernel.org/admin-guide/cgroup-v2.html
https://docs.kernel.org/filesystems/proc.html
