<!-- Deutsche Übersetzung von INACTIVE-SERVICE-ACTIVATION.md; Quellstand: e166b485469aabb934f0f401b1f95af38dbaa052. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# H14 — Explizit gewünschter Start eines inaktiven Testdienstes (0.31.9)

Nicht abgenommener Implementierungskandidat für eine entbehrliche Debian-12-VM.
Dieselbe feste sasd-lab-recovery.service und exakte Testdatei-Bytes wie bei der [Wiederherstellung ausgefallener Dienste](FAILED-SERVICE-RECOVERY.md). Keine beliebige Unit-Auswahl, Produktionsnutzung, kein playbookctl apply, keine Bereitstellung oder sudoers-Freigabe.

## Absicht ist von Beobachtung getrennt

Ein inaktiver Dienst kann absichtlich gestoppt sein. Der Operator muss unabhängig den gewünschten laufenden Zustand, das Fehlen einer administrativen Sperre/eines Wartungsverbots und ein Ruhefenster bestätigen. Dies sind explizite Bestätigungen des Operators, kein automatisch erkannter Sperrzustand oder eine Berechtigungsgrenze. Eine Freigabe zur Wiederherstellung eines ausgefallenen Dienstes ist keine Aktivierungsfreigabe.

| Beobachteter Zustand | Verhalten |
| --- | --- |
| loaded, inactive/dead, MainPID=0, Result=success | Für einen Start zulässig |
| loaded, active/running | Keine Aktion; bei Apply verifizieren |
| failed, inactive mit nicht erfolgreichem Ergebnis oder Übergangszustand | Zurückweisen |
| masked, fehlende, veränderte Unit, Drop-ins oder ausstehender Reload | Zurückweisen |
| Nicht freigegebene Absicht oder administrative Sperre | Zurückweisen |

Alle bestehenden Testkonstellationsprüfungen bleiben erhalten: root-eigene vertrauenswürdige Pfade, exakter SHA-256 von Unit und statischer Health-Antwort, festes Fragment, statische Unit, keine zusätzlichen ausgelieferten Dateien, keine OnFailure-/OnSuccess-Aktionen, keine ausstehenden Jobs, freier Port bei inaktivem Zustand und unmittelbare erneute Zustandsprüfung. Wirksame Konfiguration, Abhängigkeiten, Trigger, Konsolenzugriff und Hostidentität unabhängig prüfen. Nativer Start kann Abhängigkeiten aktivieren; diese Beobachtungen sind keine atomare Sperre. Kein reset-failed, enable, restart, unmask, stop, daemon-reload, Job-Abbruch, automatische Wiederholung oder Rollback. Start verändert die Boot-Aktivierung nicht.

## Manuelles Laborexperiment

Entbehrlichen Snapshot und Testvorbereitung aus FAILED-SERVICE-RECOVERY.md verwenden. Einen sauberen inactive/dead-Testdienst herstellen, z. B. nach manuellem Stoppen des überprüften Testdienstes auf dieser VM. Niemals einen realen Dienst stoppen oder aktivieren (enable), um diesen Kandidaten zu testen. Gewünschten Start und Fehlen administrativer Sperre vor Ausführung bestätigen. Privates JSON-Beispiel:

    {
      "sasd_allow_inactive_service_activation": true,
      "sasd_activation_disposable_lab": true,
      "sasd_activation_fixture_reviewed": true,
      "sasd_activation_quiescent": true,
      "sasd_activation_lab_host": "lab01",
      "sasd_activation_unit": "sasd-lab-recovery.service",
      "sasd_activation_desired_state": "running",
      "sasd_activation_no_admin_hold": true
    }

Keine globalen oder alarmgelieferten Freigaben verwenden, keine Tasks überspringen oder internen Variablen überschreiben. svcctl status/dependencies und logctl unit für rein lesende Nachweise verwenden. Ausschließlich auf der verifizierten entbehrlichen VM und mit separat freigegebenem Root-Kontext aus vertrauenswürdigem Checkout:

    ansible-playbook -i /secure/lab.yml playbooks/maintain/services/inactive-service-activation.yml --limit lab01 --become --ask-become-pass -e @/secure/activation-lab.json --check

Check-Modus beobachtet ausschließlich; kein Start oder HTTP-Abfrage. Ergebnisse prüfen und Absicht und Ruhezustand erneut bestätigen. Erst nach separater Freigabe ohne --check auf dieser VM wiederholen. Ein nativer start --job-mode=fail (30 s Timeout), wenn zulässig. Ein Timeout kann einen Manager-Job hinterlassen. Frische Zustandsbeobachtungen und festes GET über Ziel-Loopback müssen unabhängig active/running, HTTP 200 und exakt synthetischen Body bestätigen, mit stabil beobachteter PID und Invocation-ID. Nativer Fehler bleibt Fehler, auch wenn später active beobachtet wird. Bereitschaftswartezeit ist keine Aktionswiederholung. Abfragen und Einschränkungen entsprechen der Wiederherstellung ausgefallener Dienste; URI-Socket-Timeout ist kein hartes Body-Größenlimit. Normale systemd-Logs und dynamische Benutzerartefakte können entstehen. Keine Aussage über dauerhafte Funktionsfähigkeit oder Authentifizierung der Prozesseigentümerschaft. Snapshot-Wiederherstellung ist das Labor-Rollback, kein automatisches Stoppen des Dienstes.

Anschließend Dienstzustand unabhängig verifizieren:

    verifyctl service -g lab01 --unit sasd-lab-recovery.service --format json

Exitcode 0 UND explizit data.verification_passed=true verlangen. Diese reine Zustandsprüfung kann die Ziel-Loopback-HTTP-Bedingung nicht ersetzen.

## Laborabnahme (nicht ausgeführt)

| Fall | Erwartung |
| --- | --- |
| Fehlende Aktivierungsfreigabe oder ausschließlich Wiederherstellungsfreigabe | Zurückweisen |
| Gewünschter Zustand stopped/unknown, administrative Sperre, Booleans als Strings | Zurückweisen |
| Falscher Host/OS/Unit/Konto oder veränderte Testkonstellation | Zurückweisen |
| Inactive/dead, vorheriges Ergebnis erfolgreich, MainPID=0 | Für einen Start zulässig |
| Failed oder inactive mit nicht erfolgreichem Ergebnis/MainPID ungleich 0 | Zurückweisen |
| Bereits active/running | Kein Start; verifizieren |
| Übergangszustand, masked, ausstehende Jobs oder belegter Port | Zurückweisen |
| Check-Modus | Keine Mutation |
| Nativer Timeout oder Startlimitfehler | Fehler/unbekannt, keine Wiederholung |
| HTTP-Abweichung oder wechselnde Invocation/PID | Fehler |
| Unit-Aktivierung vor/nach Operation | Bleibt static |

Die CI-Matrix für Zustandsvoraussetzungen führt ausschließlich die tatsächliche Assertion mit synthetischen Manager-Beobachtungen aus. Sie prüft keinen laufenden Dienst und validiert nicht den gesamten positiven Apply-Pfad. Exakte Versionen, Unit-Zustand vor/nach der Operation, natives Ergebnis, HTTP-Bedingung und private Journalnachweise auf der VM dokumentieren. Snapshot zwischen Fällen wiederherstellen. Allgemeine Dienstaktivierung bleibt außerhalb des Umfangs; keine Freigabe oder H14-Abnahme behauptet.

## 0.31.11 Konsolidierung

Den überprüften active/running-Zustand vor Kontakt mit dem HTTP-Endpunkt des Testdienstes verlangen. Wird der Start übersprungen, den anfänglichen laufenden Zustand und unverändert beobachtete MainPID/InvocationID während der Verifikation verlangen. Hat der anfängliche Zustand eine Aktion erfordert, sind übersprungene oder fehlende native Ausführung kein Erfolg. Bestehende unabhängige abschließende HTTP- und Zustandsbedingungen bleiben erhalten.
