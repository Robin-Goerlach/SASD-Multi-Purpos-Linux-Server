# Codex auf dem SASD-Infrastrukturserver

## Beginn jeder Sitzung

1. Lies `README.md`, `docs/CODEX-RUNBOOK.md` und `docs/INSTALLATION.md` vollständig. Lies zusätzlich `docs/PIHOLE.md`, wenn DNS oder Pi-hole zum Auftrag gehört.
   Für produktive Inbetriebnahme gehören außerdem `docs/HARDENING.md`, `docs/INTEGRITY.md`, `docs/MONITORING.md`, `docs/CENTRAL-LOGGING.md`, `docs/CERTIFICATES.md` und `docs/BACKUP-RECOVERY.md` zur Pflichtlektüre.
2. Führe `./codex-start.sh` aus. Werte `local/host-facts.json` selbst aus und verlasse dich nicht ausschließlich auf dessen Klassifikation.
3. Stelle fest, ob du auf `inf01.kle.rnd.sasd.de` oder auf einer Entwicklungsmaschine arbeitest. Außerhalb eines unterstützten Debian-/Raspberry-Pi-OS-systemd-Zielhosts darfst du nur Inventare generieren, Dokumentation bearbeiten und Tests ausführen.
4. Vergleiche alle Beispielwerte mit der realen Hardware, den Routen und aktiven Diensten. Berichte konkrete Abweichungen vor einer Netzänderung.

## Vorgesehener Sollzustand

- `eth0` bleibt beim vorhandenen Netzwerkmanager und dient als kabelgebundener Uplink in `192.168.20.0/24`.
- `wlan0` ist ausschließlich der Access Point `SASD-RND` mit `192.168.21.1/24`.
- DHCP bedient nur WLAN-Clients. Das WLAN erhält kein Standardgateway.
- Routing, NAT und Bridging bleiben ausgeschaltet.
- OpenSSH akzeptiert auf der WLAN-Adresse nur Schlüssel eines ausdrücklich zugelassenen Nicht-root-Kontos.
- Wenn Pi-hole beauftragt ist, lauschen DNS und HTTPS ausschließlich auf der WLAN-Adresse. Pi-hole-DHCP bleibt deaktiviert.

Die Werte sind ein Inventarentwurf. Schnittstellennamen, Funkland, Kanal, Adressen, Benutzer und Sprungziele müssen am Ziel bestätigt werden.

## Arbeitsgrenzen

- Beginne auf dem Pi lesend mit Betriebssystem, Modell, Routing, Schnittstellen, Netzwerkmanager, WLAN-Fähigkeit, Ports, aktiven Diensten, Forwarding und Firewall.
- Führe `apply` und `rollback` nur bei verfügbarer lokaler Konsole aus. Eine SSH-Sitzung gilt nicht als Rückfallkonsole.
- Deaktiviere keinen unbekannten Bestandsdienst. Ermittle zuerst dessen Aufgabe und halte an, wenn dadurch vorhandene Erreichbarkeit oder DHCP gefährdet sein könnte.
- Ergänze kein Routing, NAT, Bridging, DHCP am Uplink oder WLAN-Internetzugang.
- Installiere Pi-hole ausschließlich aus dem offiziellen Projekt. Prüfe den Installer und protokolliere dessen Git-Commit.
- Bewahre WLAN-Passphrasen, private Schlüssel, ACME-Zugangsdaten und DNS-API-Token außerhalb des Repositories auf. Gib sie nicht in Shell-Argumenten, Git, Logs oder Codex-Ausgaben wieder.
- Erfinde keinen Logserver, DNS-Provider, CA- oder Backup-Endpunkt. Beispielnamen sind Reservierungen und müssen vor `apply` durch bestätigte Standortdaten ersetzt werden.
- Backup-Aufbewahrung zunächst nur mit `retention-preview` prüfen. Löschen und Pruning benötigen einen gesonderten bestätigten Auftrag und einen erfolgreichen Restore-Test.
- Verwende nur öffentliche SSH-Schlüssel in `authorized_keys`. Vergleiche den SSH-Hostschlüsselfingerabdruck über die lokale Konsole.
- Ändere Inventare nicht direkt aus Vermutungen. Nutze Kopien unter `/root/sasd-site/` und bewahre deren Modus 0600.

## Zulässige Reihenfolge auf dem Ziel

1. Bestandsaufnahme und Tests.
2. Lokales Inventar aus dem passenden Beispiel erstellen.
3. Passphrase und öffentlichen SSH-Schlüssel lokal vorbereiten.
4. `validate` ausführen.
5. Benötigte Debian-Pakete kontrolliert installieren.
6. `check` ausführen und jeden Blocker beheben oder berichten.
7. `apply --console` ausführen.
8. Dienststatus, Journal und Firewall prüfen.
9. Abnahme von einem WLAN-Client durchführen.
10. Neustarten und die vollständige Abnahme wiederholen.
11. Sicherheitsinventar rendern, jede systemd-Einschränkung auf dem Ziel testen und erst danach übernehmen.
12. Integritätsbaseline nur nach dokumentierter sauberer Abnahme erzeugen; nie automatisch aus einem Warnlauf aktualisieren.
13. Externen Logeingang, Warteschlange, Ausfall und Nachlieferung mit einer eindeutigen Testmeldung prüfen.

Eine erfolgreiche Skriptausführung allein ist keine Abnahme. Der Abschlussbericht folgt Abschnitt 7 von `docs/CODEX-RUNBOOK.md` und nennt auch ungeprüfte Hardware-, Client-, DNS- oder Zertifikatspunkte.
