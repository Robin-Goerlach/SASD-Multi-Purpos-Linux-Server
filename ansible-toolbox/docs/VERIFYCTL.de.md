<!-- Deutsche Übersetzung von VERIFYCTL.md; Quellstand: 9a94434fc25fa07405d868aab2f12a321d126267. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. Ergänzt bzw. abgeglichen für 0.32.7; historische Quellstandangabe beibehalten. -->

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

## 0.32.7 — Explizit gebundene TCP-Verifikation

Das bestehende verifyctl tcp akzeptiert optional --source-address und
--interface gemeinsam. Keine neue CLI, Kommando-ID oder Pflichtabhängigkeit.
Die ausgewählte Inventaradresse muss eine wörtliche IPv4-/IPv6-Adresse
derselben Familie wie die explizite Quelladresse sein; keine DNS-Namen,
Scope-IDs, Link-Local-, Multicast-, unspezifizierten, IPv4-gemappten
IPv6- oder IPv4-Broadcast-Adressen 255.255.255.255. Nur exakte herkömmliche
Linux-Schnittstellennamen (1–15 ASCII-Zeichen).

    verifyctl tcp -g lab-bus-a --port 22 --source-address 192.0.2.20 --interface enp1s0 --format json
    verifyctl tcp -g lab-bus-b --port 22 --source-address 198.51.100.20 --interface enp2s0 --format json

Ausschließlich Dokumentationsadressen und Schnittstellennamen; Inventareinträge
müssen ausdrücklich freigegebene Endpunkt-IP-Adressen der vorgesehenen
Pfade bezeichnen. Ausführungsperspektive ist der aktuelle Netzwerk-Namespace
des Controllers. Der Kindprozess nutzt Linux SO_BINDTODEVICE und liest
die Bindung vor connect zurück, bindet die Quell-IP, versucht genau eine
TCP-Verbindung und verifiziert anschließend die tatsächlichen lokalen
und Peer-Adressen, den Zielport und erneut die Gerätebindung des Sockets.
Keine ungebundene Ausweichverbindung, DNS-Auflösung, Shell, SSH,
Nutzdatenübertragung, Protokollauthentifizierung oder Anwendungsverifikation.
Normaler TCP-Verkehr und Serverlogs sind möglich. Bestehende Berechtigung
ist erforderlich; kein root, sudo oder CAP_NET_RAW allein für diese Prüfung
gewähren. Nicht unterstützte/verweigerte Quell-/Gerätebindung ergibt 5,
fehlgeschlagene Verbindung 4, Timeout 6, fehlerhafte/widersprüchliche
Nachweise 7. Bestehender begrenzter Controller-Runner und Socket-Timeout
von 5 Sekunden gelten. Eine fehlgeschlagene Verbindung beweist keinen
physischen Pfadausfall; verification_passed ist null bei nicht verfügbaren
Nachweisen (oder fehlt bei Fehlern vor Berichtserstellung).
Prozess- und Ergebnis-Exitcode 0, Status ok, exakten Endpunkt/exakte
Bedingung und data.verification_passed true verlangen. Keine Änderung
des ungebundenen TCP-Verhaltens. --dry-run validiert Argumentpaar und
Adressen lokal, öffnet niemals Sockets und prüft nicht die tatsächliche
Existenz/Berechtigung der Schnittstelle. Kein Nachweis, dass eine
Quelladresse zu einer bestimmten NIC gehört, physische Switches/Kabel
unabhängig sind, beide Richtungen einen bestimmten Pfad nehmen oder
eine Endpunkt-IP denselben Dienst/Host identifiziert. Ein lokaler,
virtueller, getunnelter oder gerouteter Pfad kann die Socket-Bedingung
erfüllen. Keine gleichzeitige Multi-Host-Prüfung, Failover oder Routingänderung.
Siehe PHASE-B-NETWORK.md für die Laborabnahme.

Linux-Socket-Dokumentation:
https://man7.org/linux/man-pages/man7/socket.7.html
