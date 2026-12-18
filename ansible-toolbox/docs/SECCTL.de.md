<!-- Deutsche Übersetzung von SECCTL.md; Quellstand: ab457c48bfa278291738f3088df96c8889c38704. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# secctl 0.14.0 – rein lesende Sicherheitsdiagnosen

Ein aktiver Inventarhost, gemeinsamer Ansible-Executor und gemeinsame Fristen, kein sudo, keine Konfigurationsänderungen, Kontensperrungen, Firewalländerungen, Beweismittelbereinigung, Scanner-Ausführung oder Rücksetzung von Baselines. Keine neue Python-Abhängigkeit. Dies ist eine Sammlung von Beobachtungen, keine Sicherheitsbewertung oder Einbruchserkennung.

    secctl users -g lab01
    secctl privileged-users -g lab01 --format json
    secctl ssh-status -g lab01
    secctl ssh-keys -g lab01
    secctl hardening -g lab01
    secctl firewall -g lab01

| Kommando | Umfang / Implementierung |
| --- | --- |
| users | Lokale /etc/passwd-Namen, UIDs, GIDs und Shells, keine Passwort- oder GECOS-Felder |
| privileged-users | Konten mit UID 0 und lokale Kandidaten aus sudo-/wheel-Gruppen (einschließlich primärer GID) |
| sudo-status | Dieselben Gruppenkandidaten, nicht die wirksame sudo-Richtlinie |
| login-history | last -w -n 50, sichtbare wtmp-Datensätze |
| failed-logins | Letzte 100 sichtbare passende SSH-Meldungen, aktueller Bootvorgang, feste Unit- und Meldungsfilter |
| ssh-status | Ausgewählte Standardeinstellungen aus /usr/sbin/sshd -T |
| ssh-keys | Fingerabdrücke und Metadaten der standardmäßigen .ssh/authorized_keys des aktuell effektiven Benutzers |
| integrity | Nur Auflistungen bekannter SASD-/AIDE-Timer |
| firewall | Bestehende nftables-Abfrage und Parser von sasd-netctl |
| security-services | Feste Liste bekannter geladener sicherheitsbezogener Service-Units |
| updates | Bestehende pkgctl-Abfrage für Sicherheitsupdates aus Cache |
| hardening | Ausgewählte Kernel- und Redirect-sysctl-Einstellungen |

Kontenabfragen lesen absichtlich weder /etc/shadow, Passwortfelder, sudoers, entfernte NSS-/LDAP-Datenbanken noch Passwort-/Sperrstatus. UID 0 wird von gruppenbasierten Kandidaten unterschieden; weder Gruppenmitgliedschaft noch deren Fehlen beweist wirksame sudo-Rechte. Ungewöhnliche Kontennamen oder fehlerhafte Datensätze können zurückgewiesen werden. Keine automatischen Kontenänderungen.

Die SSH-Konfigurationsprüfung verwendet den Standardkonfigurationstest des installierten Daemons, keine Abfrage des laufenden Daemons. Ein benutzerdefinierter Dienst (einschließlich SASD-sshd mit separater Konfiguration), eine Kommandozeilenüberschreibung oder ein Match-Block kann sich anders verhalten. Kein vom Aufrufer angegebener Konfigurationspfad, kein vollständiger Konfigurationsdump; nur ausgewählte Einstellungen werden zurückgegeben. Bestehende Berechtigungen können sshd -T vollständig verhindern. Keinen Zugriff auf private Hostschlüssel gewähren, nur um diese Abfrage zu ermöglichen.

Die SSH-Schlüsselinspektion liest ausschließlich die standardmäßige authorized_keys des aktuellen Remote-Kontos, mit no-follow-Öffnung des .ssh-Verzeichnisses und der Schlüsseldatei, Eigentümer-/Schreibberechtigungsprüfungen sowie Größen-/Zeilengrenzen. Übergeordnete Home-Verzeichnisse und ACLs werden nicht vollständig geprüft. Fehlende/unzugängliche Dateien sind Fehler, keine leere Schlüsselliste. Erkannte gewöhnliche öffentliche Schlüsseltypen ergeben SHA256-Fingerabdrücke dekodierter Blobs und einen Indikator für vorhandene Optionen, nicht rohes Schlüsselmaterial, Kommentare oder Optionsinhalte. Nicht unterstützte/fehlerhafte Zeilen werden separat gezählt. Dies ist keine Prüfung kryptografischer Schlüsselgültigkeit, vollständiger authorized_keys-Grammatik, wirksamer Schlüsselautorisierung, alternativer AuthorizedKeysFile/Command-Einstellungen, Zertifizierungsstellen oder anderer Benutzer. Kein Zugriff auf private Schlüssel. Rohe Abfrageausgaben aus privaten Quellen werden bei fehlgeschlagener Validierung nicht weitergegeben.

Logdatensätze können personenbezogene Daten, interne IPs und Geheimnisse enthalten. Ergebnisse privat halten. Journalfilterung ist eine beobachtete Stichprobe, keine Anzahl sämtlicher fehlgeschlagener Anmeldungen; nicht jede SSH-Unit/jedes Meldungsformat ist abgedeckt. Kein Lesen von btmp, shadow oder privilegierten rohen Audit-Logs. Fehlende Journalsichtbarkeit ist kein Nachweis der Abwesenheit von Angriffen.

Integritätsprüfungen bleiben Aufgabe des bestehenden sasd_integrity.py und seiner privaten Berichte. Dieses Werkzeug beobachtet ausschließlich Timer; es liest diese Berichte nicht, lockert deren Berechtigungen nicht, führt AIDE nicht aus und erklärt den Host nicht für unauffällig. Die Auflistung von Sicherheitsdiensten ist kein vollständiges Softwareinventar oder Nachweis der Durchsetzung. Firewallausgabe erfordert bestehende Rechte und ist kein Test der wirksamen Paketrichtlinie. Updates verwenden die Anbieterbeschränkungen von pkgctl wieder: Die Sicherheitsklassifizierung von Debian-APT-Hinweisen wird noch nicht unterstützt; sie ergibt not_supported, niemals „keine Sicherheitsupdates“. Keine Metadatenaktualisierung.

Härtungsausgabe enthält aktuelle ASLR-, Kernel-Zeiger-/dmesg-Beschränkungen, geschützte Links und globale IPv4-/IPv6-Redirect-Einstellungen. Fehlende/nicht unterstützte sysctls führen zum Fehlschlag der Abfrage; keine automatischen Schreibzugriffe oder Ableitung eines Sollzustands.
Ziel-Python, coreutils, procps, util-linux last, systemd und optional sshd/nft und Paketwerkzeuge je nach Bedarf. Native Zielkommandos sind auf 20 s begrenzt; Controller standardmäßig 30 s, 1–120. Gemeinsame Geltungsbereichsoptionen und JSON-Ausgabe gelten.

Tests: synthetische Konto-/Schlüssel-/Konfigurations-/Zählerergebnisse, Gruppenkandidaten, fehlerhafte Daten, deaktiviertes Ziel, Ausgabevertraulichkeit, Wiederverwendung vorhandener Abfragen, native lokale Ansible-Konteninspektion und entbehrliche authorized_keys-Testdatei. Kein privilegiertes natives sshd/nft, tatsächliches SSH oder Produktionshosts. Abnahme für Debian Bookworm, Rocky und openSUSE weiterhin erforderlich.

## 0.33.0 SSH-Störungs-Playbook

Siehe [Phase C Sicherheit](PHASE-C-SECURITY.de.md). Bestehende secctl-Kommandos bleiben unverändert; das eigenständige Playbook umfasst getrennte sichtbare Accepted-/Fehlversuchsstichproben der drei bekannten Units, geladene Dienst-Units und TCP-Listener, ohne automatische Sperren oder Konfigurationsinspektion.
