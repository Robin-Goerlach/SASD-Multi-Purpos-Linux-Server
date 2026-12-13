<!-- Deutsche Übersetzung von SYSTEM-TOOLS.md; Quellstand: 4dcd7c38d74ec1df1c90f72938251035b985a117. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# CPU-, Speicher- und Prozesswerkzeuge – M08 / 0.7.0

Alle verwenden das bestehende Ein-Host-Inventar, den direkten SSH-/Ansible-Executor, ein Nicht-root-Konto, keine Rechteerhöhung, feste Kommandos und ein gemeinsames Ergebnisschema. Geltungsbereichsoptionen vor/nach Kommando, --format json und --timeout (1–120 s, Standard 30) entsprechen hostctl. Zielkommandos haben ein Limit von 20 s.

| Werkzeug | Kommando | Backend / Einschränkung |
|---|---|---|
| cpuctl | info | lscpu --json, geparste Sammlung |
| cpuctl | load | /proc/loadavg, strukturierte 1-/5-/15-Minuten-Werte |
| cpuctl | usage | vmstat 1 2; erste Stichprobe seit Boot, zweite Ein-Sekunden-Intervall |
| cpuctl | pressure | /proc/pressure/cpu, PSI-Unterstützung erforderlich |
| cpuctl | io-pressure | /proc/pressure/io |
| cpuctl | io-statistics | iostat -xz -y 1 1, optionales sysstat |
| cpuctl | top | ps sortiert nach über die Prozesslebensdauer gemitteltem CPU-Prozentwert, nicht Intervall-CPU |
| memctl | usage | free -b |
| memctl | info | /proc/meminfo |
| memctl | swap | swapon --show --bytes |
| memctl | top | ps sortiert nach RSS (KiB), nicht anteiligem gemeinsam genutztem Speicher |
| memctl | pressure | /proc/pressure/memory |
| memctl | oom | bis zu 100 passende Kernel-Journalmeldungen des aktuellen Bootvorgangs, eingeschränkte Sichtbarkeit |
| procctl | list | feste ps-Spalten; keine vollständigen Argumente oder Umgebung |
| procctl | count | Anzahl sichtbarer PIDs |
| procctl | zombies | sichtbare Prozesszeilen mit Zustand Z, geparst |
| procctl | threads | Thread-Anzahlen der Prozesse, sortiert |
| procctl | limits | systemweite pid_max, threads-max, file-max, file-nr; keine prozessbezogenen Limits |

Beispiele (ausschließlich freigegebener vorhandener Laborhost):

    cpuctl load -g lab01 --format json
    cpuctl -g usage lab01
    memctl usage --profile rnd lab01
    memctl oom -g lab01
    procctl zombies -g lab01
    procctl limits -g lab01

Alle benötigen auf dem Ziel Python, GNU timeout und env sowie installierte Linux-Standardwerkzeuge (procps, util-linux, systemd-Journal je nach Bedarf). sysstat ist optional. Fehlende Werkzeuge, nicht unterstützte Kerneldateien, verweigerter Zugriff und Timeouts bleiben Fehler. Keine automatische Installation, sudo, Prozesssignale, Limitänderungen oder Leeren von Caches. Rohe Ausgaben können Prozess-/Benutzernamen, Mount- oder Kerneldaten enthalten; diese schützen. PSI- und Prozesssichtbarkeit variieren je nach Namespaces, Kernel und Berechtigungen. Erfolgreiche Ausführung ist kein Zustandsurteil. Speicher-/Journalabfragen beweisen nicht die Abwesenheit von OOM; Prozesswerkzeuge fordern keine vollständigen Kommandozeilen an, Namen und Kernelmeldungen können jedoch sensibel sein. Top-Listen sind sortiert und nicht auf eine feste Zeilenzahl gekürzt; das gemeinsame Ergebnisgrößenlimit gilt. Keine beliebigen PID-/Pfadargumente in diesem Inkrement.

Bestehende CPU-/Load-, Prozess-, Speicher- und Pressure-Playbooks bleiben kombinierte Diagnoseabläufe. Das Kommandoregister kann bei späterer Konsolidierung wiederverwendet werden, anstatt die Logik neu zu schreiben. Keine Monitoring-Orchestrierung. Native lokale CI-Tests prüfen ausgewählte ressourcenschonende Befehle mit Ansible; andere Befehle werden durch Register-/Unit-Tests geprüft, physische Datenträger und tatsächliche SSH-Abnahme stehen aus. Debian Bookworm, Rocky und openSUSE bleiben Ziel-Laborabnahmeaufgaben.
