<!-- Deutsche Übersetzung von RESULT-CONTRACT.md; Quellstand: 9a94434fc25fa07405d868aab2f12a321d126267. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# Gemeinsamer Ergebnisvertrag — Schema 1, Toolbox 0.27+

Umfang: die 201 Diagnose-/Verifikationsbefehle für einen einzelnen Host, die run_cli verwenden. Inventar-CRUD/Export, das lokale Hilfsprogramm für Backup-Nachweise, Katalog und künftige Playbook-Ergebnisse haben eigene Verträge. Siehe schemas/single-host-v1.schema.json für den gemeinsamen Ergebnisrahmen, nicht für jedes operationsspezifische Feld. Das Schema ist ein Dokumentationsartefakt, keine neue Laufzeitabhängigkeit oder Garantie automatischer Validierung. Älteren Ergebnissen vor 0.27 fehlen die Ausführungsmodus-Felder.

| Feld | Bedeutung |
| --- | --- |
| schema_version | 1 |
| tool_id / host | exakt registrierte Operation und angeforderter Inventarhost |
| request_id | pro Aufruf auf dem Controller erzeugte UUID |
| started_at_utc / finished_at_utc | UTC-Zeitstempel der Systemuhr des Controllers |
| elapsed_ms | gesamte monotone Laufzeit der CLI |
| duration_ms / backend_rc | optionale Backend-Laufzeit und nativer Backend-Code |
| execution_mode | execute oder preview |
| probe_invoked | Abfragefunktion aufgerufen, kein Beweis für tatsächlich ausgeführtes Remote-Kommando |
| changed | false bei lesender Absicht, kein Ausschluss gewöhnlicher Nebenwirkungen |
| status / exit_code | Ergebnis und Prozesscode |
| data | operationsspezifischer Nachweis; bei abgefangenen Parsing-Fehlern leer |
| inventory / note / error | optionale Angaben zu Ort, Interpretation oder Fehler |

0: abgeschlossene Beobachtung (Status ok) oder gültige lokale Vorschau (Status planned).
2: Syntaxfehler vor Erzeugung des Ergebnisrahmens, argparse-stderr. 3: ungültiges Inventar, Ziel oder Operationsparameter. 4: Verbindungs-/Abfragefehler. 5: Voraussetzung fehlt, Operation nicht unterstützt oder lokaler I/O-Fehler. 6: Fristüberschreitung/Timeout. 7: Ausführungs-, Parsing-, Ausgabelimit- oder Verifikationsfehler. Native Codes bleiben separat. Unerwartete Interpreter-/Laufzeitfehler oder Unterbrechungen können dazu führen, dass kein Ergebnisrahmen ausgegeben wird; Aufrufer müssen bei fehlender/ungültiger Ausgabe sicher abbrechen. Aus einem Diagnose-Exitcode nicht auf einen gesunden Host schließen.

## Lokaler Dry-Run

    diskctl usage -g lab01 --dry-run --format json
    verifyctl https -g lab01 --port 443 --name lab.example --path /health --expect-status 200 --dry-run

Jede registrierte Diagnose-/Verifikations-CLI akzeptiert --dry-run nach dem Kommando. Geltungsbereichsoptionen funktionieren weiterhin vor/nach dem Kommando. Die Vorschau validiert das lokal gewählte Inventar und das exakte aktive Nicht-root-Ziel, deklarierte Parameter, Timeout und statische operationsspezifische Beschränkungen. Sie ruft die Abfrage nicht auf, führt kein Programm aus, nimmt keine DNS-Auflösung vor, verbindet sich nicht, prüft keine Zielvoraussetzungen, erkennt keinen Paketanbieter und untersucht kein Zertifikat. Sie gibt keinen ausführbaren Shell-Befehl aus und behauptet nicht, dass die tatsächliche Operation gelingen würde. Laufzeitprüfungen bleiben maßgeblich; anbieterspezifische Beschränkungen (z. B. APT-Architektursuffixe) können erst während der Ausführung vollständig festgestellt werden. Die lokale Vorschau kann Inventar- oder Zieländerungen zwischen Vorschau und Ausführung nicht ausschließen. Die bestehenden mutationsspezifischen Freigaberegeln des Inventars bleiben unverändert.

Beispiel einer erfolgreichen Vorschau:

    {"execution_mode":"preview","probe_invoked":false,"status":"planned","exit_code":0,
     "changed":false,"data":{"local_validation_passed":true,
     "verification_passed":null,"target_readiness":"not_checked","timeout_seconds":30}}

Dies ist ein Auszug, kein vollständiger Ergebnisrahmen. Eine Vorschau ist NIEMALS ein Verifikationsnachweis. Ein Aufrufer muss für eine abgeschlossene Beobachtung Modus execute, Status ok, Prozess- und Ergebnis-Exitcode 0 sowie übereinstimmende Host-/Werkzeugidentität verlangen. Für verifyctl zusätzlich ausdrücklich data.verification_passed true verlangen; bei anderen Operationsfamilien die dokumentierte Bedeutung prüfen. Niemals beliebige argv aus einem Ergebnis oder Katalog ausführen. Ergebnisse privat halten; native Logs und Gerätenamen können vertraulich sein. Die CLI stellt keinen persistenten Ergebnisspeicher bereit.
