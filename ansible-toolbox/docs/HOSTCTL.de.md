<!-- Deutsche Übersetzung von HOSTCTL.md; Quellstand: 6bd9220c0b8eb2b48f1ee8928b367052d7d47b25. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# hostctl 0.5.0 – erstes Inkrement M05/M06

Vom Controller mit einem überprüften privaten statischen Inventar ausführen. Keine automatische Erkennung, Zeitplanung, Gruppenausführung, Rechteerhöhung oder Änderungen der Remote-Konfiguration. Die Inventar-CLI bleibt ohne Ansible nutzbar; hostctl benötigt ansible-core und OpenSSH für Remote-Abfragen. Python und PyYAML bleiben die einzigen Laufzeitanforderungen des Pakets. Getestetes Entwicklungsziel: ansible-core 2.19–2.21; unterstützte Controller-/Ziel-Python-Versionen verwenden.

Beispiel für einen ausdrücklich freigegebenen Testhost (reine Dokumentationsadresse):

    inventory add lab01 -l --address 192.0.2.10 --user ops
    hostctl dns -l lab01
    hostctl -l tcp lab01
    hostctl ssh-check lab01 -l
    hostctl ping -l lab01 --format json
    hostctl facts -l lab01
    hostctl uptime -l lab01
    hostctl kernel -l lab01

Alle Geltungsbereichsoptionen funktionieren vor/nach Kommandos, einschließlich --profile und -i. Ein expliziter Nicht-root-ansible_user ist Pflicht, in diesem ersten Inkrement auch für DNS/TCP. Der Port stammt aus ansible_port oder ist standardmäßig 22.
DNS löst über den Controller-Resolver auf; TCP/Erreichbarkeit prüft den SSH-Port, nicht ICMP; ssh-check führt den fest vorgegebenen Befehl true über authentifiziertes SSH aus; ping prüft die Ausführung eines Ansible-Moduls und nutzbares Ziel-Python, nicht ICMP.
facts liefert eine beschränkte Faktenliste, keine Umgebung oder vollständige Netzwerkdaten. uptime/kernel sind feste Befehle mit entferntem GNU timeout (auf dem Ziel erforderlich). Remote-Abfragen erzeugen gewöhnliche SSH-/Ansible-Sitzungsartefakte/Logs; changed=false bedeutet keine beabsichtigte persistente Konfigurationsänderung, nicht das Fehlen aller Nebenwirkungen.

Controller, installiertem Python/Ansible/SSH, PATH, HOME, SSH-Schlüsseln, ssh-agent, Inventar und übergeordneten Verzeichnissen muss vertraut werden können. Die Werkzeuge validieren die unmittelbare Inventardatei und deren übergeordnetes Verzeichnis, nicht alle Vorfahren oder ACLs. Ansible erhält einen temporären Ein-Host-Snapshot (keine group_vars/host_vars oder beliebige Ansible-Einstellungen), private Konfiguration, feste Module und eine eingeschränkte Umgebung. SSH verwendet direkte Verbindungen, strikte known_hosts-Verifikation, nichtinteraktive Public-Key-Authentifizierung, kein Forwarding und keine Multiplex-Wiederverwendung; die SSH-Benutzerkonfiguration wird bewusst nicht geladen (-F /dev/null). Den Zielhostschlüssel separat verifizieren, z. B. an der lokalen Konsole vor Verwendung dieser Werkzeuge; Schlüssel niemals automatisch akzeptieren. ProxyJump, SSH-Aliase/-Konfiguration, benutzerdefinierte Schlüsselpfade und Gruppenvererbung werden in diesem Inkrement nicht unterstützt. Standardschlüssel und ein vertrauenswürdiger ssh-agent können verwendet werden. Die Inventardatei ist kein Berechtigungssystem; ausschließlich freigegebene Ziele. Das Werkzeug nicht unnötig mit einem privilegierten Controller-Konto ausführen.

Ergebnisschema 1: tool_id, host, inventory, status, changed, exit_code, backend_rc (soweit verfügbar), duration_ms (soweit verfügbar), data/error. Text ist zunächst formatiertes JSON, --format json ist ein kompaktes einzelnes JSON-Objekt. Keine persistente Speicherung von Remote-Ausgaben. Ausgaben schützen und nicht in öffentliche Logs einfügen. Exitcode 0 = Operation abgeschlossen (kein Nachweis der Dienstfunktion), 2 = CLI-Verwendung, 3 = ungültiges Ziel/Inventar, 4 = Verbindungs-/Abfragefehler, 5 = fehlende lokale Voraussetzung oder OS-Fehler, 6 = Controller-Frist, 7 = Ausführungs-/Ergebnisfehler. Timeout standardmäßig 30 Sekunden (1–120); bei Fristüberschreitung wird die Prozessgruppe lokal beendet, Remote-Arbeit kann die Verbindung überdauern. Remote-Kommando-Timeouts sind unabhängig. Seit 0.26.0 hat jeder lokal erfasste Stream ein hartes Bytelimit von 1 MiB. Die Ansible-Callback-Datei ist ebenfalls auf 1 MiB begrenzt; native Remote-/Ansible-interne Erfassung wird nicht durch das lokale Pipe-Limit begrenzt. Keine automatisch wiederholte Operation.

Der kleine private stdout-Callback verwendet die native Ansible-Callback-API statt des veralteten tree-Callbacks oder ansible-runner. CI testet damit tatsächliches lokales ping und gefiltertes setup und simuliert SSH/Zielauswahl. Remote-SSH, unterschiedliche Distributionen, Jump-Host-Unterstützung und Ende-zu-Ende-Ressourcenlimits sind noch nicht abgenommen. Als Nächstes: gemeinsame Operationsregistrierung für diskctl und CPU/RAM erweitern, SSH-/Negativtests im Labor ergänzen und Textausgabe vor Freigabe verbessern.

Referenzen:
- https://docs.ansible.com/projects/ansible/latest/plugins/callback.html
- https://docs.ansible.com/projects/ansible/latest/collections/ansible/builtin/tree_callback.html
- https://docs.ansible.com/projects/ansible/latest/collections/ansible/builtin/ssh_connection.html
