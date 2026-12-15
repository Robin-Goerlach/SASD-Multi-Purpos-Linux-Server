<!-- Deutsche Übersetzung von AD-HOC-USER-GUIDE.md; Quellstand: 6bd9220c0b8eb2b48f1ee8928b367052d7d47b25. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# Administrationstoolbox — Installation und tägliche Verwendung

Entwicklungsversion 0.27.0. Noch keine Produktionsabnahme. Auf dem Controller laufen die SASD-CLI und Ansible; Zielsysteme benötigen dieses Paket nicht. Mit einem entbehrlichen Debian-12-Labor beginnen. Einen gewöhnlichen Controller-Benutzer, eine unterstützte Controller-Python-/Ansible-Kombination und bestehende freigegebene Nicht-root-SSH-Konten verwenden. Die Mindestversion des Python-Pakets garantiert keine Ansible-Kompatibilität. Das Paket verwendet PyYAML; ansible-core und OpenSSH sind separat installierte Voraussetzungen für Remote-Abfragen. Keine Galaxy-Collections, Docker-SDK, Datenbank-SDK oder dauerhafter SASD-Agent.

## Installation auf einem Entwicklungscontroller

Einen überprüften Checkout von feature/ansible-operations-toolbox verwenden. Den exakten Commit dokumentieren. Im Rahmen dieser Anleitung weder auf inf01 installieren noch dessen AP-Konfiguration bereitstellen. Beispiel für einen Debian-Entwicklungscontroller mit freigegebener Paketinstallation und Python-Umgebung:

    cd ansible-toolbox
    python3 -m venv "$HOME/.local/venvs/sasd-toolbox"
    . "$HOME/.local/venvs/sasd-toolbox/bin/activate"
    python -m pip install .
    python -m pip install 'ansible-core>=2.19,<2.22'
    sasdctl version
    sasdctl doctor
    ansible --version
    ssh -V

Python-venv und OpenSSH-Client über die Distribution installieren, falls sie fehlen. Eine Ansible-Version wählen, die mit dem tatsächlichen Controller- und Ziel-Python kompatibel ist; keine Installation einer inkompatiblen Version erzwingen. Freigegebene Repositorys/Paketindizes, überprüfte Paketversionen und Hashes verwenden, soweit verfügbar. Eine virtuelle Umgebung verhindert Änderungen am System-Python. Keine automatische Paketinstallation auf dem Ziel. Für andere Distributionen gleichwertige freigegebene Voraussetzungen installieren; Zielprogramme sind je nach Kommando optional. Ausführung als root vermeiden. Zur Entfernung des Python-Pakets pip uninstall sasd-administration-toolbox innerhalb dieser venv ausführen. Bestehende Inventare bleiben erhalten.

## Inventar

Ein privates Arbeitsverzeichnis außerhalb des Repositorys verwenden:

    umask 077
    mkdir -p "$HOME/sasd-lab"
    inventory -i "$HOME/sasd-lab/hosts.yml" init
    inventory add lab01 -i "$HOME/sasd-lab/hosts.yml" --address 192.0.2.10 --user ops
    inventory validate -i "$HOME/sasd-lab/hosts.yml"
    inventory list -i "$HOME/sasd-lab/hosts.yml"

Die Adresse dient ausschließlich der Dokumentation; vor jeder Netzwerkanfrage durch ein bestätigtes isoliertes Laborziel ersetzen. Host-Vertrauen unabhängig an der Laborkonsole herstellen und den verifizierten öffentlichen Hostschlüssel für die tatsächliche Adresse/den Port in known_hosts installieren. Strikte Hostschlüsselprüfung nicht deaktivieren und Schlüssel nicht automatisch akzeptieren. Standardschlüssel und ein vertrauenswürdiger SSH-Agent werden unterstützt; beliebige SSH-Konfigurationen, ProxyJump und benutzerdefinierte Schlüsselpfade werden noch nicht unterstützt. Keine privaten Schlüssel/Passwörter/Extra-Variablen in Inventar oder Git aufnehmen. Global -g, Home -H (Standard), lokal -l, explizit -i und benanntes --profile wählen genau einen Geltungsbereich. Siehe INVENTORY.md.

## Entdecken, Vorschau, beobachten, verifizieren

    sasdctl search "thin pool"
    sasdctl show disk.usage
    sasdctl list --tool raidctl
    hostctl ping -i "$HOME/sasd-lab/hosts.yml" lab01 --dry-run
    diskctl usage -i "$HOME/sasd-lab/hosts.yml" lab01 --dry-run

Erst nach Bestätigung von Laborziel und Hostschlüssel:

    hostctl ssh-check -i "$HOME/sasd-lab/hosts.yml" lab01
    hostctl ping -i "$HOME/sasd-lab/hosts.yml" lab01
    hostctl facts -i "$HOME/sasd-lab/hosts.yml" lab01
    diskctl usage -i "$HOME/sasd-lab/hosts.yml" lab01 --format json
    cpuctl sample -i "$HOME/sasd-lab/hosts.yml" lab01
    memctl usage -i "$HOME/sasd-lab/hosts.yml" lab01

Alle Geltungsbereichsoptionen vor/nach dem Kommando; --dry-run ist eine Unterkommandooption nach dem Kommando. Ausschließlich genau ein aktives Ziel. Kein implizites become, keine Gruppenausführung oder beliebige Remote-Module. Optionale Werkzeuge melden Fehler, wenn sie nicht verfügbar oder nicht berechtigt sind. Berechtigungen nicht lockern, um eine grüne Diagnose zu erhalten. Ansible erzeugt gewöhnliche SSH-/Sitzungsartefakte.

Speicher: diskctl, raidctl und lvmctl untersuchen unterschiedliche Schichten. Ressourcenanalyse: cpuctl, memctl, procctl, svcctl und cgroupctl teilen sich den Remote-Executor; cpuctl sample liefert ein Ein-Sekunden-Intervall. Aggressives Polling von du, lsof, SMART, LVM, Journalprüfung, Containerspeicher und Paketverifikation vermeiden, besonders auf alten Rechnern. sasdctl und die einzelnen Handbücher für Voraussetzungen verwenden. Standardmäßig keine automatische Reparatur.

Verifikation: mit verifyctl eine erwartete Bedingung festlegen. Die richtige Perspektive verwenden (Endpunktprüfung vom Controller gegenüber zielseitiger Beobachtung). Eine erfolgreiche Vorschau nicht mit einer Beobachtung verwechseln und eine geladene aktive systemd-Unit nicht mit einer funktionierenden Anwendung. Siehe RESULT-CONTRACT.md.

## Abnahme und Betriebsgrenzen

LAB-ACCEPTANCE.md befolgen; niemals destruktive Fehlerinjektion auf realen Hosts durchführen. Die bestehenden Wartungs-Playbooks sind nicht für automatische Produktionsverwendung freigegeben. Kein Scheduler, keine automatischen Entscheidungen, Wiederholungen oder Bereitstellung. Ein künftiger Playbook-Runner muss katalogbeschränkt und für Mutationen separat freigegeben sein. Inventare, erfasste Ausgaben, Zugangsdaten und Abnahmeprotokolle außerhalb von Git aufbewahren.
