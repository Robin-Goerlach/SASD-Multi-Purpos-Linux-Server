"""Build a local operation catalog from the actual argparse declarations.

The catalog describes interfaces, not target readiness or execution policy.
Only fixed, trusted, installed CLI builders are inspected.
"""
import argparse
from . import (__version__, inventory, hostctl, diskctl, systemctl_tools,
               svcctl, netctl, logctl, pkgctl, certctl, backupctl,
               backup_evidence, secctl, hwctl, vmctl, containerctl, dnsctl,
               dhcpctl, webctl, dbctl, raidctl, lvmctl, cgroupctl, verifyctl)

# Explicit trusted registry, never dynamic imports from catalog input.
BUILDERS = (
    (hostctl.main, "HOSTCTL.md"), (diskctl.main, "DISKCTL.md"),
    (systemctl_tools.cpu_main, "SYSTEM-TOOLS.md"),
    (systemctl_tools.memory_main, "SYSTEM-TOOLS.md"),
    (systemctl_tools.process_main, "SYSTEM-TOOLS.md"),
    (svcctl.main, "SVCCTL.md"), (netctl.main, "NETCTL.md"),
    (logctl.main, "LOGCTL.md"), (pkgctl.main, "PKGCTL.md"),
    (certctl.main, "CERTCTL.md"), (backupctl.main, "BACKUPCTL.md"),
    (secctl.main, "SECCTL.md"), (hwctl.main, "HWCTL.md"),
    (vmctl.main, "VMCTL.md"), (containerctl.main, "CONTAINERCTL.md"),
    (dnsctl.main, "DNS-DHCP-TOOLS.md"), (dhcpctl.main, "DNS-DHCP-TOOLS.md"),
    (webctl.main, "WEBCTL.md"), (dbctl.main, "DBCTL.md"),
    (raidctl.main, "RAIDCTL.md"), (lvmctl.main, "LVMCTL.md"),
    (cgroupctl.main, "CGROUPCTL.md"), (verifyctl.main, "VERIFYCTL.md"),
)

CONTROLLER = {"host.dns", "host.tcp", "host.reachability", "host.ssh-check",
              "certificate.tls", "verify.tcp", "verify.http", "verify.https"}
VERIFY = {"service.verify", "certificate.verify-expiry", "certificate.tls", "backup.verify-age"}
MUTATING_INVENTORY = {
    "init", "add", "edit", "remove", "disable", "enable", "backup", "restore",
    "import", "profile.add", "profile.remove", "group.add", "group.remove",
    "group.assign", "group.unassign",
}
IO_INTENSIVE = {"disk.top", "disk.open-deleted", "log.usage", "log.integrity",
                "package.cache-size", "package.verify", "package.broken",
                "container.storage", "container.resources", "lvm.pv", "lvm.vg",
                "lvm.lv", "lvm.capacity", "lvm.free", "lvm.snapshots", "lvm.thin-pools",
                "lvm.usage", "disk.health", "disk.nvme"}
NETWORK_EFFECTS = {"host.dns", "host.tcp", "host.reachability", "host.ssh-check",
                   "certificate.tls", "verify.tcp", "verify.http", "verify.https",
                   "verify.dns", "verify.database", "db.tcp", "db.ping",
                   "network.dns", "dns.lookup", "dns.server", "dns.records",
                   "dns.reverse", "dns.dnssec", "dns.latency"}
FAMILY_REQUIREMENTS = {
    "host": "Linux target for remote facts and commands",
    "disk": "GNU filesystem tools/util-linux; optional lsof, smartctl or nvme as applicable",
    "cpu": "Linux procfs; procps/util-linux; optional sysstat for io-statistics",
    "memory": "Linux procfs/procps; util-linux swap tool; journal for OOM",
    "process": "Linux procfs/procps and sysctl for limits",
    "service": "systemd manager and systemctl",
    "network": "Linux network namespace; iproute2, getent, sysctl, timedatectl or nft as applicable",
    "log": "systemd journal or service manager; GNU du for usage",
    "package": "Supported distribution and native APT, DNF or Zypper tools; cached metadata where relevant",
    "certificate": "OpenSSL and accessible supported public certificate file for file operations",
    "backup": "Existing authorized SASD backup evidence publisher and readable status file",
    "security": "Linux account/kernel metadata; optional OpenSSH, journal, nft, native package tools or systemd",
    "hardware": "Visible Linux sysfs; optional vcgencmd for Raspberry Pi firmware; Ansible facts for virtualization",
    "vm": "virsh and existing read-only local libvirt QEMU system access",
    "container": "Selected Docker or Podman CLI and existing appropriately restricted local access",
    "dns": "getent for NSS, dig for direct queries, systemd for Pi-hole state",
    "dhcp": "Existing SASD dnsmasq IPv4 configuration/leases or systemd journal/manager",
    "web": "Supported web/PHP executable, process listing or systemd manager/journal",
    "db": "Supported database client for ping; loopback endpoint or systemd manager/journal",
    "raid": "Visible Linux MD procfs/sysfs",
    "lvm": "LVM2 reporting tools and existing authorized device access",
    "cgroup": "Visible standard cgroup v2 mount and selected group attributes",
    "verify": "Existing authorized endpoint or relevant underlying diagnostic prerequisite",
}
# Specific additional prerequisites for the more constrained operations.
SPECIFIC = {
    "host.ssh-check": ["OpenSSH client", "Independently verified known_hosts entry and authorized key"],
    "disk.health": ["smartctl", "Existing read access to selected supported device"],
    "disk.nvme": ["nvme", "Existing read access to selected supported device"],
    "disk.open-deleted": ["lsof"],
    "cpu.io-statistics": ["iostat (sysstat)"],
    "network.firewall-status": ["nft", "Existing permission to read ruleset"],
    "security.firewall": ["nft", "Existing permission to read ruleset"],
    "security.ssh-status": ["sshd", "Existing permission for default configuration query"],
    "security.ssh-keys": ["Current account's readable authorized_keys"],
    "package.security-updates": ["DNF or Zypper provider; APT classification not supported"],
    "package.repositories": ["DNF or Zypper provider"],
    "package.broken": ["APT or DNF provider"],
    "certificate.tls": ["Controller trust store and correct endpoint identity"],
    "hardware.throttling": ["Raspberry Pi device-tree model and vcgencmd"],
    "lvm.usage": ["Live device-mapper utilization counters (normal lvs, not --readonly)"],
    "verify.https": ["Controller trust store and correct endpoint identity"],
    "verify.dns": ["dig on target and explicitly authorized DNS server"],
    "verify.database": ["pg_isready or mariadb-admin on target; native liveness only"],
    "verify.filesystem": ["GNU df and exact visible local mount"],
    "verify.certificate": ["OpenSSL on target and supported public certificate file"],
    "verify.service": ["systemctl and exact loaded service"],
    "db.ping": ["pg_isready or mariadb-admin"],
    "dhcp.pool": ["Readable SASD dnsmasq configuration and lease file"],
    "dhcp.interfaces": ["Readable SASD dnsmasq configuration"],
}
for command in ("server", "records", "reverse", "dnssec", "latency"):
    SPECIFIC["dns." + command] = ["dig on target", "Explicit authorized DNS server IP"]


def parameters(parser):
    """Serialize declared CLI parameters, not inferred runtime validation."""
    rows = []
    for action in parser._actions:
        if isinstance(action, (argparse._HelpAction, argparse._VersionAction,
                               argparse._SubParsersAction)):
            continue
        choices = list(action.choices) if action.choices is not None else None
        value_type = ("boolean" if isinstance(action, (argparse._StoreTrueAction,
                                                       argparse._StoreFalseAction)) else
                      "integer" if action.type is int else "string")
        mode = ("append" if isinstance(action, argparse._AppendAction) else
                "flag" if isinstance(action, argparse._StoreConstAction) else "value")
        rows.append({"name": action.dest, "flags": list(action.option_strings),
                     "required_by_parser": bool(action.required),
                     "type": value_type, "mode": mode,
                     "nargs": action.nargs, "default": action.default, "const": action.const,
                     "choices": choices, "metavar": action.metavar,
                     "help": action.help})
    return rows


def leaves(parser, prefix=()):
    sub = [action for action in parser._actions if isinstance(action, argparse._SubParsersAction)]
    if not sub:
        yield prefix, parser
    else:
        if len(sub) != 1:
            raise ValueError("Unexpected CLI subparser structure.")
        for name, child in sorted(sub[0].choices.items()):
            yield from leaves(child, (*prefix, name))


def diagnostic_record(namespace, program, path, parser, doc):
    command = ".".join(path)
    identity = namespace + "." + command
    local = identity in CONTROLLER
    prerequisites = ["Valid active inventory entry with explicit non-root ansible_user"]
    if local:
        prerequisites += ["Controller network access to selected endpoint"]
    else:
        prerequisites += ["Controller Ansible Core and OpenSSH", "Verified SSH host key and authorized non-root login",
                          "Target Python and applicable fixed native tools"]
        prerequisites.append(FAMILY_REQUIREMENTS[namespace])
    prerequisites.extend(SPECIFIC.get(identity, []))
    if namespace == "dhcp" and command in {"leases", "expired", "conflicts"}:
        prerequisites.append("Readable SASD dnsmasq lease file")
    effects = ["Read-only intent; ordinary process/SSH/daemon logs and resource use possible"]
    if identity in IO_INTENSIVE:
        effects.append("Potentially significant I/O or device wakeup; do not poll aggressively")
    if identity in NETWORK_EFFECTS:
        effects.append("Network request may generate service logs, cache activity or connection counters")
    if namespace in {"package", "lvm", "container", "vm"}:
        effects.append("Native reporting may use locks/caches or normal daemon/socket initialization")
    return {"id": identity, "tool": program, "command": list(path),
            "description": parser.description or command,
            "kind": "verification" if namespace == "verify" or identity in VERIFY else "diagnostic",
            "backend": "controller" if local else "ansible-ad-hoc",
            "perspective": ("target-file/controller-clock" if identity in
                            {"certificate.inspect", "certificate.expiry", "certificate.verify-expiry",
                             "verify.certificate"} else "controller" if local else "target"),
            "host_required": True, "may_change_managed_state": False,
            "parameters": parameters(parser), "uses_inventory_options": True,
            "prerequisites": prerequisites,
            "permissions": "Existing authorized access only; no automatic elevation or permission changes",
            "side_effects": effects, "documentation": "docs/" + doc,
            "result_contract": "single-host-v1", "target_readiness": "not_checked"}


def local_record(namespace, program, path, parser, doc):
    command = ".".join(path)
    mutates = namespace == "inventory" and command in MUTATING_INVENTORY
    uses_inventory_options = namespace == "inventory" and not command.startswith("profile.")
    return {"id": namespace + "." + command, "tool": program, "command": list(path),
            "description": parser.description or program + " " + " ".join(path),
            "kind": "inventory" if namespace == "inventory" else
                    "helper" if namespace == "backup-evidence" else "catalog",
            "backend": "local", "perspective": "controller", "host_required": False,
            "may_change_managed_state": mutates,
            "parameters": parameters(parser), "uses_inventory_options": uses_inventory_options,
            "prerequisites": ["Local authorized file access as applicable"],
            "permissions": "Controller account; no remote privilege escalation",
            "side_effects": ["May create or modify local inventory/profile/snapshot files; check command-specific approval rules"]
                            if mutates else ["Local read or metadata discovery"],
            "documentation": "docs/" + doc,
            "result_contract": ("inventory-export" if namespace == "inventory" and command == "export"
                                else "inventory-local" if namespace == "inventory"
                                else "backup-evidence-v1" if namespace == "backup-evidence"
                                else "catalog-local-v1"),
            "target_readiness": "not_checked"}


def build_catalog(catalog_parser):
    from . import playbookctl
    operations = []
    for builder, doc in BUILDERS:
        namespace, parser = builder(describe=True)
        for path, leaf in leaves(parser):
            operations.append(diagnostic_record(namespace, parser.prog, path, leaf, doc))
    inv = inventory.command_parser(inventory.options_parser())
    helper_ns, helper = backup_evidence.main(describe=True)
    for namespace, parser, doc in (("inventory", inv, "INVENTORY.md"),
                                   (helper_ns, helper, "BACKUPCTL.md"),
                                   ("catalog", catalog_parser, "SASDCTL.md"),
                                   ("playbook", playbookctl.command_parser(), "PLAYBOOKCTL.md")):
        for path, leaf in leaves(parser):
            record = local_record(namespace, parser.prog, path, leaf, doc)
            if namespace == "playbook":
                record.update(result_contract="playbook-diagnostic-v1" if path==("run",) else "playbook-local-v1",
                              host_required=path in {("validate",),("run",),("policy-check",),("precheck",),("privileged-precheck",),("maintenance-check",)},
                              uses_inventory_options=path in {("validate",),("run",),("policy-check",),("precheck",),("privileged-precheck",),("maintenance-check",)},
                              prerequisites=["Explicit trusted ansible-toolbox source checkout"],
                              side_effects=["Local syntax-check subprocess only"] if path==("syntax",) else ["Local metadata reads only"])
                if path in {("policy-validate",),("policy-check",)}:
                    record.update(prerequisites=["Trusted checkout", "Readable root-owned /etc/sasd-ansible/maintenance-policy.json", "Non-root controller UID for eligibility"],
                                  side_effects=["Local policy and inventory reads only; no approval or execution"])
                if path==("precheck",):
                    record.update(backend="ansible-ad-hoc",perspective="target",
                                  result_contract="playbook-precheck-v1",
                                  prerequisites=["Matching local maintenance policy", "Verified SSH host key", "Debian 12/13 target", "Target Python and apt-config"],
                                  side_effects=["Read-only observation; ordinary SSH logs and bounded cache directory metadata reads"])
                if path==("privileged-precheck",):
                    record.update(backend="ansible-ad-hoc",perspective="target",
                                  result_contract="playbook-precheck-v1",
                                  prerequisites=["Matching pinned controller policy", "Separately approved target policy and exact check-only sudo rule", "Reviewed installed helper"],
                                  side_effects=["Temporarily acquires native package-manager or scratch workspace locks; no deletion"])
                if path==("maintenance-check",):
                    record.update(backend="ansible-ad-hoc",perspective="target",
                                  result_contract="playbook-precheck-v1",
                                  prerequisites=["Matching pinned controller and target policies", "Reviewed installed check-only helper and exact sudo rule"],
                                  side_effects=["Sequential read-only observations, temporary native or scratch locks; no mutation"])
                if path==("run",):
                    record.update(backend="ansible-playbook",perspective="target",
                                  prerequisites=["Trusted checkout matching reviewed diagnostic SHA-256", "Active exact host in sasd_targets", "Ansible Core, OpenSSH and verified host key", "Target Python and native tools"],
                                  side_effects=["Read-only intent; SSH/session logs, native I/O and network activity possible"])
                record["parameters"] += [p for p in parameters(playbookctl.common_parser()) if p["name"]=="source_root"]
                record["parameters"][-1]["required_at_runtime"] = True
            operations.append(record)
    operations.sort(key=lambda row: row["id"])
    if len({row["id"] for row in operations}) != len(operations):
        raise ValueError("Duplicate operation identifiers.")
    tools = []
    for name in sorted({row["tool"] for row in operations}):
        rows = [row for row in operations if row["tool"] == name]
        aliases = [] if name.startswith("sasd-") or name == "sasdctl" else ["sasd-" + name]
        tools.append({"name": name, "aliases": aliases, "operation_count": len(rows),
                      "documentation": rows[0]["documentation"]})
    common = inventory.options_parser()
    return {"schema_version": 1, "toolbox_version": __version__,
            "target_readiness": "not_checked", "operations": operations, "tools": tools,
            "inventory_options": parameters(common),
            "inventory_exclusive_groups": [[list(action.option_strings) for action in group._group_actions]
                                           for group in common._mutually_exclusive_groups],
            "inventory_option_notes": "Scope/provider switches are parsed before or after command; profile management takes no inventory scope.",
            "result_contracts": {
                "single-host-v1": {"schema_version": 1, "fields": ["tool_id", "host", "changed",
                    "status", "exit_code", "request_id", "started_at_utc", "finished_at_utc", "elapsed_ms",
                    "execution_mode", "probe_invoked", "data"],
                    "data": "Operation-specific; raw native text may occur; parser failures withhold partial data",
                    "success": "Require execution_mode execute, exit 0 and status ok for completed probes; verifyctl additionally requires data.verification_passed true. Preview exit 0/status planned is not evidence."},
                "inventory-local": {"format": "Existing inventory command-dependent text/YAML or JSON envelope"},
                "inventory-export": {"format": "Raw native inventory YAML or JSON"},
                "backup-evidence-v1": {"format": "Validated local evidence JSON; errors on stderr"},
                "catalog-local-v1": {"format": "Local catalog JSON envelope or --version text"},
                "playbook-local-v1": {"format": "Local playbook metadata or syntax envelope; no target execution"},
                "playbook-precheck-v1": {"format": "Read-only maintenance observations; never approval or applied recovery"},
                "playbook-diagnostic-v1": {"format": "Native diagnostic playbook recap and bounded probe evidence; require exit 0/status ok/diagnosis_complete true"}},
            "limitations": ["Declared parser metadata only; additional runtime validation and authorization apply",
                            "Prerequisites are descriptive, not exhaustive or machine-verified",
                            "No target queries, execution dispatch, scheduler or playbook authorization",
                            "Operation-specific output field schemas remain in individual documentation"]}
