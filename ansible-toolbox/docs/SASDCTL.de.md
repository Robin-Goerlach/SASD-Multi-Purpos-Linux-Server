<!-- Deutsche Übersetzung von SASDCTL.md; Quellstand: da02de9d02afb94142ead454184a9af2326ac5fb. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# sasdctl 0.25.0 – lokaler Schnittstellenkatalog

    sasdctl tools
    sasdctl list --tool diskctl
    sasdctl list --kind verification
    sasdctl show verify.https
    sasdctl search "thin pool"
    sasdctl capabilities --format json
    sasdctl doctor
    sasdctl version
    sasdctl catalog --format json

Kein Inventar oder Ziel erforderlich. Kein Ausführungsdispatcher, beliebiges Modul, Shell, Playbook-Aufruf, Scheduler oder neue Remote-Abfrage.
Der Katalog wird lokal aus den vertrauenswürdigen installierten CLI-Buildern und deren tatsächlichen argparse-Definitionen erzeugt, einschließlich verschachtelter Inventarkommandos und des lokalen Hilfsprogramms für Backup-Nachweise. Alle 201 Diagnose-/Verifikationskommandonamen sind enthalten; Aliase verweisen auf primäre Programme, nicht auf duplizierte Operationen. Die Katalogkommandos selbst werden ebenfalls beschrieben.
Die bestehende catalog.json des Repositorys für Störungsszenarien/Playbooks ist separat und bleibt unverändert. Keiner der beiden Kataloge erteilt eine Änderungsberechtigung.

Operations-IDs entsprechen bestehenden tool_id-Werten der Ein-Host-Ergebnisse (z. B. disk.usage, cpu.sample, network.dns, verify.https).
Lokale Inventar-/Hilfsprogramm-/Katalog-IDs sind Kennungen zur Erkundung, keine Behauptung, dass deren bestehende Ausgabe denselben Ergebnisrahmen verwendet. Werkzeug- und Kommandotokens, deklarierte Parameter, Standardwerte, Auswahlmöglichkeiten, wiederholbare Argumente, Backend, Ausführungsperspektive, Beschreibungen, Hinweise auf Voraussetzungen, Berechtigungsannahmen, Hinweise auf Nebenwirkungen und Dokumentationslinks werden zurückgegeben. Gemeinsame Inventaroptionen sind separat; Profilverwaltung verwendet keinen Inventar-Geltungsbereich. Parser-Pflichtoptionen sind nicht die vollständigen Laufzeitanforderungen (z. B. inventory remove --apply, exakter Zielname, Portgrenzen, Anbieterunterstützung und Dateivalidierung).
Niemals ein Shell-Kommando durch Zusammenfügen nicht vertrauenswürdiger Werte konstruieren.
Der Katalog validiert keine Zielfähigkeiten oder Berechtigungen.

Alle Katalogergebnisse sind JSON (eingerückter Textmodus oder kompaktes JSON).
Ergebnisrahmen schema_version 1: toolbox_version, tool_id, status, exit_code, data. Der Katalogdateninhalt ergänzt eine eigene schema_version und Operationsmetadaten. Noch kein exaktes Ausgabeschema pro Operation: die jeweilige Werkzeugdokumentation heranziehen und unbekannte/fehlgeschlagene Beobachtungen erhalten.
Exitcode 3: unbekanntes Werkzeug/ID/ungültige Suche; Exitcode 5: fehlende lokale Ad-hoc-Voraussetzung in doctor; Exitcode 7: Fehler beim Katalogaufbau. argparse-Syntaxfehler behalten Exitcode 2. --version gibt die reine Versionsangabe aus.
doctor erkennt ausschließlich die lokale Verfügbarkeit ausführbarer Programme und PyYAML-Paketmetadaten; es führt keine Programme aus und prüft keine Kompatibilität, Inventare, SSH- oder Remote-Abhängigkeiten. Das Vorhandensein von ansible-playbook ist informativ, bis der Playbook-Runner implementiert ist. inventory doctor separat zur Validierung des ausgewählten Inventars verwenden.

CI prüft die Abdeckung gegenüber den installierten Skriptdeklarationen, Parametermetadaten, exakte IDs, Filter, rein lokales Verhalten und Installation/Deinstallation.
Katalogmetadaten beschreiben die rein lesende Absicht, keine nebenwirkungsfreie Ausführung oder Berechtigung. Bestehende Inventar-Änderungskommandos werden separat gekennzeichnet, nicht stillschweigend als Diagnosen eingestuft.
Zielabnahme, detaillierte Ausgabeschemata, Executor-Härtung, Dry-Run-Konsistenz und Ausführung katalogregistrierter Playbooks bleiben separate Meilensteine.
