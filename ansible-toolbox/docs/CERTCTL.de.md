<!-- Deutsche Übersetzung von CERTCTL.md; Quellstand: dda746f9da9258506c0985829fa770b141b55f5c. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# certctl 0.33.6 – Zertifikatsdiagnosen

Separates rein lesendes Werkzeug. Keine Zertifikatsausstellung, Erneuerung, Schlüsselerzeugung, Bereitstellung, Dienst-Reloads oder automatischen Vertrauensänderungen. sasd_certificate.py im Stammrepository bleibt für die kontrollierte Pi-hole-Bereitstellung zuständig.

    certctl inspect -g lab01 --file /etc/ssl/certs/lab.pem
    certctl expiry -g lab01 --file /etc/letsencrypt/live/lab.example/cert.pem
    certctl verify-expiry -g lab01 --file /etc/ssl/certs/lab.pem --minimum-days 30
    certctl tls -g lab01 --port 8443 --name lab.example --format json

Die ersten drei Kommandos verwenden feste OpenSSL-x509-Metadatenabfragen über Ansible. Nur explizite herkömmliche Zertifikatsnamen unter /etc/ssl/certs, /etc/pki/tls/certs und /etc/letsencrypt/live/NAME/cert.pem werden akzeptiert. Keine Pfadüberschreitungen, beliebigen URLs, Flags, Schlüsselausgaben oder PEM-Dumps. Vertrauenswürdiges Zieldateisystem und vertrauenswürdige Konfiguration erforderlich: Dies ist eine lexikalische Validierung, keine Sandbox für Symlink-Auflösung. Dedizierte Dateien verwenden, die ausschließlich Zertifikate enthalten, keine kombinierten Bündel mit privaten Schlüsseln. Ein Symlink in einem unterstützten Verzeichnis kann auf ein anderes Ziel verweisen; der Administrator kontrolliert dessen Ziel. OpenSSL liest das erste X.509-Zertifikat, nicht die vollständige Kette. Kein Vergleich von Geheimnissen/Schlüsseln. Das Remote-Konto muss bereits über Leseberechtigung für die ausgewählte Datei verfügen. Kein sudo oder automatische Rechtevergabe. Fehlendes OpenSSL ist ein Fehler.

inspect und expiry melden Metadaten, SHA-256-Fingerabdruck, UTC-Datumsangaben und verbleibende Sekunden anhand der Controller-Uhr. Eine abgeschlossene Abfrage kann ein abgelaufenes oder noch nicht gültiges Zertifikat beobachten (Exitcode 0). verify-expiry prüft die aktuelle zeitliche Gültigkeit sowie mindestens die angeforderte verbleibende Anzahl von Tagen (Standard 30, Bereich 0..3650; Exitcode 7, wenn nicht erfüllt). Keine Vertrauens- oder Namensprüfung im Dateimodus; trust_verified=false bedeutet, dass Vertrauen durch diese Abfrage nicht nachgewiesen wurde.

tls verwendet die Python-Standardbibliothek des Controllers und deren Standard-CA-Speicher; es verbindet sich ausschließlich mit der ausgewählten Inventaradresse am expliziten --port (Standard 443), mit --name als erwarteter TLS-Identität (standardmäßig Zieladresse). Ein expliziter Name überschreibt das Verbindungsziel nicht. Ketten- und Identitätsvalidierung sind verpflichtend; keine unsichere Ausweichmethode, kein automatischer CA-Import, kein Clientschlüssel, keine HTTP-Anfrage oder protokollspezifisches STARTTLS. TLS-Fehler, einschließlich abgelaufener, nicht vertrauenswürdiger oder nicht übereinstimmender Peer-Zertifikate, werden gemeldet, ohne ein unverifiziertes Zertifikat als vertrauenswürdig zu behandeln. Keine Garantie hinsichtlich Widerruf/OCSP, keine Cipher-Prüfung oder Aussage zur Funktionsfähigkeit der Anwendung. Privaten CAs muss der Controller bereits vertrauen. Kein beliebiger CA-Pfad in diesem Inkrement. Die TLS-Abfrage verwendet weder SSH/Ansible noch benötigt sie Remote-Python, nutzt aber dieselbe Auswahl aktiver Inventareinträge und denselben Nicht-root-Kontovertrag. Es handelt sich um eine Verbindung aus Controller-Perspektive, nicht um eine Prüfung aus Zielperspektive.

Gemeinsame Geltungsbereichsoptionen vor/nach dem Kommando, JSON-Ausgabe, Exitcodes und Fristen gelten. Dateiabfragen haben Remote-Timeouts von 20 Sekunden. TLS hat eine Controller-Frist sowie einen Socket-Timeout. Keine automatischen Wiederholungen. Fingerabdrücke, Namen und Fehler können betriebliche Informationen enthalten; Berichte privat halten.

Tests umfassen fehlerhafte Ausgaben, explizite Pfad-/Identitätsprüfungen, simulierte CLI und native OpenSSL-Metadaten sowie einen Loopback-TLS-Handshake mit entbehrlichen Zertifikaten (einschließlich Identitätsabweichung). Keine tatsächlichen entfernten Zertifikatsdateien oder produktiven SASD-Endpunkte getestet. SSH-Abnahme für Debian/Rocky/openSUSE steht aus.

Referenzen:
- https://docs.openssl.org/3.0/man1/openssl-x509/
- https://docs.python.org/3.11/library/ssl.html

## 0.33.6 — Erwartetes ausgeliefertes Endzertifikat

Zuerst die unabhängig freigegebene reine Zertifikatsdatei untersuchen
und ihren gemeldeten certificate.sha256 mit dem tatsächlich
ausgelieferten Endzertifikat vergleichen:

    certctl inspect -g lab01 --file /etc/ssl/certs/lab.pem --format json
    certctl tls -g lab01 --port 8443 --name lab.example --expect-sha256 <approved-64-hex-digits> --format json

Den gesamten Platzhalter einschließlich spitzer Klammern durch den
freigegebenen SHA-256-Digest des DER-Endzertifikats ersetzen: genau
64 Hexadezimalzeichen, Groß-/Kleinschreibung erlaubt, keine Trennzeichen
oder Leerzeichen. Vertrauen nicht allein aus einem unverifizierten
Endpunkt oder einer nicht freigegebenen Zieldatei ableiten.
Dies ist eine zusätzliche explizite Sollbedingung; keine automatische
Dateiauswahl oder Beschaffung und keine Änderung des Standardvertrauens.
Dateimetadaten und Live-TLS bleiben unabhängig aufrufbar. Keine
Verbindung im Dry-Run oder bei ungültigem Fingerabdruck. Ein erfolgreicher
vertrauenswürdiger Handshake mit abweichendem Endzertifikat oder nicht
mehr aktuellem Gültigkeitsintervall ergibt Exitcode 7 und
verification_passed=false. Ein fehlgeschlagener Handshake ergibt keinen
Fingerabdruckvergleich (null), niemals eine unverifizierte Ausweichmethode.
Exitcode 0 mit dieser Option verlangt Vertrauens-/Namensvalidierung,
passenden beobachteten Fingerabdruck und aktuelle zeitliche Gültigkeit
anhand der Controller-Uhr. Zusätzlich zu Exitcode 0 ausdrücklich
verification_passed=true verlangen. Fehler vor Berichtserstellung
können Vergleichsfelder auslassen. Ohne Option wird keine
Fingerabdruckbedingung geprüft. Übereinstimmung beweist weder
Speicherung privater Schlüssel noch alle Lastverteilungsinstanzen,
Widerruf oder Anwendungsfunktion. Genau eine Verbindung, keine
HTTP-Nutzdaten; normaler TLS-Verkehr und Logs möglich. Einer privaten
CA muss die Controller-Vertrauenskonfiguration bereits vertrauen.
