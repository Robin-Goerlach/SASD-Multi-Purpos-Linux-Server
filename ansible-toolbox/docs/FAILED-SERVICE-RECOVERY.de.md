<!-- Deutsche Übersetzung von FAILED-SERVICE-RECOVERY.md; Quellstand: e166b485469aabb934f0f401b1f95af38dbaa052. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# H14 — Wiederherstellung eines fest vorgegebenen ausgefallenen HTTP-Testdienstes (0.31.8)

Nicht abgenommener Implementierungskandidat für eine entbehrliche Debian-12-VM. Unterstützt bewusst exakt sasd-lab-recovery.service, nicht beliebige installierte Dienste. Keine Produktionsausführung, kein playbookctl apply, keine sudoers-Freigabe, Bereitstellung oder Installation durch das Playbook.

## Vertrag

Die überprüfte Unit in examples/service-recovery verwendet den vorhandenen HTTP-Server der Python-Standardbibliothek des Ziels, ausschließlich Loopback (127.0.0.1:18765), mit einer öffentlichen synthetischen health.txt-Antwort, einem dynamischen unprivilegierten Benutzer, ohne Restart-Richtlinie und mit grundlegender systemd-Sandboxing-Konfiguration. Der Testdienst ist kein Produktions-Webserver. Ein Root-Operator muss die Testkonstellation ausschließlich auf einer entbehrlichen Snapshot-VM manuell vorbereiten und überprüfen. Niemals auf inf01 oder einem anderen realen Infrastrukturhost installieren. Keine neue Laufzeitpaketabhängigkeit neben vorhandenem Python, systemd, GNU-Werkzeugen und iproute2.

Das Playbook validiert genau einen freigegebenen Host und die feste Unit, explizite Laborfreigabe, Root-Kontext und Debian 12. Es prüft Verzeichniseigentümerschaft/-typ/-modus, exakten SHA-256 der Testdateien und synthetischen Antwort, reguläre Dateien mit genau einem Hardlink und keine weiteren ausgelieferten Einträge. Exaktes Manager-Fragment, statische Unit, keine Drop-ins, kein ausstehender daemon reload, keine OnFailure-/OnSuccess-Aktionen sowie überprüfter Typ und Restart-Einstellung sind erforderlich. Eine beobachtete leere Job-Warteschlange und ungenutzter Port sind erforderlich, bevor ein ausgefallener Testdienst gestartet werden kann. Manuelle Überprüfung muss die wirksame Unit-Konfiguration, alle relevanten Abhängigkeiten, Aliase und Trigger, Hostidentität, Konsolenzugriff und Ruhezustand feststellen. Beobachtungen sind keine atomare Sperre; ein Start kann auch systemd-Abhängigkeiten aktivieren. Niemals behaupten, es gebe keine Auswirkungen auf Abhängigkeiten. Keine allgemeine graphbasierte Entscheidung, kein Zurücksetzen des Startlimits, stop, restart, enable, unmask, daemon-reload, Wiederholung oder Rollback.

Ausschließlich loaded mit failed/Substate failed, MainPID=0 und Result=exit-code können einen nativen systemctl start --job-mode=fail auslösen. Bereits active/running wird ohne Aktion geprüft. Inactive, masked, fehlende und Übergangszustände werden zurückgewiesen. Fehlernachweise unabhängig vor Freigabe erhalten; keine Logs werden gelöscht. Die native Aktion hat 30 s Timeout; ein Timeout kann einen Manager-Job oder veränderten Zustand hinterlassen. Kein Job-Abbruch oder Wiederholung. Andere Abfragen verwenden 20 s Timeout; Bereitschaftswartezeit 5 s; URI-Socket-Timeout 5 s, und der Ansible-Transport hat seine üblichen Grenzen. Bereitschafts-Polling ist keine Aktionswiederholung.

## Manuelles Laborexperiment

Konsolenzugriff auf eine bestätigte entbehrliche Bookworm-VM und Snapshot verwenden. Vor dem Experiment Beispiel-Unit und Health-Datei überprüfen und die exakten Bytes manuell als root:root 0644 unter /etc/systemd/system/sasd-lab-recovery.service und /var/lib/sasd-lab-recovery/health.txt bereitstellen. Das Verzeichnis muss root:root 0755 sein und ausschließlich health.txt enthalten. Bestehende Pfade prüfen und bei Konflikten abbrechen; keine bestehenden Dateien überschreiben. Unit mit systemd-analyze verify prüfen, während der Testvorbereitung manuell über daemon-reload laden, niemals aktivieren (enable). Keine Konfigurationsmanagement-Operation installiert die Testkonstellation. Erwartete normale Antwort und Fehlerzustand durch ein kontrolliertes Portkonfliktexperiment auf dieser VM herstellen; den konkurrierenden entbehrlichen Listener vor Wiederherstellung freigeben. Journal und Fehlernachweise erhalten. Erreichen der Startlimits vermeiden. Niemals reset-failed allein zum Bestehen der Prüfung verwenden. Snapshot zwischen Fällen wiederherstellen.

Privates JSON-Beispiel; tatsächlichen Host und Testkonstellation unabhängig verifizieren:

    {
      "sasd_allow_failed_service_recovery": true,
      "sasd_recovery_disposable_lab": true,
      "sasd_recovery_fixture_reviewed": true,
      "sasd_recovery_quiescent": true,
      "sasd_recovery_evidence_preserved": true,
      "sasd_recovery_lab_host": "lab01",
      "sasd_recovery_unit": "sasd-lab-recovery.service"
    }

Bestehendes svcctl status/dependencies und logctl unit für rein lesende Nachweise verwenden. Mit vertrauenswürdigem Checkout, freigegebenem bestehendem Root-Kontext, privatem Inventar und JSON zuerst ausschließlich auf der bestätigten VM ausführen:

    ansible-playbook -i /secure/lab.yml playbooks/maintain/services/failed-service-recovery.yml --limit lab01 --become --ask-become-pass -e @/secure/recovery-lab.json --check

Check-Modus beobachtet ausschließlich; kein Start oder HTTP-Abfrage. Vor Apply prüfen. Erst nach separater Freigabe auf der entbehrlichen VM ohne --check wiederholen. Keine globale Freigabe, nicht vertrauenswürdige Extra-Vars, Überspringen von Tasks oder Überschreiben interner Variablen. Vor Start erneut beobachten; einmal versuchen. Nachprüfungen sind ein frisches systemd show und ein GET über Ziel-Loopback mit erwartetem HTTP 200 UND exakt synthetischem Body. Keine Redirects, Proxys oder netrc. Zustand und HTTP müssen übereinstimmen, mit derselben beobachteten Invocation/PID vor und nach GET. Ein erfolgreicher Start allein ist kein Erfolg. Die URI-Antwort wird nicht protokolliert. Die kleine vertrauenswürdige Testantwort wird erwartet; dies ist kein allgemeiner begrenzter Antwortparser oder eine Sandbox gegen einen bösartigen Listener. Die HTTP-Abfrage authentifiziert die Prozesseigentümerschaft nicht; überprüfte Testkonstellation und Ruhezustand bleiben erforderlich. Eine einzelne Antwort ist keine dauerhafte Funktionsfähigkeit. Gewöhnliche systemd-Logs, dynamische Benutzer und Laufzeitartefakte sind möglich.

Anschließend bestehende unabhängige Dienstverifikation verwenden:

    verifyctl service -g lab01 --unit sasd-lab-recovery.service --format json

Exitcode 0 UND explizit data.verification_passed=true verlangen. Diese reine Zustandsprüfung ersetzt nicht die Ziel-Loopback-HTTP-Prüfung.
Controllerseitiges verifyctl HTTP verwendet die Inventaradresse, kann daher diesen ausschließlich auf Loopback erreichbaren Dienst nicht von einem entfernten Controller verifizieren.

## Abnahmematrix — noch keine VM-Ausführung

| Fall | Erwartung |
| --- | --- |
| Fehlende Freigabe, falscher Host/OS/Konto oder Unit | Vor Aktion zurückweisen |
| Veränderte Unit/Health-Datei, zusätzliche ausgelieferte Dateien, Symlink/Drop-in | Zurückweisen |
| Masked, fehlender, inaktiver oder Übergangszustand | Zurückweisen |
| Fehlgeschlagener Start aus anderem Grund als exit-code | Zurückweisen |
| Ausstehende Jobs oder belegter Port | Zurückweisen |
| Gültiger Check-Modus | Rein lesende Beobachtungen |
| Ausgefallener Testdienst und freier Port | Ein Start, active/running und exakte HTTP-Antwort |
| Bereits laufender Testdienst | Kein Start, unabhängige Verifikation |
| Startlimit oder Timeout/nativer Status ungleich 0 | Fehler/unbekannt, kein Reset oder Wiederholung |
| Aktiv, aber falsche HTTP-Antwort | Fehler |
| Invocation/PID-Änderungen oder fehlende Nachprüfung | Fehler/unbekannt |

Commit, Versionen, exakte Testdatei-Bytes, Unit-Zustand vor/nach der Operation, nativen Status, HTTP-Bedingung und private Journalnachweise dokumentieren. Keine praktische SSH-, systemd-Änderungs- oder Produktionsabnahme. Allgemeine Dienstwiederherstellung bleibt nicht implementiert. Nächste Arbeit ist der separate inaktive Fall.

## 0.31.11 Konsolidierung

Den überprüften active/running-Zustand vor Kontakt mit dem HTTP-Endpunkt des Testdienstes verlangen. Wird der Start übersprungen, den anfänglichen laufenden Zustand und unverändert beobachtete MainPID/InvocationID während der Verifikation verlangen. Hat der anfängliche Zustand eine Aktion erfordert, sind übersprungene oder fehlende native Ausführung kein Erfolg. Bestehende unabhängige abschließende HTTP- und Zustandsbedingungen bleiben erhalten.
