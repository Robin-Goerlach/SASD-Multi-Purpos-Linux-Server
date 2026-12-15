<!-- Deutsche Übersetzung von INVENTORY.md; Quellstand: da02de9d02afb94142ead454184a9af2326ac5fb. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# inventory 0.4.0 – Wiederherstellung und Absicherung der Bereitstellung

Rein lokales Inventarwerkzeug; keine SSH-Verbindung, kein Monitoring-System, kein Inventar-Backend eines Drittanbieters. Die einzige Laufzeitabhängigkeit neben Python unter Linux ist PyYAML (wird bereits von Ansible verwendet). Ansible selbst ist für lokale CRUD-Operationen nicht erforderlich. Für spätere Remote-Arbeiten ein unterstütztes ansible-core separat installieren.

## Ohne Installation ausprobieren

Aus ansible-toolbox/ mit verfügbarem Python und PyYAML:

```bash
./bin/inventory --help
./bin/inventory -l init
./bin/inventory add lab01 -l --address 192.0.2.10 --user ops
./bin/inventory -l list
./bin/inventory list -l
./bin/inventory group add sasd_targets -l
./bin/inventory -l group assign lab01 sasd_targets
./bin/inventory show lab01 -l --format json
./bin/inventory validate -l
ansible-inventory -i inventory/hosts.yml --list
```

Für das Beispiel ein entbehrliches Projektverzeichnis verwenden. Die IP-Adresse dient ausschließlich der Dokumentation. Es wird kein Host kontaktiert. Einen Host ausdrücklich sasd_targets zuweisen, um die bestehenden Toolbox-Playbooks unter Beachtung ihrer eigenen Sicherheitsprüfungen zu verwenden.

## Geltungsbereich und Anbieter

Optionen vor oder nach einem Unterkommando (einschließlich Gruppenkommandos) sind gleichwertig.
-g/--global: /etc/sasd-ansible/inventory/hosts.yml.
-H/--home (Standard): $XDG_CONFIG_HOME/sasd-ansible/inventory/hosts.yml oder $HOME/.config/sasd-ansible/inventory/hosts.yml.
-l/--local: ./inventory/hosts.yml.
-i/--inventory PATH: explizite .yml-/.yaml-Datei oder Verzeichnis mit hosts.yml.
Nur ein Geltungsbereich ist zulässig; keine stillschweigende Ausweichmethode. -h bleibt die Hilfe.
--ansible ist der Standard; --provider ansible ist gleichwertig. Andere Anbieter werden bewusst nicht unterstützt, und für sie werden keine Pakete installiert.

## Operationen

init, list, show NAME, search TEXT, add NAME [--address ... --user ... --port ...],
edit NAME (dieselben optionalen Felder), remove NAME --apply, validate, path, summary,
capabilities, group list/show/add/remove/assign/unassign.
Das Entfernen einer Gruppe erfordert --apply; ihre Mitgliedshosts bleiben im Inventar.
Das Entfernen eines Hosts entfernt auch seine Mitgliedschaften, nicht Dateien oder Software auf dem Host.
--format json liefert ein versioniertes Ergebnis für gültige CLI-Aufrufe.
CLI-Argumentfehler verwenden argparse-Exitcode 2, Inventarfehler Exitcode 3, Erfolg Exitcode 0.
Keine Zugangsdaten, beliebigen Ansible-Variablen oder privaten SSH-Schlüssel im verwalteten YAML.

Die erste Version unterstützt ausschließlich eine strikte flache statische YAML-Teilmenge mit all.hosts und all.children; Hosteinträge von Gruppen verweisen auf die zentrale Hostzuordnung.
Mit init erzeugte Dateien tragen eine Verwaltungsmarkierung. Kompatible Dateien ohne Markierung können gelesen, aber niemals bearbeitet werden. INI, dynamische Skripte, Inventar-Plugins, verschachtelte Gruppen und beliebige Host-/Gruppenvariablen sind zurückgestellt; der eingeschränkte Import wird weiter unten beschrieben. validate prüft diese Datei lokal, nicht die Bereitschaft entfernter Hosts oder die wirksame Variablenvererbung.
Externe group_vars/host_vars werden in dieser Version weder gelesen noch verändert.
Keine realen Inventare im öffentlichen Repository ablegen.

Änderungen sind ausschließlich dem Eigentümer vorbehalten, nutzen eine kooperative nicht blockierende Dateisperre und atomaren Austausch im selben Verzeichnis; der vorherige Inhalt wird in einer versteckten .previous-Datei (Modus 0600) gespeichert. Bestehende Dateiberechtigungen und Eigentümerschaft bleiben erhalten. Vertrauenswürdige Verzeichnisse verwenden, keine durch Angreifer beschreibbaren Pfade. Kein automatisches sudo; gemeinsamer globaler Schreibzugriff und Bereitstellung von Berechtigungen erfordern einen separaten Entwurf. Externe Editoren, die die Sperre nicht beachten, dürfen nicht gleichzeitig Änderungen vornehmen. Die .previous-Datei bleibt eine Wiederherstellungskopie für einen Schritt; explizites Backup/Restore verwendet eine separate .snapshot. Das Werkzeug erhebt keinen Anspruch darauf, YAML-Kommentare oder Formatierung verwalteter Dateien zu erhalten.

Optionale Installation in einer isolierten Python-venv mit pip install . aus ansible-toolbox/; beide Einstiegspunkte inventory und sasd-inventory werden installiert.
Vor der Installation command -v inventory prüfen, um Namenskonflikte zu vermeiden.

## Reihenfolge nach diesem Inkrement

1. CI bestätigen und Inventar-Abnahmetests unter Debian Bookworm ausführen.
2. Gemeinsames Inventar-Berechtigungskonzept und Abnahme abschließen; Import und Profile sind verfügbar.
3. Gemeinsamen Remote-Executor, Zielauflösung, doctor und strukturierte Ausgabe entwickeln;
   danach Host-Konnektivität und rein lesende Ad-hoc-Kommandos.
4. Bestehende 26 Playbooks wiederverwenden, funktionale Labortests abschließen und anschließend
   die priorisierte Entwicklungshitliste fortsetzen. Keine Ereignis-/Richtlinien-Engine oder automatische Auslösung.
5. OpenSSH erst bei konkretem Bedarf als separaten optionalen Anbieter erwägen;
   Checkmk-/Zabbix-/Anbietersynchronisation gehören nicht zum aktuellen Entwicklungsumfang.



## Lebenszyklus und Wiederherstellung (0.2.0)

- inventory disable NAME -g --apply: Host aus aktivem YAML entfernen und seine Variablen und Gruppenmitgliedschaften als JSON in einem einzelnen ignorierten YAML-Kommentar erhalten.
- inventory enable NAME -g --apply: Host und aktuell gespeicherte Gruppen wiederherstellen.
- inventory list --all: inaktive Hosts einschließen; normales list zeigt ausschließlich aktive.
  show zeigt den Aktivitätsstatus; search umfasst beide. Gruppenlöschung entfernt auch gespeicherte Mitgliedschaften; edit/assign/unassign/remove funktionieren bei inaktiven Hosts.
- inventory backup: private versteckte .snapshot neben hosts.yml erstellen.
  --replace ersetzt sie ausdrücklich. Dies ist eine lokale Momentaufnahme, kein Backup außerhalb des Hosts.
- inventory restore: Vorschau; --apply zur Wiederherstellung hinzufügen. Der aktuelle Inhalt wird vor dem Austausch in .previous gespeichert. Die Momentaufnahme wird niemals verbraucht.
- inventory compare --against PATH: Namen, Variablen, Mitgliedschaften und Aktivitätsstatus mit einer anderen unterstützten Inventardatei/einem anderen Verzeichnis vergleichen, keine Änderungen.
- inventory export --type yaml (oder json): ausschließlich aktives natives Inventar auf stdout ausgeben; dies ist kein Backup. Inaktive Hosts werden bewusst ausgeschlossen.
- inventory permissions: Modus und Eigentümerschaft von Datei und übergeordnetem Verzeichnis melden;
  prüft weder ACLs noch Symlinks in übergeordneten Pfaden oder sämtliche Vertrauensbedingungen.

Das v2-Format verwendet eine atomare Datei für aktiven und inaktiven Zustand. Alte verwaltete v1-Dateien werden bei Änderungen migriert; ältere CLI-Versionen dürfen v2-Dateien nicht schreiben. Natives Ansible ignoriert den Metadatenkommentar. Dies schließt den Host aus dieser Datei aus, nicht aus anderen Inventarquellen oder bereits laufenden Jobs. Es handelt sich nicht um Netzwerkisolation oder eine Berechtigungsgrenze. Die verwaltete Datei nicht über andere YAML-Editoren einlesen und zurückschreiben: Das Entfernen von Kommentaren zerstört inaktive Daten. Die Momentaufnahme zum Erhalt des vollständigen Zustands verwenden. Backups privat halten. Kein Inventarverzeichnis mit weiteren aktiven Quellen übergeben, wenn der Ausschluss erforderlich ist; die explizite hosts.yml verwenden. Nur vertrauenswürdige, vom Eigentümer kontrollierte Pfade werden unterstützt.


## Import und Profile (0.3.0)

inventory import --file /path/source.yml zeigt eine Vorschau eines lokalen Imports. --apply hinzufügen, um das Ziel zu erstellen oder ein leeres verwaltetes Ziel zu befüllen. Überschreibt niemals ein befülltes Inventar. Unterstützt das verwaltete v1-/v2-Format und eine native YAML-Teilmenge: eine Gruppe all, optionale hosts/children, eine Gruppenebene und ausschließlich die Hostvariablen ansible_host, ansible_user, ansible_port. Wiederholte Hostdefinitionen müssen in ihren Überschneidungen übereinstimmen. Gruppenvariablen, dynamische Inventare, verschachtelte Gruppen, INI, externe group_vars/host_vars und beliebige Variablen werden verweigert.
Keine Änderung der Quelldatei; Kommentare und Formatierung von nicht verwaltetem YAML werden nicht erhalten. Aus einer vertrauenswürdigen Quelle importieren; Inventar ist ausführbare Konfiguration für das nachgelagerte Ansible. Niemals nicht vertrauenswürdige Inventare importieren. Das wirksame Inventar vor Remote-Nutzung mit ansible-inventory testen.

Benannte Profile werden explizit ausgewählt; kein implizites Standardprofil oder stillschweigende Ausweichmethode. Je Name eine private JSON-Datei unter XDG_CONFIG_HOME (oder ~/.config)/sasd-ansible/profiles speichern. Ein Profil enthält ausschließlich einen absoluten Inventarpfad, keine Zugangsdaten. Es schließt -g/-H/-l/-i gegenseitig aus.

    inventory profile add lab --path /absolute/path/to/hosts.yml
    inventory --profile lab list
    inventory list --profile lab
    inventory profile list
    inventory profile show lab
    inventory profile remove lab --apply

Das Entfernen eines Profils verändert sein Inventar nicht. Profilerstellung und Import verlangen vertrauenswürdige, vom Eigentümer kontrollierte Pfade; die Prüfungen sind keine vollständige Prüfung von ACLs oder des Vertrauens in übergeordnete Verzeichnisse.

inventory doctor meldet Python-/PyYAML-Versionen, Vorhandensein von Ansible und SSH, Parsing des gewählten Inventars und POSIX-Modusindikatoren. Fehlendes/ungültiges Inventar oder unsichere Schreibberechtigungen von Datei/übergeordnetem Verzeichnis ergeben Exitcode 3; fehlende Remote-Programme sind informativ, weil lokale Inventaroperationen keines davon benötigen. Doctor führt keine Ansible-Plugins aus, prüft keine SSH-Zugangsdaten und kontaktiert keine Hosts. Der JSON-Modus meldet dieselben lokalen Beobachtungen.

## Installation und Manpage

Eine virtuelle Umgebung verwenden und aus dem überprüften Checkout installieren. Kein bestehendes ausführbares inventory überschreiben (command -v inventory prüfen); der Alias sasd-inventory wird ebenfalls bereitgestellt.

    python3 -m venv "$HOME/.local/venvs/sasd-admin"
    "$HOME/.local/venvs/sasd-admin/bin/python" -m pip install .
    "$HOME/.local/venvs/sasd-admin/bin/inventory" --version
    install -Dm644 man/inventory.1 "$HOME/.local/share/man/man1/inventory.1"
    man -l man/inventory.1

Der venv-Pfad kann bewusst zu PATH hinzugefügt werden. Keine systemweite Installation und kein sudo erforderlich. Die bestehende CI verwendet temporäre Verzeichnisse, keine realen Inventare.


## Explizite Notfallwiederherstellung (0.4.0)

    inventory restore -g --recover
    inventory restore -g --recover --apply

Das erste Kommando ist rein lesend. Die Wiederherstellung kann ein fehlendes oder ungültiges Inventar aus der privaten, vom Eigentümer kontrollierten Momentaufnahme wiederherstellen. Beschädigte bestehende Bytes werden in einer privaten .damaged-<sha256>-Datei aufbewahrt; das .previous-Backup wird in diesem Fall nicht überschrieben. Die Wiederherstellung setzt sich nicht über Symlinks, nicht reguläre Dateien, unsichere Eigentümerschaft oder unsichere Berechtigungen hinweg. Eine fehlerhafte Momentaufnahme wird verweigert. Ein gültiges, aber unerwünschtes Inventar wird gewöhnlich mit --apply wiederhergestellt. Die Momentaufnahme ist lokal, daher ist weiterhin ein unabhängiges Backup außerhalb des Hosts erforderlich.

## Globale Eigentümerschaft und Installation

Das aktuelle Schreibmodell verwendet bewusst einen verantwortlichen Eigentümer. Das Inventarverzeichnis muss ein reales Verzeichnis im Eigentum des aktuell effektiven Benutzers sein und darf für Gruppe oder andere nicht beschreibbar sein; Sperrdateien sind privat und vom Eigentümer kontrolliert.
Einer freigegebenen Gruppe kann der Standortadministrator Lese-/Durchgangsrechte gewähren (z. B. root-eigenes Verzeichnis mit Modus 0750 und Datei mit Modus 0640).
Keinen gemeinsamen Schreibzugriff und kein pauschales sudo für Python, pip, inventory oder Ansible gewähren. Gruppenleser können das Inventar nicht verändern und haben keinen Zugriff auf private Momentaufnahmen. Für Änderungen einen überprüften, separat freigegebenen Eigentümerablauf verwenden. Vertrauen in übergeordnete Verzeichnisse, ACLs, Eigentümerschaft des installierten Programms und tatsächlicher effektiver Benutzer bleiben Aufgaben der Bereitstellung. Lokale Profile sind benutzerspezifisch. Keinen durch Benutzer beschreibbaren Checkout als root ausführen.

Für benutzerlokale Installation das obige Verfahren mit isolierter venv verwenden. Zur Deinstallation ausschließlich die dedizierte venv und die manuell installierte Manpage entfernen; Inventar-, Profil- und Backupdaten müssen erhalten bleiben. Beide Kommandonamen auf Konflikte prüfen.
CI testet die tatsächlich installierten Konsolenskripte und die Deinstallation in einer temporären venv, ohne Hostinventare anzutasten. Distributionsabnahme und Abnahme tatsächlicher globaler Berechtigungen bleiben von CI getrennt.

Die Bash- und Zsh-Completion-Beispiele in completions/ sind optional und statisch: Sie vervollständigen ausschließlich Kommandos/Optionen, lesen niemals Hostlisten oder führen Ansible aus. Explizit in einer vertrauenswürdigen Benutzershell laden. Dies sind grundlegende Vervollständigungen, keine umfassenden kontextabhängigen Parser.
