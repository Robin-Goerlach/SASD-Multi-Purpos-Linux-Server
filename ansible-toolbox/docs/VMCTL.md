# vmctl 0.16.0 – Ansible ad-hoc KVM/libvirt diagnostics

This is a small wrapper in the Ansible ad-hoc tool package, not an independent
remote administration engine or a hypervisor management platform.
The controller selects one active inventory host; Ansible executes a fixed
virsh command on that host via the existing SSH executor. No extra Python
dependency, libvirt Python bindings, Galaxy collection or agent.

    vmctl list -g hypervisor01
    vmctl -g status hypervisor01 --vm guest01
    vmctl memory hypervisor01 -g --vm guest01 --format json

| Command | Native query |
| --- | --- |
| provider | virsh version |
| list | list --all --name |
| status | domstate --reason |
| resources | dominfo |
| cpu | domstats --raw --cpu-total --vcpu |
| memory | dommemstat |
| storage | domblklist --details (only target metadata returned) |
| snapshots | snapshot-list --name |
| networks | net-list --all |
| pools | pool-list --all |

All use --readonly --connect qemu:///system. No arbitrary connection URI,
remote libvirt connection, shell, configuration dump, QEMU monitor command,
VM start/stop, snapshot creation/deletion, migration or storage changes.
The six domain queries require --vm, an exact conventional name or UUID;
numeric runtime IDs, patterns and arbitrary arguments are rejected. The
Ansible target is the hypervisor, not the guest. The selected VM must already
exist and be visible to the authorized remote account. No automatic sudo,
group membership, package install or fallback to another driver. The
virsh client and existing libvirt QEMU system service/access are optional
target prerequisites. A socket connection can trigger normal socket
activation; no intentional service-start command is issued.
A read-only connection does not make the underlying SSH account a
security boundary: deploy a genuinely restricted libvirt read-only access
policy; never grant broad libvirt management access merely for diagnostics.

Output uses the common schema. CPU counters are cumulative, not interval
utilization; memory counters preserve native units and can be absent.
Missing counters are not zero. An observed inactive VM is a valid status
result, not automatically a failure. Storage source paths are excluded from
the final report, but native temporary Ansible output can still contain
them. No XML or guest environment/credentials requested. Other results may
contain operational metadata. Keep output private. Failed probes do not
relay raw virsh output. Empty list is only an observation under existing
permissions. No claim that snapshots are usable backups or that guests are
healthy. Resource overcommit analysis needs host capacity, active guest
allocations and policy context; deliberately deferred.

Default controller deadline 30 s, range 1–120 s; remote timeout 20 s.
Native command errors remain errors (including missing virsh/access);
no automatic retries. Existing single-target inventory scope flags apply.
No session-mode VMs, other hypervisors or libvirt remote URIs in this version.

Tests use synthetic data, invalid targets/names, malformed output, redaction
and install/uninstall checks. The optional local test driver fixture uses
test:///default, an in-memory simulation, only if available. A skipped
fixture is not a native libvirt test pass. No real KVM or SSH acceptance yet.
See https://manpages.debian.org/bookworm/libvirt-clients/virsh.1.en.html

