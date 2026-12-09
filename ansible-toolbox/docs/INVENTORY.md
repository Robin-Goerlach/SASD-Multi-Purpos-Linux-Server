# inventory 0.4.0 – recovery and deployment hardening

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
groups, arbitrary host/group variables are deferred; restricted import is described below. validate checks
this file locally, not remote readiness or effective variable inheritance.
External group_vars/host_vars are neither read nor changed by this version.
Do not place real inventories in the public repository.

Changes are owner-only, use a cooperative nonblocking file lock and same-directory
atomic replacement; the previous contents are saved to a hidden .previous file
(mode 0600). Existing file permissions and ownership are preserved. Use trusted
directories, not attacker-writable paths. No automatic sudo; shared global
write access and permission provisioning require a separate design. External
editors not honoring the lock must not edit concurrently. The .previous file remains a one-step recovery copy; explicit backup/restore uses a separate .snapshot. The tool does not
claim to preserve YAML comments/formatting in managed files.

Optional install in an isolated Python venv using pip install . from
ansible-toolbox/; both inventory and sasd-inventory entry points are installed.
Check command -v inventory before installation to avoid name conflicts.

## Sequence after this increment

1. Confirm CI and run inventory acceptance tests on Debian Bookworm.
2. Finish shared inventory permission design and acceptance; import and profiles are available.
3. Build common remote executor, target resolution, doctor and structured output;
   then host connectivity and read-only ad-hoc commands.
4. Reuse existing 26 playbooks, finish functional lab tests, then continue the
   prioritized development hitlist. No event/policy engine or automatic trigger.
5. Consider OpenSSH as a separate optional provider only after a concrete need;
   Checkmk/Zabbix/provider sync are not in the current development scope.



## Lifecycle and recovery (0.2.0)

- inventory disable NAME -g --apply: remove the host from active YAML and retain
  its variables and group memberships as JSON in a single ignored YAML comment.
- inventory enable NAME -g --apply: restore the host and current saved groups.
- inventory list --all: include inactive hosts; normal list is active only.
  show indicates active status; search includes both. Group deletion also
  removes saved memberships; edit/assign/unassign/remove work on inactive hosts.
- inventory backup: create a private hidden .snapshot adjacent to hosts.yml.
  --replace explicitly replaces it. This is a local snapshot, not off-host backup.
- inventory restore: preview; add --apply to restore. The current contents are
  saved in .previous before replacement. The snapshot is never consumed.
- inventory compare --against PATH: compare names, variables, memberships and
  active status with another supported inventory file/directory, no changes.
- inventory export --type yaml (or json): emit active native inventory only to
  stdout; this is not a backup. Inactive hosts are intentionally excluded.
- inventory permissions: report file/parent mode and ownership indicators;
  does not audit ACLs, symlink ancestors or all trust conditions.

The v2 format uses one atomic file for active and inactive state. Old managed v1
files migrate on mutation; older CLI versions must not write v2 files. Native
Ansible ignores the metadata comment. This excludes the host from this file,
not from any other inventory sources or already running jobs. This is not a
network isolation or authorization boundary. Do not round-trip the managed file
through other YAML editors: removing comments destroys inactive data. Use the
snapshot for preserving complete state. Keep backups private. Do not pass an
inventory directory containing other active sources if exclusion is required;
use the explicit hosts.yml. Only trusted owner-controlled paths are supported.


## Import and profiles (0.3.0)

inventory import --file /path/source.yml previews a local import. Add --apply
to create the destination or fill an empty managed destination. Never overwrites
a populated inventory. Supports the managed v1/v2 format and a native YAML
subset: one all group, optional hosts/children, one level of groups and only
ansible_host, ansible_user, ansible_port host variables. Repeated host definitions
must agree where they overlap. Group variables, dynamic inventories, nested
groups, INI, external group_vars/host_vars and arbitrary variables are refused.
No source file modification; comments/formatting of unmanaged YAML are not
preserved. Import from a trusted source; inventory is executable configuration
for downstream Ansible. Never import untrusted inventories. Test effective
inventory with ansible-inventory before using it remotely.

Named profiles are explicitly selected; no implicit default profile or silent
fallback. Store one private JSON file per name under XDG_CONFIG_HOME (or
~/.config)/sasd-ansible/profiles. A profile holds only an absolute inventory
path, no credentials. It is mutually exclusive with -g/-H/-l/-i.

    inventory profile add lab --path /absolute/path/to/hosts.yml
    inventory --profile lab list
    inventory list --profile lab
    inventory profile list
    inventory profile show lab
    inventory profile remove lab --apply

Removing a profile does not modify its inventory. Profile creation and import
require trusted owner-controlled paths; checks are not a complete ACL or
ancestor trust audit.

inventory doctor reports Python/PyYAML versions, presence of Ansible and SSH,
selected inventory parsing and POSIX mode indicators. Missing/invalid inventory
or unsafe file/parent writable modes give exit 3; missing remote executables
are informational because local inventory operations need neither. Doctor does
not execute Ansible plugins, test SSH credentials or contact hosts. JSON mode
reports the same local observations.

## Installation and manpage

Use a virtual environment and install from the reviewed checkout. Do not
overwrite an existing inventory executable (check command -v inventory);
the alias sasd-inventory is also provided.

    python3 -m venv "$HOME/.local/venvs/sasd-admin"
    "$HOME/.local/venvs/sasd-admin/bin/python" -m pip install .
    "$HOME/.local/venvs/sasd-admin/bin/inventory" --version
    install -Dm644 man/inventory.1 "$HOME/.local/share/man/man1/inventory.1"
    man -l man/inventory.1

The venv path can be added to PATH intentionally. No system-wide install or
sudo is required. Existing CI uses temporary directories; no real inventories.


## Explicit disaster recovery (0.4.0)

    inventory restore -g --recover
    inventory restore -g --recover --apply

The first command is read-only. Recovery can restore a missing or invalid
inventory from the private owner-controlled snapshot. Damaged existing bytes
are preserved in a private .damaged-<sha256> file; the .previous backup is not
overwritten in this case. Recovery does not override a symlink, nonregular
file, unsafe ownership or unsafe permissions. A malformed snapshot is refused.
A valid but unwanted inventory is restored normally with --apply. The
snapshot is local, so independent off-host backup is still necessary.

## Global ownership and installation

The current write model deliberately uses one accountable owner. The inventory
directory must be a real directory owned by the current effective user and not
writable by group or others; lock files are private and owner-controlled.
An authorized group can be granted read/traverse permission by the site
administrator (e.g. root-owned directory mode 0750 and file mode 0640).
Do not grant shared write access or blanket sudo to Python, pip, inventory,
or Ansible. Group readers cannot change the inventory and do not have access
to private snapshots. Use a reviewed, separately authorized owner workflow
for changes. Ancestor trust, ACLs, ownership of the installed executable and
the real effective user remain deployment responsibilities. Local profiles
are per-user. Do not execute a user-writable checkout as root.

For user-local installation, use the isolated venv procedure above. Remove
only the dedicated venv and manually installed manpage to uninstall; inventory,
profiles and backup data must remain. Check both command names for collisions.
CI tests the actual installed console scripts and uninstallation in a
temporary venv, without touching host inventories. Distribution and real
global permissions acceptance remain separate from CI.

Bash and Zsh completion examples in completions/ are optional and static:
they complete commands/options only, never read host lists or execute Ansible.
Load them explicitly in a trusted user shell. These are basic completions,
not exhaustive context-sensitive parsers.
