<!-- Deutsche Übersetzung von VMCTL.md; Quellstand: dda746f9da9258506c0985829fa770b141b55f5c. Englisches Original bleibt unverändert. Historische Aussagen beziehen sich auf dessen Versionsstand. -->

# vmctl 0.16.0 – Ansible-Ad-hoc-Diagnosen für KVM/libvirt

Dies ist ein kleiner Wrapper im Ansible-Ad-hoc-Werkzeugpaket, keine eigenständige Remote-Administrations-Engine oder Hypervisor-Verwaltungsplattform. Der Controller wählt einen aktiven Inventarhost aus; Ansible führt auf diesem Host über den bestehenden SSH-Executor ein festes virsh-Kommando aus. Keine zusätzliche Python-Abhängigkeit, libvirt-Python-Bindings, Galaxy-Collection oder Agent.

    vmctl list -g hypervisor01
    vmctl -g status hypervisor01 --vm guest01
    vmctl memory hypervisor01 -g --vm guest01 --format json

| Kommando | Native Abfrage |
| --- | --- |
| provider | virsh version |
| list | list --all --name |
| status | domstate --reason |
| resources | dominfo |
| cpu | domstats --raw --cpu-total --vcpu |
| memory | dommemstat |
| storage | domblklist --details (nur Metadaten der Zielgeräte werden zurückgegeben) |
| snapshots | snapshot-list --name |
| networks | net-list --all |
| pools | pool-list --all |

Alle verwenden --readonly --connect qemu:///system. Keine beliebige Verbindungs-URI, entfernte libvirt-Verbindung, Shell, Konfigurationsdumps, QEMU-Monitor-Kommandos, VM-Starts/-Stopps, Snapshot-Erstellung/-Löschung, Migration oder Speicheränderungen. Die sechs Domain-Abfragen erfordern --vm, einen exakten herkömmlichen Namen oder eine UUID; numerische Laufzeit-IDs, Muster und beliebige Argumente werden zurückgewiesen. Das Ansible-Ziel ist der Hypervisor, nicht der Gast. Die ausgewählte VM muss bereits existieren und für das freigegebene Remote-Konto sichtbar sein. Kein automatisches sudo, keine Gruppenmitgliedschaft, Paketinstallation oder Ausweichmethode auf einen anderen Treiber. Der virsh-Client und ein bestehender libvirt-QEMU-Systemdienst mit entsprechendem Zugriff sind optionale Zielvoraussetzungen. Eine Socket-Verbindung kann gewöhnliche Socket-Aktivierung auslösen; kein absichtliches Dienststart-Kommando wird ausgeführt.
Eine rein lesende Verbindung macht das zugrunde liegende SSH-Konto nicht zu einer Sicherheitsgrenze: Eine tatsächlich beschränkte libvirt-Zugriffsrichtlinie für Lesezugriffe bereitstellen; niemals umfassenden libvirt-Verwaltungszugriff allein für Diagnosen gewähren.

Die Ausgabe verwendet das gemeinsame Schema. CPU-Zähler sind kumulativ, keine Intervallauslastung; Speicherzähler behalten native Einheiten und können fehlen. Fehlende Zähler sind nicht 0. Eine beobachtete inaktive VM ist ein gültiges Statusergebnis, nicht automatisch ein Fehler. Speicherquellpfade werden aus dem endgültigen Bericht ausgeschlossen, können jedoch weiterhin in nativen temporären Ansible-Ausgaben enthalten sein. Kein XML und keine Gastumgebung/-zugangsdaten werden angefordert. Andere Ergebnisse können betriebliche Metadaten enthalten. Ausgaben privat halten. Fehlgeschlagene Abfragen geben keine rohen virsh-Ausgaben weiter. Eine leere Liste ist lediglich eine Beobachtung unter bestehenden Berechtigungen. Keine Aussage, dass Snapshots nutzbare Backups oder Gäste funktionsfähig sind. Die Analyse von Ressourcenüberbuchung erfordert Hostkapazität, Zuweisungen aktiver Gäste und Richtlinienkontext; bewusst zurückgestellt.

Standard-Controller-Frist 30 s, Bereich 1–120 s; Remote-Timeout 20 s. Native Kommandofehler bleiben Fehler (einschließlich fehlendem virsh/Zugriff); keine automatischen Wiederholungen. Bestehende Ein-Ziel-Inventar-Geltungsbereichsoptionen gelten. Keine VMs im Session-Modus, andere Hypervisoren oder entfernten libvirt-URIs in dieser Version.

Tests verwenden synthetische Daten, ungültige Ziele/Namen, fehlerhafte Ausgaben, Schwärzungsprüfungen und Installations-/Deinstallationsprüfungen. Die optionale lokale Testtreiber-Testkonstellation verwendet test:///default, eine In-Memory-Simulation, ausschließlich bei Verfügbarkeit. Eine übersprungene Testkonstellation ist kein bestandener nativer libvirt-Test. Noch keine tatsächliche KVM- oder SSH-Abnahme.
Siehe https://manpages.debian.org/bookworm/libvirt-clients/virsh.1.en.html
