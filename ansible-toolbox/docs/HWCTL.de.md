<!-- Deutsche Übersetzung von HWCTL.md; Quellstand: 6bd9220c0b8eb2b48f1ee8928b367052d7d47b25. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# hwctl 0.15.0 – rein lesende Linux-Hardwarediagnosen

Genau ein aktiver Inventarhost, gemeinsamer Ansible-Executor und JSON-Vertrag. Keine zusätzlichen Python-Pakete, Sensorinstallation, Treiberladung, sudo, Hardwaresteuerung, Firmwareaktualisierung oder automatische Alarmentscheidung.

    hwctl temperature -g lab01
    hwctl -g fans lab01
    hwctl throttling lab01 -g --format json
    hwctl watchdog --profile rnd lab01

| Kommando | Beobachtung |
| --- | --- |
| info | Architektur, sichtbare logische CPUs, Device-Tree-Modell, ausgewählte DMI-Hersteller-/Modellinformationen |
| temperature | Thermal-Zone-Temperaturen und rohe hwmon-Temperatureingänge |
| thermal-zones | Typen, Modi und bereitgestellte Schaltpunkte von Thermal Zones |
| fans | hwmon-Tachometereingänge in RPM |
| power | power_supply-Klassentyp, online/present/status, Spannung/Strom/Leistung |
| throttling | Raspberry Pi vcgencmd get_throttled (optional) |
| ecc | EDAC-Speichercontroller-Zähler korrigierter/nicht korrigierter Fehler |
| watchdog | Watchdog-sysfs-Identität, Zustand, Timeout und rohe Flags |
| firmware | DMI-BIOS-Hersteller/-Version/-Datum und optionale Pi-Firmwareversion |
| virtualization | Bestehende gefilterte Ansible-Virtualisierungsfakten |
| battery | Batterie-power_supply-Daten, Prozent, Energie, Ladung und Zyklen |

Sysfs-Klassen können fehlen, unzugänglich sein oder nicht bei jedem Treiber, jeder VM oder Architektur alle Attribute melden. Fehlende Attribute sind null, nicht 0. Keine nutzbare Messung ergibt not_supported/Exitcode 5, keinen gesunden Messwert; tatsächliche Lese-/Formatfehler ergeben 7 mit Teilergebnissen. Hardwaredaten sind begrenzt; kein rekursiver Dateisystemscan. Sensoridentifikatoren können sich beim Neustart ändern. Keine Seriennummern, UUIDs, MAC-Adressen oder uneingeschränkten DMI-/Firmware-Dumps. Zielkernel und -dateisystem müssen vertrauenswürdig sein. Ein privilegierter Angreifer könnte Beobachtungen fälschen.

Thermal-Zone-Temperaturen werden ohne Rundung in Milligrad Celsius gemeldet; hwmon-Temperatureingänge bleiben rohe Zahlen, weil manche Treiber Spannung statt Temperatur bereitstellen. Beide Quellen können sich auf denselben physischen Sensor beziehen. Kein universeller Alarmschwellwert. Lüfterwert 0 RPM ist ein tatsächlicher Messwert, nicht automatisch ein Fehler. Keine Schreibzugriffe auf PWM oder Lüfterdrehzahl. Netzteilspannung/-strom/-leistung verwenden Mikrovolt/Mikroampere/Mikrowatt; Batterieenergie Mikrowattstunden und Ladung Mikroamperestunden. Energie- und Ladungsfelder nicht vermischen. Kein Urteil über Batterieverschleiß oder abgeleitete Kapazität, wenn der Treiber diese nicht bereitstellt.

Die Pi-Abfrage läuft nur, wenn das Device-Tree-Modell mit Raspberry Pi beginnt und vcgencmd installiert ist. Sie dekodiert Bits 0–3 (aktuelle Unterspannung, Frequenzbegrenzung, Drosselung, weiche Temperaturgrenze), 16–19 (historische Hinweise) und erhält unbekannte Bits. Ein historisches Flag bedeutet nicht, dass die Bedingung aktuell besteht. Null bedeutet, dass in diesem Bericht keine erkannten Flags gesetzt sind, keine Garantie für ein gesundes Netzteil. Kein Zurücksetzen von Flags. Firmwareversion dient nur der Information; kein EEPROM-Zugriff, Versionsvergleich oder Update. Das Device-Tree-Modell allein ist kein Nachweis der Firmwareversion.

EDAC-Zähler spiegeln nur bereitgestellte Speichercontroller wider, können zurückgesetzt werden und sind kein Speichertest. Watchdog-Metadaten werden ausschließlich aus sysfs gelesen: niemals /dev/watchdog oder /dev/watchdogN öffnen, niemals Watchdog scharf schalten, bedienen (pet) oder stoppen, kein absichtlicher Neustart oder Test. Keine Garantie für die Funktionsfähigkeit des Watchdogs.

Standardfrist 30 Sekunden (1–120); Remote-Kommando 20 Sekunden. Bestehendes hostctl facts wird für Virtualisierung wiederverwendet. Bestehendes diskctl bleibt das Werkzeug für Speicherzustand; sasd_health.py behält standortspezifische AP-Funktions- und Schwellwertlogik. Keine Zeitplanung, Monitoring-Engine oder Standortänderungen. Getestet mit synthetischen sysfs-Bäumen (einschließlich fehlender Felder und Nullmesswerten), simulierten Raspberry-Pi-Flags und einer nativen lokalen Ansible-info-Abfrage. Tatsächliche ARM-/Raspberry-Pi-, ECC-Hardware-, Lüfter-/Watchdog-Geräte- sowie Debian-/Rocky-/openSUSE-SSH-Abnahme stehen noch aus.

Referenzen:
- https://www.raspberrypi.com/documentation/computers/os.html#vcgencmd
- https://docs.kernel.org/hwmon/sysfs-interface.html
- https://docs.kernel.org/power/power_supply_class.html
- https://docs.kernel.org/watchdog/watchdog-api.html
