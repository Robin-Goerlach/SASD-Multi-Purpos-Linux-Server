<!-- Deutsche Übersetzung von VERIFYCTL.md; Quellstand: 9a94434fc25fa07405d868aab2f12a321d126267. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# verifyctl 0.24.0 – explizite Verifikationsbedingungen

Ein ausgewählter Inventarhost, eine Abfrage, keine Mutation oder Reparatur, keine Wiederholungsversuche, kein Scheduler und keine Richtlinien-Engine. Nach einer separat freigegebenen Wartungsoperation verwenden. Der Aufrufer definiert die Erwartung.

    verifyctl tcp -g lab01 --port 22
    verifyctl http -g lab01 --port 80 --path /health --expect-status 200
    verifyctl https -g lab01 --port 443 --name lab.example --path /health --expect-status 200
    verifyctl dns -g lab01 --server 192.0.2.53 --name lab.example --type A --expect-address 192.0.2.10
    verifyctl service -g lab01 --unit apache2.service
    verifyctl database -g lab01 --engine postgresql --port 5432
    verifyctl filesystem -g lab01 --mount / --min-available-bytes 1073741824
    verifyctl certificate -g lab01 --file /etc/ssl/certs/example.pem --minimum-days 30

Alle Beispielendpunkte/Units sind Platzhalter. TCP/HTTP/HTTPS beobachten die Netzwerkperspektive des Controllers; kein Ansible für diese lokalen Netzwerkprüfungen. Die Verbindungsadresse stammt aus dem ausgewählten Inventar, der Port ist explizit. Der optionale Name steuert Host/SNI und Identität, niemals das Ziel. DNS-Namen im Inventar werden auf dem Controller aufgelöst; darüber hinaus keine IP-Fixierung. HTTP GET nur für einen expliziten einfachen Pfad, keine Query-Strings, Zugangsdaten, Cookies, Weiterleitungsverfolgung, Proxy-Umgebung oder beliebigen Header. Ein GET kann Anwendungslogs oder andere standortspezifische Nebenwirkungen erzeugen; nur einen freigegebenen lesenden Endpunkt verwenden. Der erwartete Status ist explizit 200..599. Nur der Status wird geprüft, nicht Body, Antwortheader, Authentifizierung oder Anwendungstransaktion. HTTPS validiert Zertifikatskette und Namen auf derselben Verbindung anhand des Systemvertrauens des Controllers, kein unsicherer Modus. Sperrstatus von Zertifikaten wird nicht geprüft. Ein begrenzter Kindprozess, Controller-Frist; keine Ausgabe von Headern oder Body. Verbindungs-Timeouts 5 s; Controller-Timeout 1..120 s.

DNS verwendet die bestehende zielseitige direkte dig-Abfrage von dnsctl. Explizite Server-IP, A oder AAAA und eine bis 32 erwartete Adressen (wiederholtes --expect-address). NOERROR und exakte Menge für den angefragten DNS-Owner erforderlich; zusätzliche Adressen desselben Owners führen zum Fehler. Keine CNAME-Verfolgung, Suchsuffixe, DNSSEC-Validierung oder Nachweis des Resolververtrauens. Anderer RCODE ist eine Abweichung, abgeschnittene/nicht verfügbare Antwort ein Fehler. Die Abfrage kann normale Netzwerklogs/Cache-Effekte erzeugen.

Service verwendet svcctl verify wieder (geladen/aktiv, nicht die Funktionsfähigkeit der Anwendung). Database verwendet dbctl ping wieder (zielseitige native Bereitschafts-/Lebensprüfung über Loopback; kein authentifiziertes SQL; MariaDB ping kann trotz verweigertem Zugriff gelingen). Filesystem verwendet das bestehende GNU df --local -P -B1 und einen exakt gemeldeten Mount. Erfordert eine eindeutige Zeile, einfache unterstützte Pfade und numerische Kapazität. Nicht unterstützte/mehrdeutige Formatierung scheitert; keine Ableitung vom nächstgelegenen übergeordneten Mount, keine Prüfung entfernter Dateisysteme, kein Inode-Schwellwert. Verfügbare Bytes entsprechen df für das Remote-Konto. Certificate verwendet certctl verify-expiry für einen unterstützten öffentlichen Zertifikatspfad und die Controller-Uhr wieder; belegt weder Vertrauen noch laufende Bereitstellung.

data.verification_passed true = vorgegebene Bedingung beobachtet; false = beobachtete Abweichung; null = Beobachtung nicht nachgewiesen. Ein Fehler vor Erstellung eines Berichts (Inventar/Argumente/Parser/Frist) kann das Feld vollständig auslassen; Aufrufer müssen sowohl Exitcode 0 als auch explizit true verlangen. Exitcode 7 für Abweichung, bestehende Transport-/Voraussetzungs-/Timeoutcodes bleiben erhalten. Perspektive und Bedingung unterscheiden; kein allgemeingültiges Gesundheitsurteil. Keine automatischen Wiederholungen, Mutation, Zugangsdatenverwaltung oder Richtlinien. Lokale Tests verwenden entbehrliche HTTP-/TLS-Loopback-Server und synthetische Remote-Berichte. Kein echter Produktionsendpunkt, tatsächliches SSH oder Ende-zu-Ende-Wiederherstellungsabnahme. Bestehende certctl/dnsctl/dbctl/svcctl/diskctl bleiben die Diagnosequellen.

## 0.31.3 Zustands- gegenüber Protokollverifikation

Eine erfolgreiche Dienstzustandsprüfung darf eine fehlgeschlagene HTTP-/TLS-/DNS- oder andere unabhängig angeforderte Bedingung nicht überstimmen. Die Tests kombinieren jetzt einen synthetischen aktiven Dienstzustand mit einer tatsächlichen Abweichung eines entbehrlichen Loopback-HTTP-Servers und decken inaktive, ausgefallene und nicht verfügbare Dienstbeobachtungen ab. Siehe [Phase-A-Dienstnachweise](PHASE-A-SERVICE-VERIFICATION.md). Keine Aggregation, Wiederholung oder automatische Wiederherstellung wird eingeführt.
