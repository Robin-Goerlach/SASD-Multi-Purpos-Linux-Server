<!-- Deutsche Übersetzung von DBCTL.md; Quellstand: dda746f9da9258506c0985829fa770b141b55f5c. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# dbctl 0.20.0 – Datenbankdiagnosen über natives Ansible Ad-hoc

    dbctl provider -g lab01
    dbctl status -g lab01 --unit mariadb.service
    dbctl status -g lab01 --unit postgresql@15-main.service
    dbctl tcp -g lab01 --engine mariadb --port 3306
    dbctl ping -g lab01 --engine postgresql --port 5432
    dbctl errors -g lab01 --unit mariadb.service

Nur Beispiele. Tatsächliche Unit und Port bestätigen. Genau ein aktiver Inventarhost, keine zusätzliche Python-Bibliothek oder Datenbank-SDK. Provider prüft PATH, nicht die Vollständigkeit von Paketen. Status verwendet svcctl wieder; der übergeordnete PostgreSQL-Dienst kann aktiv sein, auch wenn ein einzelner Cluster nicht aktiv ist. Errors verwendet die Journal-Auswertung mit begrenzten Warn-/Fehlermeldungen des aktuellen Bootvorgangs wieder. Logs können Geheimnisse enthalten.

TCP und ping verwenden ausschließlich 127.0.0.1 auf dem Ansible-Ziel, einen expliziten Port und eine explizite Engine. Installationen, die ausschließlich Unix-Sockets oder andere Bind-Adressen nutzen, werden nicht abgedeckt. TCP stellt eine Verbindung her, weist aber keine Datenbankprotokollidentität nach. Ping verwendet pg_isready oder mariadb-admin, keine SQL-Anweisung oder authentifizierte Abfrage. PostgreSQL-Exitcode 0 bedeutet, dass Verbindungen angenommen werden, 1 bedeutet Ablehnung, 2 keine Antwort, 3 keinen Versuch. MariaDB ping kann auch bei verweigertem Zugriff Exitcode 0 ergeben: Das bedeutet gemeldete Erreichbarkeit des laufenden Dienstes, niemals erfolgreiche Authentifizierung. Clienteinstellungen und native Returncodes bleiben versionsabhängig. Temporäres leeres HOME, Umgebung mit Positivliste, keine Standard-Clientkonfiguration für MariaDB, keine gespeicherten PostgreSQL-Passwort-/Service-Dateien, kein Passwort oder Benutzername vom Aufrufer; rohe Clientausgabe wird unterdrückt. Gewöhnliche fehlgeschlagene Verbindungs-/Authentifizierungsversuche können in Serverlogs oder Zählern erscheinen. Keine Wiederholungen. Sparsam und nur für freigegebene Dienste verwenden. Keine absichtlichen Datenbankschreibzugriffe oder Anmeldung mit bereitgestellten Zugangsdaten. Fehlender Client ergibt not_supported (5); Timeout 6, negative/fehlgeschlagene Bereitschaftsprüfung 7. Eine erfolgreiche native Beobachtung ist kein Nachweis der Funktionsfähigkeit der Anwendung oder Datenbank.

Verbindungen, Datenbankgrößen, Sperren, Replikation, tatsächliche SQL-Funktionalität und ausschließlich über Unix-Sockets erreichbare Endpunkte erfordern später einen ausdrücklich freigegebenen Anbieter und ein Zugangsdatenkonzept mit minimalen Rechten. Kein beliebiges SQL, keine Passwörter im Inventar, keine automatische Rechtevergabe, Paketinstallation oder Datenbankänderungen. Tests verwenden simulierte native Clients, lokalen Loopback-Socket und lokale Ansible-Anbietererkennung; tatsächliche MariaDB-/PostgreSQL- und SSH-Abnahme stehen aus.

Referenzen:
https://www.postgresql.org/docs/current/app-pg-isready.html
https://mariadb.com/docs/server/clients-and-utilities/administrative-tools/mariadb-admin
