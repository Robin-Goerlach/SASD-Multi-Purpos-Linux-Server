<!-- Deutsche Übersetzung von DNS-DHCP-TOOLS.md; Quellstand: 9a94434fc25fa07405d868aab2f12a321d126267. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# dnsctl und dhcpctl 0.18.0 – Ansible-Ad-hoc-Diagnosen

Controllerseitige Wrapper, keine DNS-/DHCP-Konfigurationsänderung, Lease-Freigabe, Erneuerung, Cache-Leerung, Pi-hole-API-Zugangsdaten oder automatisierte Reparatur.

    dnsctl lookup -g lab01 --name lab.example
    dnsctl records -g lab01 --name lab.example --server 192.0.2.53 --type AAAA
    dnsctl reverse -g lab01 --address 192.0.2.10 --server 192.0.2.53
    dnsctl dnssec -g lab01 --name lab.example --server 192.0.2.53
    dnsctl pihole-status -g lab01

Alle Beispiele sind Platzhalter. lookup verwendet zielseitiges NSS/getent wieder; es kann Hosts-Dateien oder Caches nutzen. server, records, reverse, dnssec und latency verwenden feste dig-Optionen mit einer expliziten wörtlichen Server-IP, absolutem Abfragenamen, zugelassenem Typ (Standard A; reverse fest PTR), -r zum Ignorieren von ~/.digrc, keinem Suchsuffix, 3 Sekunden Abfrage-Timeout und einem konfigurierten Versuch. Kein AXFR/IXFR, beliebige Optionen, Discovery oder öffentlicher Standardresolver. DNS-Verkehr geht vom ausgewählten Ansible-Host aus und kann gewöhnliche Resolverlogs/Cacheänderungen erzeugen. Nur freigegebene Namen und DNS-Server verwenden. dig ist optional (Debian bind9-dnsutils/dnsutils), keine automatische Installation. NXDOMAIN, SERVFAIL oder REFUSED können abgeschlossene Beobachtungen sein (Exitcode 0); rcode und Antworten prüfen. Abgeschnittene/fehlerhafte Antworten sind Fehler. DNSSEC fordert DNSSEC-Datensätze an; AD ist eine Aussage des Servers, keine unabhängige Validierung. Latency ist eine einzelne native Stichprobe. pihole-status verwendet svcctl für pihole-FTL.service wieder, kein Funktions-/Konfigurationsurteil. Serverübergreifender Vergleich und unabhängige Validierung zurückgestellt.

    dhcpctl status -g lab01
    dhcpctl pool -g lab01 --format json
    dhcpctl leases -g lab01
    dhcpctl conflicts -g lab01

Der erste DHCP-Anbieter ist die bestehende SASD-AP-dnsmasq-IPv4-Konfiguration, nicht generisches Kea/ISC DHCP/Pi-hole DHCP. status verwendet svcctl für sasd-dhcp.service wieder; errors nutzt begrenzte Journal-Warn-/Fehlermeldungen des aktuellen Bootvorgangs für diese Unit. Andere Abfragen verwenden je nach Bedarf /etc/sasd-ap/dnsmasq.conf und /var/lib/sasd-ap/dnsmasq.leases. Keine beliebigen Pfade. Reguläre Dateien, kein Symlink als letzte Pfadkomponente, begrenzte Lesevorgänge, Erkennung mancher konkurrierender Änderungen. Keine transaktionale Momentaufnahme oder vollständige Prüfung übergeordneter Pfade. Bestehender Lesezugriff erforderlich; Berechtigungen nicht erweitern. Fehlende Datei ist ein Fehler.

Der Pool-Leser akzeptiert den bekannten einzelnen generierten SASD-IPv4-Bereich mit 12 Stunden Lease-Dauer, Schnittstelle, Lease-Pfad und expliziten Router-/DNS-Optionen des isolierten AP. Er weist fehlende Pflichtdirektiven, unbekannte oder doppelte Optionen, Includes, zusätzliche Bereiche und nicht unterstützte Profile zurück, anstatt Standardwerte anzunehmen. Er schätzt die Anzahl unterschiedlicher aktiver aufgezeichneter Adressen im konfigurierten Bereich; Ablaufzeit 0 bedeutet unbefristet, andere verwenden Epochensekunden und die Zieluhr. Adressen ohne aktiven Eintrag sind NICHT zwangsläufig verfügbar. Konfiguration auf Datenträger ist nicht der wirksame Daemon-Zustand. Kein DHCP-Paketaustausch, ARP-Probe oder Scan. conflicts meldet doppelte aktive Einträge, keine tatsächlichen IP-Konflikte. expired zeigt nur noch vorhandene Einträge. interfaces zeigt die konfigurierte Schnittstelle, nicht die Socket-Bindung. Die Dateiabfrage lässt MAC-Adressen, Client-IDs und Hostnamen aus; Journalmeldungen können diese und andere sensible Informationen weiterhin enthalten. Ausgabe schützen.

Gemeinsame Geltungsbereichsoptionen, ein aktives Ziel, Nicht-root-SSH, natives Ansible, Controller-Frist standardmäßig 30 s, remote 20 s, JSON-Ergebnisse und gemeinsame Exitcodes. Keine neuen Python-Abhängigkeiten. Tests: synthetische dig-Antworten, temporäre DHCP-Dateien, natives lokales Ansible-NSS ausschließlich für localhost. Tatsächliche DNS-/DHCP-/Pi-hole-Integration, reale Leseberechtigungen und Distributionsabnahme bleiben offen.
Referenzen: https://bind9.readthedocs.io/en/stable/manpages.html und ../../docs/PIHOLE.md.

## 0.32.2 DNS-Störungsablauf

Das vorhandene dns-local-Playbook für lokale Konfiguration und Resolver-Laufzeitnachweise verwenden, danach dnsctl lookup für einen freigegebenen NSS-Namen, dnsctl records für einen expliziten Server und verifyctl dns für eine erwartete exakte Adressmenge. Dies sind getrennte Beobachtungen, keine automatische Entscheidungs- oder Reparaturkette. Siehe PHASE-B-NETWORK.md für Beispiele und Einschränkungen.

## 0.32.3 DHCP-Konfigurations- und Lease-Nachweise

pool/interfaces enthalten jetzt configured_dhcp_options: explizite Unterdrückung der Routeroption, null oder einen konfigurierten DNS-Server, bind-interfaces, authoritative-Modus und 43200 Sekunden Lease-Dauer. Nur die exakte Familie generierter SASD-Profile wird unterstützt; fehlende DNS-Unterdrückung/-Adresse, nichtleere Routeroption, getaggte/unbekannte Optionen und zusätzliche DNS-Server werden zurückgewiesen. Eine explizite DNS-Adresse muss eine verwendbare Hostadresse ungleich null innerhalb des Pool-Subnetzes sein; der Parser kann nicht nachweisen, dass es die tatsächliche AP-Adresse ist. client_options_verified ist stets false. Keine Live-Paketbeobachtung oder Aussage über die wirksame Daemon-Konfiguration. pool meldet zusätzlich die Anzahl unterschiedlicher aktiver aufgezeichneter Adressen außerhalb des Pools, unterschiedlicher doppelter aktiver Adressen (auch außerhalb des Pools), abgelaufener Zeilen und unbefristeter Zeilen. Die bestehende Belegung bleibt die Anzahl unterschiedlicher aktiver Adressen im Bereich, nicht tatsächliche Verfügbarkeit. Dies sind zusätzliche öffentliche JSON-Felder; nicht unterstützte, früher tolerierte Konfigurationen können nun zurückgewiesen werden. Rohe Lease-Identifikatoren bleiben ausgeblendet. Siehe PHASE-B-NETWORK.md.
