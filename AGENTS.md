# Codex auf dem SASD-Infrastrukturserver

- Lies `README.md` und `docs/INSTALLATION.md` vor Änderungen auf einem Zielsystem.
- Ermittlungen am Pi beginnen lesend mit Betriebssystem, Modell, Routing, Schnittstellen, Netzwerkmanager, Funkmodus, aktiven Diensten und Firewall. Listen von geheimen Zugangsdaten, privaten Schlüsseln und Passphrasen bleiben lokal.
- Übernimm Beispielwerte erst nach Abgleich am Pi. `eth0` bleibt beim vorhandenen Netzwerkmanager. Der WLAN-Adapter ist ausschließlich für den AP vorgesehen. DHCP darf nur dessen Clients erreichen.
- Führe vorbereitende Änderungen, `apply` und `rollback` bei verfügbarer lokaler Konsole aus. Beim Abschalten eines kollidierenden Diensts zuerst feststellen, wem er dient. Auf einem System mit aktiven Diensten oder Firewall-Regeln deren Zuständigkeit klären, bevor der AP übernommen wird.
- Der Zugang zu anderen Netzen bleibt auf den dokumentierten SSH-Sprung beschränkt. Kein Routing, NAT, Bridging oder DHCP am Uplink ergänzen. DNS wird nur nach `docs/PIHOLE.md` und ausschließlich für das WLAN aktiviert.
- Die Passphrase separat mit Modus 0600 erstellen. Kein Secret in Inventar, Git, Shell-Argumente, Logs oder Codex-Ausgaben übernehmen. SSH-Hostschlüssel auf dem Ziel erzeugen und den Fingerabdruck über die lokale Konsole abgleichen.
- Installiere Pi-hole ausschließlich aus dem offiziellen Projekt. Prüfe den heruntergeladenen Installer vor dem Start und protokolliere dessen Git-Commit. Pi-hole-DHCP bleibt deaktiviert. DNS und Webserver werden an `wlan0` beziehungsweise die WLAN-Adresse gebunden. ACME- und DNS-API-Zugangsdaten bleiben außerhalb des Repositories.
- Vor dauerhaftem Betrieb die Client-Abnahme samt Kontrolle nach einem Neustart im Handbuch durchführen. Berichte Sollwerte, beobachtete Ergebnisse und ungeprüfte Hardwarepunkte.
