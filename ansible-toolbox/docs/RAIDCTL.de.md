<!-- Deutsche Übersetzung von RAIDCTL.md; Quellstand: 4dcd7c38d74ec1df1c90f72938251035b985a117. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# raidctl 0.21.0 – Linux-MD-Software-RAID über Ansible Ad-hoc

    raidctl list -g lab01
    raidctl status -g lab01 --array md0
    raidctl degraded -g lab01 --format json
    raidctl rebuild -g lab01 --array md0
    raidctl errors -g lab01 --array md0

| Kommando | Beobachtung |
| --- | --- |
| list | sichtbare Array-Namen, RAID-Level und Zustände |
| status | ausgewählte Array-Attribute und Mitgliederdatensätze |
| members | sichtbare Mitgliedernamen, Zustände, Slots und Lesefehlerzähler |
| degraded | vom Kernel gemeldete Anzahl fehlender Mitglieder |
| rebuild | aktuelle Synchronisationsaktion und Fortschritt einschließlich Wiederherstellung |
| sync | Synchronisationsaktion, Fortschritt, Geschwindigkeit und Abweichungszähler |
| errors | gemeldete Lesefehler der Mitglieder und Sektoren mit Abweichungen |
| capacity | bereitgestellte Blockgerätegröße, 512-Byte-Sektoren und Bytes |

Alle Befehle verwenden eine feste Ansible-Kommandoabfrage mit der Python-Standardbibliothek auf dem ausgewählten Host und lesen /proc/mdstat sowie ausgewählte MD-Attribute unter /sys/block. Keine zusätzliche Python-Bibliothek und kein ausführbares mdadm erforderlich. --array filtert auf dem Controller einen exakt beobachteten Kernelnamen (md0, md127 usw.); keine beliebigen Gerätepfade, Muster oder entfernten Dateiargumente. Ohne --array werden alle sichtbaren Arrays gemeldet; list listet stets alle auf. Kein Öffnen von Blockgeräten, ioctl, Metadatenscan, Zusammensetzen von Arrays, fail/remove/add, Start von Rebuild oder Prüfung, Reparatur, Reshape, Schreibzugriff oder automatische Rechteerhöhung. Abgedeckt wird ausschließlich Linux MD, nicht Hardware-RAID, ZFS, Btrfs-RAID, nicht zusammengesetzte Arrays oder alle Firmware-/Controller-Anordnungen.

Der Bericht ist nicht atomar. MD-Namen werden vor/nach den sysfs-Beobachtungen verglichen; erkennbare Unterschiede oder Lese-/Formatfehler ergeben 7. Fehlendes /proc/mdstat ergibt 5; eine konsistente leere sichtbare Liste beweist nicht, dass keine Speicherredundanz vorhanden ist. Fehlende Attribute bleiben null (z. B. stellen nichtredundante Arrays möglicherweise keine degraded- oder sync-Attribute bereit). Geometrie mit alten/neuen Reshape-Werten wird nicht stillschweigend als einzelne Zahl interpretiert. Ein verschwindendes Array kann sich weiterhin mit einem Lesevorgang überschneiden; übereinstimmende Namen beweisen keine stabile vollständige Momentaufnahme. Dem Kernel wird vertraut. Kein Urteil über den Array-Zustand. Ein degradiertes Array kann erfolgreich beobachtet werden (Exitcode 0); missing_members, state und Verfügbarkeit prüfen. Unbekannt bedeutet nicht gesund. Der sync-Fortschritt ist der native Sektoranteil; idle/none bedeutet nicht, dass ein fehlerfreies Array verifiziert wurde. Die sync-Geschwindigkeit verwendet KiB/s; Abweichungszähler repräsentieren Sektoren, nicht zwangsläufig unterschiedliche fehlerhafte Sektoren; Mitgliedsfehler sind die Lesefehlerzähler der MD-Mitglieder des Kernels, keine physischen SMART- oder gesamten I/O-Fehlerzähler. Kapazität ist die bereitgestellte logische Blockgerätegröße, nicht freier Dateisystemspeicher. Bestehendes diskctl bleibt für Dateisysteme und SMART/NVMe zuständig. Keine Summe der Mitgliedsgrößen wird als nutzbare Kapazität behandelt.

Begrenzte Lesevorgänge, 64 Arrays, insgesamt 256 Mitglieder, fester Pfad und Ausgabeschema. Standard-Controller-Frist 30 s, Remote-Frist 20 s. Keine Ausweitung von Rechten zum Lesen nicht verfügbarer Attribute. Betriebliche Gerätenamen und Zustände sind privat. Tests decken synthetisches sysfs/mdstat, fehlende und veränderliche Nachweise, exakte Array-Auswahl, nativen lokalen Ansible-Callback mit entbehrlichen Dateien und den Installationslebenszyklus ab. Kein tatsächliches Zusammensetzen von MD-Arrays, keine Fehlerinjektion, Wiederherstellung oder physische SSH-Abnahme durchgeführt. Siehe Linux-Kernel-Dokumentation zu MD:
https://docs.kernel.org/admin-guide/md.html
