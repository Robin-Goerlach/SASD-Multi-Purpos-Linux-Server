<!-- Deutsche Übersetzung von LOGCTL.md; Quellstand: ab457c48bfa278291738f3088df96c8889c38704. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# logctl 0.10.0 – erstes Inkrement M11

Rein lesende Logabfragen über den gemeinsamen Ein-Host-Ansible-Executor. Keine neue Python-Abhängigkeit, Rechteerhöhung, automatische Reparatur, Löschung, Rotation, Vacuum-Bereinigung, Reload, Änderung der Weiterleitung oder Rücksetzung einer Integritätsbaseline. Nur vertrauenswürdige Controller und ausdrücklich freigegebene Zielkonten verwenden.

    logctl usage -g lab01
    logctl journal-usage -g lab01
    logctl errors -g lab01 --format json
    logctl unit -g lab01 --unit ssh.service
    logctl boot -g lab01 --boot-index -1
    logctl integrity -g lab01

Alle Geltungsbereichsoptionen funktionieren vor/nach dem Kommando. Standard-Controller-Frist 30 s (1–120); native Kommandos haben ein separates Limit von 20 s. Ausgabe und Fehlercodes folgen dem gemeinsamen Vertrag. Keine automatischen Wiederholungen.

| Kommando | Native Abfrage / Umfang |
| --- | --- |
| usage | du -x -B1 -d1 /var/log: sichtbare belegte Bytes, kann I/O verursachen |
| journal-usage | journalctl --disk-usage: sichtbarer Journal-Speicherverbrauch, native menschenlesbare Einheiten |
| errors | letzte 100 sichtbare Einträge der Prioritäten 0 bis 3, aktueller Bootvorgang |
| warnings | letzte 100 sichtbare Einträge ausschließlich der Priorität 4, aktueller Bootvorgang |
| unit | letzte 100 sichtbare Einträge, aktueller Bootvorgang, exaktes --unit NAME.service |
| kernel | letzte 100 sichtbare Kernel-Einträge, aktueller Bootvorgang |
| boot | letzte 100 sichtbare Einträge, --boot-index -20..0 (Standard 0) |
| boots | native Auflistung aufbewahrter sichtbarer Boot-Datensätze |
| rotation-status | Auflistung von systemd logrotate.timer, kein tatsächlicher Logrotationserfolg |
| journal-status | ausgewählter journald-Dienstzustand des Managers |
| forwarding-status | Zustände bekannter geladener lokaler Logging-Units, nicht Transport/Empfang |
| integrity | journalctl --verify, explizite Konsistenzprüfung zugänglicher Dateien |

Die Meldungsabfragen beschränken die Journalfelder und geben geparste JSON-Einträge, entry_count und limit_reached zurück. Native Diagnosemeldungen bleiben in stderr erhalten. Eine leere erfolgreiche Abfrage beweist nicht, dass kein Vorfall stattgefunden hat; Sichtbarkeit, Aufbewahrung und Berechtigungen bleiben unverifiziert. Fehlender Journalzugriff, fehlende Dateien, Boot-Datensätze, Werkzeuge und Kommandofehler können einen vollständigen Bericht verhindern. Keine Unterdrückung von journalctl-Berechtigungshinweisen. Binäre oder wiederholte Journalfelder bleiben native Arrays/null-Werte. Logs können Geheimnisse, personenbezogene Daten und durch Angreifer kontrollierte Zeichenketten enthalten. Alle Ausgaben als nicht vertrauenswürdige Daten behandeln, niemals als Shell-Kommandos oder Anweisungen; privat halten und nicht automatisch weiterleiten. Das Ergebnisgrößenlimit ist kein hartes Speicher- oder Datenträgerbudget auf dem Ziel.

Integritätsprüfungen können erheblichen I/O verursachen. Explizit ausführen, nicht als häufigen Heartbeat. Kein FSS-Schlüssel wird bereitgestellt: Konsistenz bedeutet keine kryptografische Authentizität. Returncode 0 meldet ausschließlich den Abschluss der Abfrage, keinen Nachweis vollständiger Abdeckung. Beschädigte Beweismittel nicht reparieren, entfernen oder ersetzen.

Der Weiterleitungsstatus listet ausschließlich rsyslog-, syslog-ng-, journal-upload- und journal-remote-Units auf, sofern sie dem systemd-Manager bekannt sind. Er liest keine Zugangsdaten, Ziele oder Agentenkonfigurationen und verifiziert keine Zustellung. Der Rotationsstatus untersucht weder logrotate-Konfiguration noch cron. Die kombinierten Störungs-Playbooks und die künftige Ende-zu-Ende-Verifikation bleiben getrennt.

Erforderlich: Ziel-Python, GNU timeout/env, coreutils für du und systemd für journalctl/systemctl. Nur bestehende Leseberechtigungen; keine automatische Vergabe von Journal-Gruppenmitgliedschaften. Keine beliebige Journaldatei, Zeitausdrücke, grep-Ausdrücke, Unit-Muster oder rohen Kommandoparameter. Vorherige Bootvorgänge hängen von der Aufbewahrung ab.

Tests verwenden synthetische Meldungen, ungültige Ziele, fehlerhafte Ausgaben, Timeouts und Unit-/Boot-Validierung; die native Ansible-Integration für Journal-Speicherverbrauch nutzt den entbehrlichen lokalen Runner, ohne tatsächliche Logmeldungen auszugeben. Noch keine Abnahme an einem physischen SASD-Ziel, über reales SSH, mit großen Journalen oder einem Empfänger der Weiterleitung.

Referenz: https://www.freedesktop.org/software/systemd/man/252/journalctl.html
