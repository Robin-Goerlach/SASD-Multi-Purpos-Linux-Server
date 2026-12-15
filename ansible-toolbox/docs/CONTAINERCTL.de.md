<!-- Deutsche Übersetzung von CONTAINERCTL.md; Quellstand: dda746f9da9258506c0985829fa770b141b55f5c. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# containerctl 0.17.0 – Docker und Podman über Ansible Ad-hoc

Ein expliziter aktiver Inventarhost; kein alternatives Remote-Framework. Nur das Ziel benötigt eine installierte Engine-CLI und bestehenden Zugriff. Kein Docker-SDK, Podman-SDK, keine Galaxy-Collection oder zusätzliches Python-Paket.

    containerctl provider -g lab01
    containerctl list -g lab01 --engine docker
    containerctl -g images lab01 --engine podman
    containerctl status lab01 -g --engine docker --container FULL-ID

FULL-ID durch eine vollständige 64 Zeichen lange ID in Kleinbuchstaben aus list ersetzen. Kommandos: provider, list, status, health, resources, images, storage, volumes, networks, restart-count. Alle außer provider benötigen explizit --engine docker|podman (keine automatische Ausweichmethode); status, health, resources und restart-count benötigen zusätzlich --container FULL-ID. Namen, verkürzte IDs und beliebige Engine-Optionen werden nicht akzeptiert. Provider erkennt ausschließlich ausführbare Clientprogramme; deren Installation bedeutet nicht, dass der Daemon zugänglich ist.

Docker ist auf den standardmäßigen lokalen Unix-Socket des Ziels beschränkt. Podman verwendet --remote=false und den lokalen Speicher des aktuellen SSH-Kontos (typischerweise rootless). Keine beliebige URI, Remote-Kontexte, alternativen Benutzer, automatische Rechteerhöhung, Paketinstallation oder Daemon-Änderungen. Das Hilfsprogramm übernimmt DOCKER_HOST/DOCKER_CONTEXT/CONTAINER_HOST nicht aus der Umgebung. Vertrauenswürdige Ziel-CLI, PATH, Home-Verzeichnis und Engine-Konfiguration sind erforderlich. Podman kann gewöhnliche lokale Initialisierung und Sperrvorgänge durchführen; rein lesend bedeutet hier keine absichtlichen Änderungen am Container-Lebenszyklus oder an der Konfiguration, nicht das Fehlen sämtlicher Nebenwirkungen.
Docker-Socket-Zugriff kann root-gleichwertige Rechte verleihen; das Diagnosekonto NIEMALS allein für dieses Werkzeug zur Gruppe docker hinzufügen oder umfassenden Socket-Zugriff gewähren. Eine bestehende angemessen beschränkte Zugriffsregelung verwenden oder eine fehlgeschlagene Abfrage akzeptieren. Rootless-Podman-Beobachtungen betreffen ausschließlich dieses Konto.

Feste Kommandos: ps, container inspect mit ausgewählten Feldtemplates, stats --no-stream, images, system df, volume ls, network ls. Keine vollständige inspect-Ausgabe, Umgebung, Kommandoargumente, Labels, Healthcheck-Logs, Mounts, Volume-Inhalte, Image-Pulls, Healthcheck-Ausführung, exec, prune, restart oder Containererstellung. Go-Templates werden auf dem Ziel erzeugt, um Ansible-/Jinja-Interpretation zu vermeiden. Native stderr-Ausgabe wird bewusst unterdrückt; Fehlercodes bleiben sichtbar. Namen und Image-Referenzen können dennoch betriebliche Informationen offenlegen; Berichte privat halten. Die Speicherzusammenfassung kann erheblichen I/O verursachen und verwendet native menschenlesbare Einheiten. Stats sind eine native Stichprobe, keine normalisierten Raten; fehlende Markierungen werden zu null, keine Ersetzung durch den Zahlenwert 0. Der Health-Status wird nur beobachtet; ein fehlerhafter Container kann Exitcode 0 ergeben. Fehlender Health-Status ergibt not_supported. Native Kompatibilität kann je nach Engine-Version variieren, insbesondere bei Podman-Health-Templates und Cgroups.

Remote-Frist 20 Sekunden, internes Engine-Timeout 15 Sekunden, Standard-Controller-Frist 30 Sekunden; gemeinsame Geltungsbereichs- und JSON-Optionen. Limit der erfassten Ausgabe nach Ausführung 128 KiB, 512 Zeilen; die Größe der temporären Datei selbst ist nicht hart begrenzt. Fehlerhafte oder übergroße Ausgaben führen zum Fehler. Keine Wiederholung oder Orchestrierung.
Exitcode 5: fehlender Client oder nicht nutzbare Beobachtung; 6: Timeout; 7: Abfragefehler. Bestehende Verbindungs-/Inventarcodes bleiben unverändert.

Tests verwenden synthetische Datensätze und simulierte ausführbare CLI-Programme sowie einen nativen lokalen Ansible-Aufruf zur Anbietererkennung. Kein Zugriff auf laufende Engines oder Produktionssysteme über SSH. Tatsächliche Docker-/Podman-Kompatibilität und Berechtigungen einschließlich der Podman-Version von Bookworm sowie Rocky/openSUSE bleiben Laborabnahmeaufgaben.

Referenzen:
- https://docs.docker.com/reference/cli/docker/container/stats/
- https://manpages.debian.org/bookworm/podman/podman-container-inspect.1.en.html
- https://docs.podman.io/en/v4.3/markdown/podman-stats.1.html
