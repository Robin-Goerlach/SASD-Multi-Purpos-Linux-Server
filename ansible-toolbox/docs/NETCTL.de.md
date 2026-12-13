<!-- Deutsche Übersetzung von NETCTL.md; Quellstand: 9a94434fc25fa07405d868aab2f12a321d126267. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# sasd-netctl 0.9.0 – rein lesende Netzwerkdiagnose

Das ausführbare Programm heißt bewusst sasd-netctl und nicht netctl (ein bestehendes Linux-Netzwerkprogramm). Es nutzt den vorhandenen Ansible-Executor für ein einzelnes Ziel, strikte SSH-Hostschlüsselprüfung, ein explizites Nicht-root-Konto und gemeinsame Inventar-Geltungsbereichsoptionen. Keine neuen Python-Abhängigkeiten. Keine Routing-, DHCP-, Firewall-, Schnittstellen-, Zeit- oder Resolveränderungen. Keine Scans oder automatisierten Reparaturen.

Beispiele für einen ausdrücklich freigegebenen Testhost, der bereits im Inventar steht:

    sasd-netctl interfaces -g lab01
    sasd-netctl -g routes lab01
    sasd-netctl routes6 lab01 -g --format json
    sasd-netctl dns -g lab01 --name localhost
    sasd-netctl forwarding -g lab01
    sasd-netctl firewall-status -g lab01

| Kommando | Native Abfrage / Umfang |
| --- | --- |
| interfaces | ip -j link show |
| addresses | ip -j address show |
| routes | ip -j -4 route show table all |
| routes6 | ip -j -6 route show table all |
| listeners | ss -H -lntu |
| connections | ss -H -ntu (nicht lauschende Sockets) |
| statistics | ip -j -s link show |
| errors | dieselbe Statistik, RX-/TX-Fehler, verworfene Pakete und Paketzähler extrahieren |
| neighbors | ip -j neigh show, nur vorhandener Cache |
| dns | getent ahosts, ein explizites --name |
| dns-config | /etc/resolv.conf, nicht der vollständige Resolver-Laufzeitstatus |
| forwarding | globale net.ipv4.ip_forward und net.ipv6.conf.all.forwarding |
| bridges | ip -j link show type bridge |
| time-sync | timedatectl show, ausgewählte NTP-Indikatoren |
| firewall-status | nft -j list ruleset |

Das DNS-Kommando löst genau einen expliziten ASCII-DNS-Namen (IDNA-Form zulässig) über NSS des Ziels auf, einschließlich Hosts-Dateien, Caches und Suchdomänenregeln. Es ist keine direkte autoritative DNS-Abfrage, DNSSEC- oder DHCP-Prüfung. Eine negative Auflösung wird nicht automatisch als NXDOMAIN eingestuft. Sie kann eine gewöhnliche DNS-Abfrage über den konfigurierten Resolver des Ziels erzeugen. Keine automatischen externen Namen oder Endpunkte. Nur freigegebene Namen verwenden.

Schnittstellenzähler sind kumulativ und können zurückgesetzt werden. Fehlende Zählerwerte sind null, nicht null im Sinne des Zahlenwerts 0. Verwerfungen/Fehler weisen keinen Ende-zu-Ende-Paketverlust nach. IP-/Nachbarschafts-/Bridge-Beobachtungen betreffen den aktuellen Netzwerk-Namespace des Kontos, nicht jeden Namespace oder VRF-Kontext. Die Bridge-Liste ist keine vollständige Prüfung von Bridge-Ports/VLANs; Routingtabellen allein weisen keine Paketerreichbarkeit nach. Globale Forwarding-Einstellungen sind keine vollständige schnittstellenbezogene/NAT-/Firewall-Bewertung. Ein fehlender IPv6-sysctl-Wert bedeutet eine fehlgeschlagene/unvollständige Abfrage, nicht „deaktiviert“.

Socket-Ausgaben sind nativer numerischer TCP-/UDP-Text; keine Prozessargumente oder aktiven Remote-Scans. Zeitsynchronisationsindikatoren stammen aus systemd, nicht aus gemessener Zeitabweichung. nftables-Ausgaben können Rechte erfordern und betreffen nur das sichtbare nft-Regelwerk, nicht Legacy-iptables oder einen Nachweis der wirksamen Firewall. Niemals umfassendes sudo/CAP_NET_ADMIN vergeben, damit diese lesende Diagnose funktioniert; verweigerte Berechtigung oder fehlendes nft bleiben Fehler. Leere/fehlgeschlagene Ausgaben werden nicht als leeres Regelwerk interpretiert. Adressen, MACs, Resolverdetails, Routen und Firewallregeln als sensible Betriebsdaten schützen.

Das Ziel benötigt Python, GNU timeout/env, iproute2 und (je nach Bedarf) libc getent, procps sysctl, systemd timedatectl und optional nftables. Keine automatische Installation. 20 Sekunden Frist pro Zielkommando und standardmäßig 30 Sekunden Controller-Frist; --timeout 1–120. Gemeinsamer JSON-Ergebnis-/Exitcode-Vertrag; native Returncodes bleiben sichtbar. Native JSON-Ausgaben von IP und nft werden validiert und dekodiert. Geltungsbereichsoptionen können vor oder nach der Operation stehen. Exitcode 0 bedeutet abgeschlossene Abfrage, keine Aussage über Netzwerksicherheit oder Funktionsfähigkeit.

Bestehende Netzwerk-Störungs-Playbooks bleiben erhalten. Diese Bausteine können bei deren Konsolidierung wiederverwendet werden. DHCP-Pool, Pi-hole-spezifische Prüfungen, tatsächliche DNS-Server-/DNSSEC-Verifikation, schnittstellenbezogenes Forwarding, Routingrichtlinien, WLAN, conntrack, Bridge-Ports und Ende-zu-Ende-Erreichbarkeit sind Folgearbeiten. Kein Scheduler und keine Monitoring-Integration.

CI testet fest vorgegebene Befehle, fehlerhafte Ergebnisse, fehlende Zähler, ungültige Ziele und Namen, Berechtigungsfehler und Timeouts mit Testdaten. Native lesende Ansible-Abfragen laufen auf einem entbehrlichen lokalen Runner mit iproute2, bei Namensauflösung ausschließlich für localhost. Kein echtes SSH oder privilegierte Firewallabfragen. Zeitsynchronisation und Forwarding werden hier ausschließlich mit Testdaten geprüft; Bookworm-/Rocky-/openSUSE- und tatsächliche Infrastrukturabnahme bleiben offen.

## 0.32.0 Routing-Störungs-Playbook

Das bestehende routes-Playbook entspricht jetzt dem Umfang aller Routingtabellen von sasd-netctl routes/routes6 und ergänzt ausdrückliche IPv4- und IPv6-Regelbeobachtungen. Siehe PHASE-B-NETWORK.md; keine Änderungen an der CLI oder dem Routingzustand.

## 0.32.1 Schnittstellen-Störungs-Playbook

Das bestehende interfaces-Playbook fragt jetzt detaillierte Linkstatistiken und `ip neigh show nud all` ab (nur aktueller Cache, einschließlich Zuständen, die der normale Standardfilter auslässt). Der Ad-hoc-Befehl neighbors bleibt unverändert. Weder ein leerer Cache noch ein STALE-Eintrag beweist eine Netzwerkstörung.

## 0.32.4 Zeit-Störungs-Playbook

Das bestehende time-sync-Playbook ergänzt `timedatectl timesync-status` und verwendet `chronyc -n tracking` für den Chrony-Bericht ohne Rückwärtsauflösungen. Das Ad-hoc-Kommando `sasd-netctl time-sync` bleibt unverändert. Anbieterberichte sind keine unabhängigen Uhrzeitmessungen; siehe PHASE-B-NETWORK.md.
