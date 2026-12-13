<!-- Deutsche Übersetzung von SVCCTL.md; Quellstand: ab457c48bfa278291738f3088df96c8889c38704. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# svcctl 0.8.0 – M09 rein lesende Dienstdiagnosen

Diese CLI verwendet den gemeinsamen Ein-Host-Executor und das Inventar. Keine neuen Python-Abhängigkeiten; auf dem Ziel sind systemd, Python und GNU timeout/env erforderlich. Keine Änderungen von Dienstzuständen, daemon-reload, Paketinstallation, Rechteerhöhung, Zeitplanung oder Monitoring-Integration.

Beispiele für einen vorhandenen freigegebenen Testhost:

    svcctl list -g lab01
    svcctl -g failed lab01
    svcctl status lab01 -g --unit ssh.service
    svcctl resources -g lab01 --unit ssh.service --format json
    svcctl verify --profile rnd lab01 --unit ssh.service

Den tatsächlichen Unit-Namen der ausgewählten Distribution verwenden (z. B. ssh.service unter Debian, sshd.service unter vielen anderen Distributionen). Keine Vermutungen über Aliase.

| Kommando | Backend / Umfang |
| --- | --- |
| list | systemctl list-units --type=service --all: geladene Service-Units |
| status | systemctl show: Zustand, Unit-Dateizustand, Haupt-PID, letztes Ausführungsergebnis, ausgewählte Beziehungen und Ergebnisse von Bedingungen/Assertions |
| failed | systemctl list-units --state=failed: alle fehlgeschlagenen Unit-Typen |
| enabled | systemctl list-unit-files --type=service --state=enabled,enabled-runtime |
| timers | systemctl list-timers --all |
| dependencies | systemctl list-dependencies --all für einen Dienst; Sicht des Managers, keine vollständige Abhängigkeitsprüfung |
| sockets | systemctl list-sockets --all |
| resources | ausgewählte Eigenschaften der CPU-, Speicher-, Task- und I/O-Ressourcenabrechnung |
| restart-count | NRestarts: Zähler automatischer Neustarts, nicht sämtliche Starts über die Lebensdauer |
| verify | explizite Prüfung auf geladen und aktiv, nicht die Funktionsfähigkeit der Anwendung |

Die fünf Detailkommandos (status, dependencies, resources, restart-count, verify) erfordern --unit NAME.service. Nur herkömmliche ASCII-Namen und explizite Instanzen (z. B. worker@lab-01.service) werden akzeptiert. Glob-Muster, Pfade, Unit-Templates, andere Suffixe und beliebige Flags werden verweigert. Keine beliebigen Eigenschaftslisten, ExecStart-Inhalte, Umgebungsvariablen oder Journalabfragen.

Alle Abfragen sind durch ein Remote-Kommando-Timeout von 20 Sekunden und die übliche Controller-Frist (standardmäßig 30 Sekunden; --timeout 1–120) begrenzt. Ausgabe und Exitcodes folgen dem gemeinsamen Schema. Auflistungen/Abhängigkeiten behalten den nativen Text; show-Ergebnisse enthalten ausgewählte Schlüssel-/Wert-Eigenschaften. Ressourcenzähler sind numerisch, soweit verfügbar; null bedeutet nicht unterstützt, nicht gesetzt, unbegrenzt oder einen besonderen Kennwert, niemals den Zahlenwert 0. CPUUsageNSec ist die kumulative CPU-Zeit in Nanosekunden.
Die Verfügbarkeit der Ressourcenabrechnung hängt von systemd-Version, Kernel, Cgroup und Unit-Einstellungen ab; eine Abfrage aktiviert die Abrechnung nicht. Eine erfolgreiche status-Abfrage kann einen inaktiven oder fehlgeschlagenen Dienst beobachten und trotzdem Exitcode 0 liefern. Ein Fehler der nativen Abfrage bleibt ein Fehler (einschließlich Fehlern bei nicht existierenden Units); er wird nicht stillschweigend in eine erfolgreiche Diagnose umgewandelt. Verify liefert 7 mit verification_failed, wenn eine abgeschlossene Abfrage einen anderen Zustand als geladen+aktiv beobachtet. Ein inaktiver oneshot-Dienst kann normal sein; verify nur für Units verwenden, die aktiv bleiben sollen. Anwendungsspezifische Funktionsprüfungen (HTTP/DNS/Datenbank usw.) sind separate bestehende verifyctl-Operationen; siehe VERIFYCTL.md. Nicht verfügbares NRestarts ergibt 7, keinen erfundenen Nullwert.

Bestehende failed-units- und timers-Playbooks bleiben erhalten. Die Einzelkommandos können bei späterer Konsolidierung wiederverwendet werden. start/stop/restart/reload bleiben bewusst kontrollierten Wartungs-Playbooks mit expliziter Freigabe, Vorbedingungen und unabhängiger Verifikation vorbehalten. Niemals pauschales sudo für dieses Werkzeug bereitstellen. Diagnosebeschreibungen, Abhängigkeitsnamen und Ressourcendaten können sensibel sein; Ergebnisse privat halten.

CI führt simulierte Negativ- und Positivtests sowie, sofern ein systemd-Manager zugänglich ist, tatsächliche rein lesende native Ansible-Kommandos auf dem entbehrlichen lokalen Runner aus. Ein übersprungener Manager-Test ist kein erfolgreicher systemd-Integrationstest. Reales SSH sowie die Abnahme für Debian Bookworm, Rocky und openSUSE stehen weiterhin aus.

Referenzen:
- https://www.freedesktop.org/software/systemd/man/latest/systemctl.html
- https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html
- https://www.freedesktop.org/software/systemd/man/latest/systemd.resource-control.html


## 0.31.3 Nachweise exakter Dienstbeziehungen

`status` ergänzt Requires, Wants, Requisite, BindsTo, After, Before, PartOf, Conflicts, ConditionResult und AssertResult in der festen Eigenschaftsliste. Dies sind rohe Manager-Eigenschaften, kein Kausalgraph. Leere und fehlende Felder unterscheiden sich; keine Traversierung oder Aktion. Die Ausgabe unterliegt weiterhin den bestehenden gemeinsamen Grenzen und kann private Unit-Namen enthalten. Siehe [Phase-A-Dienstnachweise](PHASE-A-SERVICE-VERIFICATION.md).
