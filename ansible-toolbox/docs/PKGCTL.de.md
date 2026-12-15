<!-- Deutsche Übersetzung von PKGCTL.md; Quellstand: ab457c48bfa278291738f3088df96c8889c38704. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# pkgctl 0.11.0 – M11 Paketdiagnosen

Rein lesende Paketinspektion über den gemeinsamen Ein-Host-Ansible-Executor. Keine zusätzlichen Python-Abhängigkeiten, automatische Metadatenaktualisierung, Installation, Entfernung, Aktualisierung, Bereinigung, Reparatur oder Rechteerhöhung. Native Abfragewerkzeuge können ihre gewöhnlichen Logs, Sperren oder abgeleiteten Caches erzeugen. Dies nicht als rein lesende Dateisystem-Sandbox betrachten. Der installierten Paketmanagerkonfiguration muss vertraut werden können.

    pkgctl manager -g lab01
    pkgctl list -g lab01
    pkgctl installed -g lab01 --package bash --format json
    pkgctl updates -g lab01
    pkgctl verify -g lab01 --package bash

Alternativer installierter Name: sasd-pkgctl. Beide Namen auf Konflikte prüfen. Geltungsbereichsoptionen können vor/nach dem Kommando stehen. /etc/os-release des Ziels wird zuerst geparst (nicht als Shell-Code eingebunden). Exakt unterstützte IDs: debian/ubuntu, rocky, opensuse-leap/opensuse-tumbleweed/opensuse. Die Erkennung beweist nicht die Verfügbarkeit ausführbarer Programme. Unbekannte IDs werden sicher zurückgewiesen. Keine automatische Erkennung zusätzlicher Paketmanager und keine Ausweichmethode, die möglicherweise die falsche Datenbank verändert.

| Kommando | APT | DNF | Zypper |
| --- | --- | --- | --- |
| manager | erwarteter Anbieter | erwarteter Anbieter | erwarteter Anbieter |
| list/info/installed | dpkg-query | rpm -qa | rpm -qa |
| updates | apt-get --simulate --no-download upgrade | dnf --cacheonly --noplugins check-update | zypper --non-interactive --no-refresh --no-cd list-updates |
| security-updates | nicht unterstützt | updateinfo --list --available security aus Cache | list-patches --category security ohne Aktualisierung |
| cache-size | Standard-Archive | Standard-DNF-Cache | Standard-Zypp-Paketcache |
| repositories | nicht unterstützt | repolist --all aus Cache | repos ohne angeforderte URI-Details |
| verify | dpkg --verify für einen Namen | rpm -V --noscripts für einen Namen | rpm -V --noscripts für einen Namen |
| broken | dpkg --audit | dnf --cacheonly --noplugins check | nicht unterstützt |

info und installed wählen nach erfolgreicher Abfrage der gesamten Datenbank exakte Datensätze lokal aus. Keine beliebigen Paketmuster, Optionen, Pfade, Versionen oder Shell; APT akzeptiert name:architecture. Ein exakter RPM-Name kann mehreren installierten Versionen/Architekturen entsprechen. Dpkg-Einträge verbliebener Konfigurationen werden ausgeschlossen; installed=false bedeutet, dass kein passender beobachteter installierter Datenbankeintrag existiert. Paketlisten können das bestehende gemeinsame Ausgabelimit überschreiten; Fehler werden nicht als leere Listen behandelt. Verify führt begrenzte native Integritätsprüfungen durch und authentifiziert keine vertrauenswürdige Baseline oder repariert Dateien; RPM-Verifikationsskripte sind deaktiviert. Von null verschiedene native Verifikations-/Audit-Codes bleiben Fehler; stdout/stderr auf Abweichungen prüfen, auch wenn der native Exitcode 0 ist. Cachegrößen sind belegte Bytes an festen Standardpfaden, nicht sämtliche Paketmetadaten oder benutzerdefinierte Speicherorte. Fehlende Pfade oder Berechtigungen bleiben Fehler.

Updates verwenden bestehende Metadaten, deren Aktualität/Vollständigkeit unverifiziert ist. APT ist eine Upgrade-Simulation, keine vollständige Liste einschließlich zurückgehaltener Pakete; DNF-Exitcode 100 von check-update wird zu erfolgreicher Beobachtung mit updates_available=true normalisiert, der native rc bleibt erhalten. Sicherheitshinweise hängen von den verfügbaren Metadaten ab. Zypper unterdrückt automatische Aktualisierung, aber strikter Offline-Betrieb und Verhalten bei fehlendem Cache benötigen noch Laborabnahme; diese Kommandos sind keine Netzwerk-Sandbox. DNF deaktiviert Plugins; pluginbasierte Richtlinien können von den tatsächlich konfigurierten Upgrades abweichen. Keine Aussage, dass ein Host vollständig gepatcht ist. Repository-Namen, Paketnamen, Ausgaben und native Diagnosemeldungen können sensibel sein; nicht an öffentliche Logs senden.

Nicht unterstützter Anbieter/nicht unterstützte Operation ergibt Exitcode 5 und not_supported, kein falsch negatives Ergebnis. Alle anderen gemeinsamen Codes gelten. Die standardmäßige Controller-Frist von 30 Sekunden umfasst Anbietererkennung und anschließende Abfrage; jedes Remote-Kommando hat ein Limit von 20 Sekunden. Keine automatischen Wiederholungen. Native Abfragedaten bleiben erhalten, soweit nützlich; JSON-Felder werden über das bestehende Schema versioniert.

Zurückgestellt: APT-Sicherheitsklassifizierung und bereinigte Repository-Auflistung; reboot-required, Transaktionssperren, Historie (potenzielle Geheimnisse), Zypper-Abhängigkeitsprüfung, benutzerdefinierte Cachepfade, Metadatenaktualität/-abdeckung und tatsächliche DNF-/Zypper-Integration auf Laborhosts. Bestehende Wartungs-Playbooks bleiben unverändert. Keine Paketschreibzugriffe oder Richtlinien-Engine.

Tests: simulierte Anbieter- und Fehlerfälle, natives lokales dpkg-query auf einem entbehrlichen CI-Runner, installierte Skripte. Reales SSH und Abnahme für Debian Bookworm, Rocky und openSUSE stehen aus.

Referenzen:
- https://manpages.debian.org/bookworm/apt/apt-get.8.en.html
- https://manpages.debian.org/bookworm/dpkg/dpkg-query.1.en.html
- https://dnf.readthedocs.io/en/stable/command_ref.html
- https://manpages.opensuse.org/Leap-15.6/zypper/zypper.8.en.html
- https://man7.org/linux/man-pages/man8/rpm.8.html
