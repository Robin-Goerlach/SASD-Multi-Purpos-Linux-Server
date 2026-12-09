# inventory 0.1.0 – first foundation increment

Local-only inventory tool; no SSH connection, no monitoring system, no third-party
inventory backend. The only runtime dependency besides Python on Linux is PyYAML
(already used by Ansible). Ansible itself is not required for local CRUD.
For remote work later, install a supported ansible-core separately.

## Try without installing

From ansible-toolbox/ with Python and PyYAML available:

```bash
./bin/inventory --help
./bin/inventory -l init
./bin/inventory add lab01 -l --address 192.0.2.10 --user ops
./bin/inventory -l list
./bin/inventory list -l
./bin/inventory group add sasd_targets -l
./bin/inventory -l group assign lab01 sasd_targets
./bin/inventory show lab01 -l --format json
./bin/inventory validate -l
ansible-inventory -i inventory/hosts.yml --list
```

Use a disposable project directory for the example. IP is documentation-only.
No host is contacted. Assign a host to sasd_targets explicitly to use the
existing toolbox playbooks, subject to their own safety checks.

## Scope and provider

Options before or after a subcommand (including group commands) are equivalent.
-g/--global: /etc/sasd-ansible/inventory/hosts.yml.
-H/--home (default): $XDG_CONFIG_HOME/sasd-ansible/inventory/hosts.yml,
or $HOME/.config/sasd-ansible/inventory/hosts.yml.
-l/--local: ./inventory/hosts.yml.
-i/--inventory PATH: explicit .yml/.yaml file or directory containing hosts.yml.
Only one scope is allowed; no silent fallback. -h remains help.
--ansible is the default; --provider ansible is equivalent. Other providers
are intentionally unsupported and no packages for them are installed.

## Operations

init, list, show NAME, search TEXT, add NAME [--address ... --user ... --port ...],
edit NAME (same optional fields), remove NAME --apply, validate, path, summary,
capabilities, group list/show/add/remove/assign/unassign.
Group removal requires --apply; member hosts remain in the inventory.
Host removal also removes its memberships, not any files or software on the host.
--format json provides a versioned result for valid CLI invocations.
CLI argument errors use argparse exit 2, inventory errors exit 3, success exit 0.
No credentials, arbitrary Ansible variables, or private SSH keys in managed YAML.

The first version supports only a strict flat static YAML subset with all.hosts
and all.children; group host entries refer to the central host mapping.
Files created by init carry a management marker. Unmarked compatible files
can be read but never edited. INI, dynamic scripts, inventory plugins, nested
groups, arbitrary host/group variables and imports are deferred. validate checks
this file locally, not remote readiness or effective variable inheritance.
External group_vars/host_vars are neither read nor changed by this version.
Do not place real inventories in the public repository.

Changes are owner-only, use a cooperative nonblocking file lock and same-directory
atomic replacement; the previous contents are saved to a hidden .previous file
(mode 0600). Existing file permissions and ownership are preserved. Use trusted
directories, not attacker-writable paths. No automatic sudo; shared global
write access and permission provisioning require a separate design. External
editors not honoring the lock must not edit concurrently. No automatic restore
yet; preserve .previous and use it only after reviewing it. The tool does not
claim to preserve YAML comments/formatting in managed files.

Optional install in an isolated Python venv using pip install . from
ansible-toolbox/; both inventory and sasd-inventory entry points are installed.
Check command -v inventory before installation to avoid name conflicts.

## Sequence after this increment

1. Confirm CI and run inventory acceptance tests on Debian Bookworm.
2. Add verified backup/restore, safe disable/enable semantics, profile config,
   inventory permissions checks and a supported import workflow. Do not equate
   disabled with hidden from native Ansible until the contract is implemented.
3. Build common remote executor, target resolution, doctor and structured output;
   then host connectivity and read-only ad-hoc commands.
4. Reuse existing 26 playbooks, finish functional lab tests, then continue the
   prioritized development hitlist. No event/policy engine or automatic trigger.
5. Consider OpenSSH as a separate optional provider only after a concrete need;
   Checkmk/Zabbix/provider sync are not in the current development scope.

