<!-- Deutsche Übersetzung von WEBCTL.md; Quellstand: dda746f9da9258506c0985829fa770b141b55f5c. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# webctl 0.19.0 – Ansible-Ad-hoc-Webdiagnosen

    webctl provider -g lab01
    webctl status -g lab01 --unit apache2.service
    webctl version -g lab01 --binary nginx
    webctl php-status -g lab01 --unit php8.2-fpm.service
    webctl php-version -g lab01 --binary php
    webctl workers -g lab01
    webctl errors -g lab01 --unit nginx.service --format json

Keine neue Abhängigkeit. Ein Inventarziel, feste Kommandos, keine Rechteerhöhung. Provider prüft ausschließlich bekannte ausführbare Programme im PATH des Ziels. Fehlende PATH-Einträge beweisen nicht, dass ein Paket fehlt. Explizite Programmauswahl: apache2/httpd/nginx oder php, php-fpm und die aufgeführten PHP-FPM-Versionen. Version verwendet -v (PHP -n -v); gibt ausschließlich ein übereinstimmendes Versionstoken zurück, nicht die tatsächliche Version der laufenden Anwendung oder vollständige Build-Details. Workers zählt sichtbare Prozessnamen einschließlich Masterprozessen; keine präzise Worker-Anzahl, Auslastung oder konfigurierte Kapazität. Status verwendet svcctl mit exakt zugelassenen systemd-Service-Namen wieder. Errors verwendet die Journal-Auswertung mit Prioritätsfilter für Warn-/Fehlermeldungen des aktuellen Bootvorgangs wieder; kann Geheimnisse oder personenbezogene Daten enthalten, privat halten. Keine automatischen Installationen, HTTP-Anfragen, Konfigurationsdumps, Reloads oder Prozessänderungen.

Konfigurationstests, Modul-/Vhost-Inspektion und PHP-Pool-Analyse bleiben kontrollierten Folgearbeiten vorbehalten: nginx -t versucht referenzierte Dateien zu öffnen, und das Parsen der Apache-Konfiguration kann Module laden oder standortspezifische Berechtigungen benötigen. Standardmäßig niemals nginx -T oder private Konfigurationen ausgeben. Anwendungsverifikation (HTTP-/TLS-Endpunkt, erwarteter Inhalt) bleibt unabhängig. Keine Labortests mit laufendem Webdaemon oder SSH durchgeführt. CI umfasst ein isoliertes simuliertes ausführbares Programm und eine lokale native Ansible-Anbieterabfrage. Siehe https://nginx.org/en/docs/switches.html ,
https://httpd.apache.org/docs/2.4/en/programs/httpd.html und
https://www.php.net/manual/en/features.commandline.options.php .
