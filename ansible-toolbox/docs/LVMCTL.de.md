<!-- Deutsche Übersetzung von LVMCTL.md; Quellstand: 4dcd7c38d74ec1df1c90f72938251035b985a117. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# lvmctl 0.22.0 – LVM-Diagnosen über Ansible Ad-hoc

    lvmctl pv -g lab01
    lvmctl vg -g lab01
    lvmctl lv -g lab01
    lvmctl capacity -g lab01 --format json
    lvmctl free -g lab01
    lvmctl snapshots -g lab01
    lvmctl thin-pools -g lab01
    lvmctl usage -g lab01

Alle verwenden einen einzelnen expliziten Inventarhost und feste LVM2-Berichtsbefehle pvs/vgs/lvs, ausgewählte Felder, JSON, Byte-Einheiten und keine Suffixe. Reine Metadatenberichte verwenden --readonly; usage nutzt bewusst das gewöhnliche lvs, um die aktuelle Daten-/Metadatenauslastung abzufragen. Im reinen Metadatenmodus kommuniziert LVM nicht mit Device Mapper, sodass der Laufzeitzustand nicht abgeleitet werden kann. Gewöhnliches lvs kann Geräte durchsuchen, normale Sperren übernehmen und Laufzeitcaches aktualisieren; es fordert weder Volume-Aktivierung noch Metadatenänderungen an. Nur mit bestehendem freigegebenem Zugriff ausführen. Kein automatisches sudo, keine Rechtevergabe, Geräteänderungen, Scans mit pvscan, Aktivierung, Größenänderung, Snapshot-Erstellung, Reparatur oder Entfernung. Niemals pauschale LVM-/Root-Rechte für Diagnosen hinzufügen.

pv zeigt PV-Namen und Belegung; vg zeigt VG-Kapazitäten; lv zeigt sichtbare LV-Metadaten. capacity/free leiten zugewiesene und nicht zugewiesene VG-Bytes ab, nicht freien Dateisystemspeicher. Logische Größen von Thin-LVs nicht als physische Belegung summieren. snapshots listet sichtbare Volumes mit Origin-Metadaten auf; nicht alle historischen Snapshots und kein Nachweis eines gültigen Backups. thin-pools identifiziert sichtbare LVs, deren Typattribut mit t beginnt. usage zeigt data_percent und metadata_percent für sichtbare LVs, sofern bereitgestellt. Die Bedeutung dieser Prozentwerte hängt vom LV-Typ ab (z. B. Thin Pool gegenüber Snapshot); nicht summieren oder als universelle Dateisystemauslastung interpretieren. Null bedeutet unbekannt/nicht bereitgestellt. Die Laufzeitpositionen von lv_attr aus reinen Metadatenberichten können keinen aktiven oder gesunden Zustand nachweisen. Doppelte Namen/mehrdeutige Berichte, unerwartete Felder, gerundete Größen und Warnungen führen vorsorglich zum Fehler. Keine Auflistung verborgener/interner LVs, keine Garantien für fremde/gemeinsame VGs, kein vollständiger Device-Mapper-Graph oder Zuordnung von PV- zu LV-Extents. Ein leeres sichtbares Ergebnis weist nicht nach, dass LVM nicht installiert ist. Kein unabhängiges Zustandsurteil.

LVM2-Zielwerkzeuge optional, keine neue Controller-Abhängigkeit. Native Warnungen werden gekennzeichnet und rohe stderr-Ausgaben zurückgehalten; Exitcode 0 mit Warnungen wird zu 7. Fehlende Laufzeitzähler ergeben 5. Standard-Controller-Frist 30 s, Remote-Frist 20 s; LVM-Befehle können I/O verursachen, daher häufiges Polling auf alten Rechnern vermeiden. Bestehendes diskctl bleibt das Dateisystemwerkzeug und raidctl das Linux-MD-Werkzeug. Tests verwenden synthetische Berichtsdaten, ein simuliertes ausführbares Programm und einen nativen lokalen Ansible-Callback. Kein tatsächlicher LVM-Gerätescan oder Live-Thin-Pool-Abnahme in CI. Kompatibilität und Berechtigungen für Bookworm, Debian 13, Rocky und openSUSE müssen in entbehrlichen Laboren getestet werden.

Referenz: https://manpages.debian.org/bookworm/lvm2/lvs.8.en.html
