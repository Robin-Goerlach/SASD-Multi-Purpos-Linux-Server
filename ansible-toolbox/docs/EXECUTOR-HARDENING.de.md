<!-- Deutsche Übersetzung von EXECUTOR-HARDENING.md; Quellstand: da02de9d02afb94142ead454184a9af2326ac5fb. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# Absicherung der gemeinsamen Ausführung — 0.26.0

Diese Version fügt keine Remote-Operationen hinzu. Die 201 bestehenden Diagnose- und Verifikationsschnittstellen nutzen weiterhin den Ein-Ziel-Kern.

## Garantien und Grenzen des Controllers

- stdout/stderr über nicht blockierende Pipes unter einer gemeinsamen monotonen Frist erfassen.
  Maximal 1 MiB pro Stream; keine unbegrenzte temporäre Erfassungsdatei. Überschreitung eines der Limits führt zu Fehler 7 und hält teilweise erfasste Ausgabe zurück. Controller-Timeout ergibt 6. Bei Fehler die ursprüngliche lokale Prozessgruppe beenden, auch wenn ein Nachfolgeprozess nach Beendigung des Gruppenleiters eine Pipe offen hält. Prozesse innerhalb einer begrenzten Nachfrist einsammeln. Für nicht unterbrechbare Tasks oder Nachfolgeprozesse, die der Prozessgruppe entkommen, ist die Beendigung nicht garantiert; Remote-Beendigung ist nicht garantiert.
- Der Ansible-Ergebnis-Callback schreibt eine exklusiv angelegte private Datei mit Modus 0600 und maximal 1 MiB kodiertem JSON. no_log-/zensierte Ergebnisse können keine erfolgreichen Diagnosenachweise sein. Native Fehlermeldungen werden durch eine allgemeine Erklärung ersetzt. Gewöhnliches natives stdout/stderr kann weiterhin private betriebliche Daten enthalten.
- Das temporäre Ein-Host-Inventar und die Konfiguration verwenden Modus 0600; der lokale temporäre Ansible-Pfad liegt innerhalb des privaten Arbeitsverzeichnisses. SSH ergänzt einen Verbindungsversuch, keine angeforderte TTY und kein X11-Forwarding zu den bestehenden strikten Hostschlüssel-, nichtinteraktiven und direkten Verbindungseinstellungen. Programme des Controllers, PATH, HOME, SSH-Schlüssel, Agent und vertrauenswürdiges Dateisystem bleiben Teil der Vertrauensgrenze.
- Ein erfolgreicher Kommando-Callback muss den nativen rc 0 haben; ping muss pong zurückgeben; setup muss ein Fakten-Dictionary bereitstellen. Widersprüchliche Statusflags führen zum Fehler.
- Gemeinsame Remote-CLI-Ergebnisse ergänzen request_id (UUID), started_at_utc,
  finished_at_utc und elapsed_ms (monotone Controller-Laufzeit).
  Bestehendes Backend-Feld duration_ms bleibt optional. Parserfehler löschen Teildaten; ein Serialisierungsfehler erzeugt ein sicheres JSON-Fehlerergebnis.
  Syntaxfehler vor Ausführung verwenden weiterhin argparse-Exitcode 2. Erfolgreicher Diagnosenachweis ist kein allgemeines Zustandsurteil.
- Mountabfragen fordern ausschließlich TARGET,FSTYPE,VFS-OPTIONS an. Quelle und dateisystemspezifische Optionen werden vor Übertragung ausgelassen; normalisierte options bedeuten mountbezogene VFS-Flags, nicht das vollständige frühere options-Feld.
  Ein Mount ohne ro kann dennoch einen rein lesenden Superblock haben. Dies ist eine beabsichtigte Schemaänderung vor Version 1.0. Andere Abfragen und Logs werden nicht generell bereinigt. Ergebnisse privat halten.

## Verbleibende Freigabevoraussetzungen

Lokale Erfassungsgrenzen begrenzen weder die interne Modulausgabe von Ansible noch Zielspeicher, temporäre Dateien, natives Logging, Remote-Kommandoausgabe oder die interne Erfassung von Kindprozessen in spezialisierten Ziel-Hilfsprogrammen. Ende-zu-Ende-Grenzen benötigen separate Überprüfung und Tests. Keine pauschale Rechtevergabe. Seit 0.27.0 unterstützt die gemeinsame CLI ein rein lokales --dry-run, siehe RESULT-CONTRACT.md. Es ist kein entfernter Check-Modus oder verifizierter Erfolg. Bestehende lokale Inventar-Vorschau-/Apply-Verträge bleiben unverändert. Wartungs-Playbooks benötigen unabhängige Freigabe, Vorprüfungen, Check-Modus-Überprüfung und Nachprüfungen.

CI verwendet lokale Testkonstellationen für Grenzen beider Streams, Timeouts, verbleibende Nachfolgeprozesse, private Dateien, zensierte Callbacks, widersprüchliche Ergebnisse und fehlerhafte Ausgaben. Tatsächliche SSH- und Distributionsabnahme stehen weiterhin aus. Keine Produktionsbereitstellung oder Aussage zur Produktionsreife.
