# Administration toolbox — installation and everyday use

Development version 0.27.0. No production acceptance yet. The controller
runs the SASD CLI and Ansible; target systems do not need this package.
Start with a disposable Debian 12 lab. Use an ordinary controller user,
a supported controller Python/Ansible combination and existing authorized
non-root SSH accounts. Python package minimum is not a guarantee of
Ansible compatibility. The package uses PyYAML; ansible-core and OpenSSH
are separately installed prerequisites for remote probes. No Galaxy
collections, Docker SDK, database SDK or permanent SASD agent.

## Install on a development controller

Use a reviewed checkout of feature/ansible-operations-toolbox. Record
the exact commit. Do not install on inf01 or deploy its AP configuration
as part of this procedure. Example for a Debian development controller
with an approved package installation and Python environment:

    cd ansible-toolbox
    python3 -m venv "$HOME/.local/venvs/sasd-toolbox"
    . "$HOME/.local/venvs/sasd-toolbox/bin/activate"
    python -m pip install .
    python -m pip install 'ansible-core>=2.19,<2.22'
    sasdctl version
    sasdctl doctor
    ansible --version
    ssh -V

Install Python venv and OpenSSH client through your distribution if absent.
Choose an Ansible release compatible with the actual controller Python and
target Python; do not force installation of an incompatible release. Use
approved repositories/package indexes, reviewed package versions and hashes
where available. A virtual environment prevents modifying the system Python.
No automatic package installation on target. For other distributions install
equivalent approved prerequisites; target utilities are optional per command.
Avoid executing as root. To remove the Python package, use pip uninstall
sasd-administration-toolbox inside that venv. Existing inventories are retained.

## Inventory

Use a private working directory outside the repository:

    umask 077
    mkdir -p "$HOME/sasd-lab"
    inventory -i "$HOME/sasd-lab/hosts.yml" init
    inventory add lab01 -i "$HOME/sasd-lab/hosts.yml" --address 192.0.2.10 --user ops
    inventory validate -i "$HOME/sasd-lab/hosts.yml"
    inventory list -i "$HOME/sasd-lab/hosts.yml"

The address is documentation-only; replace it with a confirmed isolated
lab target before any network request. Establish host trust independently
at the lab console and install the verified public host key in known_hosts
for the actual address/port. Do not disable strict host-key checking or
auto-accept keys. Default keys and a trusted SSH agent are supported;
arbitrary SSH config, ProxyJump and custom key paths are not yet supported.
Do not add private keys/passwords/extra variables to inventory or Git.
Global -g, home -H (default), local -l, explicit -i and named --profile
select one scope. See INVENTORY.md.

## Discover, preview, observe, verify

    sasdctl search "thin pool"
    sasdctl show disk.usage
    sasdctl list --tool raidctl
    hostctl ping -i "$HOME/sasd-lab/hosts.yml" lab01 --dry-run
    diskctl usage -i "$HOME/sasd-lab/hosts.yml" lab01 --dry-run

Only after a confirmed lab target and host key:

    hostctl ssh-check -i "$HOME/sasd-lab/hosts.yml" lab01
    hostctl ping -i "$HOME/sasd-lab/hosts.yml" lab01
    hostctl facts -i "$HOME/sasd-lab/hosts.yml" lab01
    diskctl usage -i "$HOME/sasd-lab/hosts.yml" lab01 --format json
    cpuctl sample -i "$HOME/sasd-lab/hosts.yml" lab01
    memctl usage -i "$HOME/sasd-lab/hosts.yml" lab01

All scope flags before/after command; --dry-run is a subcommand option
after command. One exact active target only. No implicit become, group
execution or arbitrary remote modules. Optional tools return failures if
unavailable or not authorized. Do not relax permissions to get a green
diagnostic. Ansible creates ordinary SSH/session artifacts.

Storage: diskctl, raidctl and lvmctl examine distinct layers. Resource
analysis: cpuctl, memctl, procctl, svcctl and cgroupctl share the remote
executor; cpuctl sample gives a one-second interval. Avoid aggressive
polling of du, lsof, SMART, LVM, journal verify, container storage and
package verification, especially on old machines. Use sasdctl and the
individual manuals for prerequisites. No default automatic repair.

Verification: specify an expected condition with verifyctl. Use the
correct perspective (controller endpoint vs target-side observation).
Do not mistake preview success for an observation, or a loaded active
systemd unit for functioning application. See RESULT-CONTRACT.md.

## Acceptance and operational boundaries

Follow LAB-ACCEPTANCE.md; never run destructive fault injection on real
hosts. The existing maintenance playbooks are not released for automatic
production use. No scheduler, automatic decisions, retries or deployment
are supplied. Future playbook runner must be catalog-restricted and
separately approved for mutations. Keep inventories, captured output,
credentials and acceptance records outside Git.
