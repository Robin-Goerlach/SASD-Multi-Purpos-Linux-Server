#!/bin/sh
# Use a dedicated temporary environment; never modify real inventories.
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
python3 -m venv --system-site-packages "$tmp/venv"
"$tmp/venv/bin/python" -m pip install --no-build-isolation --no-deps .
export XDG_CONFIG_HOME="$tmp/config"
export HOME="$tmp/home"
mkdir "$HOME"
"$tmp/venv/bin/inventory" --version
"$tmp/venv/bin/hostctl" --version
"$tmp/venv/bin/diskctl" --version
"$tmp/venv/bin/cpuctl" --version
"$tmp/venv/bin/sasd-cpuctl" --help >/dev/null
"$tmp/venv/bin/memctl" --version
"$tmp/venv/bin/sasd-memctl" --help >/dev/null
"$tmp/venv/bin/procctl" --version
"$tmp/venv/bin/svcctl" --version
"$tmp/venv/bin/sasd-netctl" --version
"$tmp/venv/bin/logctl" --version
"$tmp/venv/bin/pkgctl" --version
"$tmp/venv/bin/certctl" --version
"$tmp/venv/bin/backupctl" --version
"$tmp/venv/bin/secctl" --version
"$tmp/venv/bin/hwctl" --version
"$tmp/venv/bin/vmctl" --version
"$tmp/venv/bin/containerctl" --version
"$tmp/venv/bin/dnsctl" --version
"$tmp/venv/bin/sasd-dnsctl" --help >/dev/null
"$tmp/venv/bin/dhcpctl" --version
"$tmp/venv/bin/webctl" --version
"$tmp/venv/bin/dbctl" --version
"$tmp/venv/bin/raidctl" --version
"$tmp/venv/bin/lvmctl" --version
"$tmp/venv/bin/cgroupctl" --version
"$tmp/venv/bin/verifyctl" --version
"$tmp/venv/bin/sasdctl" --version
"$tmp/venv/bin/playbookctl" --version
"$tmp/venv/bin/sasd-playbookctl" --source-root "$PWD" capabilities --format json >/dev/null
"$tmp/venv/bin/sasdctl" show verify.https --format json >/dev/null
"$tmp/venv/bin/sasdctl" catalog --format json >/dev/null
"$tmp/venv/bin/sasd-verifyctl" --help >/dev/null
"$tmp/venv/bin/sasd-cgroupctl" --help >/dev/null
"$tmp/venv/bin/sasd-lvmctl" --help >/dev/null
"$tmp/venv/bin/sasd-raidctl" --help >/dev/null
"$tmp/venv/bin/sasd-dbctl" --help >/dev/null
"$tmp/venv/bin/sasd-webctl" --help >/dev/null
"$tmp/venv/bin/sasd-dhcpctl" --help >/dev/null
"$tmp/venv/bin/sasd-containerctl" --help >/dev/null
"$tmp/venv/bin/sasd-vmctl" --help >/dev/null
"$tmp/venv/bin/sasd-hwctl" --help >/dev/null
"$tmp/venv/bin/sasd-secctl" --help >/dev/null
"$tmp/venv/bin/sasd-backupctl" --help >/dev/null
"$tmp/venv/bin/sasd-backup-evidence" validate --file examples/backup-evidence.example.json >/dev/null
"$tmp/venv/bin/sasd-certctl" --help >/dev/null
"$tmp/venv/bin/sasd-pkgctl" --help >/dev/null
"$tmp/venv/bin/sasd-logctl" --help >/dev/null
"$tmp/venv/bin/sasd-netctl" --help >/dev/null
"$tmp/venv/bin/sasd-svcctl" --help >/dev/null
"$tmp/venv/bin/sasd-procctl" --help >/dev/null
"$tmp/venv/bin/sasd-diskctl" --help >/dev/null
"$tmp/venv/bin/sasd-hostctl" --help >/dev/null
"$tmp/venv/bin/inventory" init
"$tmp/venv/bin/inventory" add lab01
test "$("$tmp/venv/bin/sasd-inventory" list)" = lab01
"$tmp/venv/bin/inventory" edit lab01 --user ops
"$tmp/venv/bin/hostctl" ping lab01 --dry-run --format json >"$tmp/preview.json"
"$tmp/venv/bin/python" -c 'import json,sys; d=json.load(open(sys.argv[1])); assert d["status"]=="planned" and d["probe_invoked"] is False' "$tmp/preview.json"
"$tmp/venv/bin/python" -m pip uninstall -y sasd-administration-toolbox
test ! -e "$tmp/venv/bin/inventory"
test ! -e "$tmp/venv/bin/sasd-inventory"
test ! -e "$tmp/venv/bin/hostctl"
test ! -e "$tmp/venv/bin/sasd-hostctl"
test ! -e "$tmp/venv/bin/diskctl"
test ! -e "$tmp/venv/bin/sasd-diskctl"
test ! -e "$tmp/venv/bin/cpuctl"
test ! -e "$tmp/venv/bin/sasd-cpuctl"
test ! -e "$tmp/venv/bin/memctl"
test ! -e "$tmp/venv/bin/sasd-memctl"
test ! -e "$tmp/venv/bin/procctl"
test ! -e "$tmp/venv/bin/sasd-procctl"
test ! -e "$tmp/venv/bin/svcctl"
test ! -e "$tmp/venv/bin/sasd-svcctl"
test ! -e "$tmp/venv/bin/sasd-netctl"
test ! -e "$tmp/venv/bin/logctl"
test ! -e "$tmp/venv/bin/sasd-logctl"
test ! -e "$tmp/venv/bin/pkgctl"
test ! -e "$tmp/venv/bin/sasd-pkgctl"
test ! -e "$tmp/venv/bin/certctl"
test ! -e "$tmp/venv/bin/sasd-certctl"
test ! -e "$tmp/venv/bin/backupctl"
test ! -e "$tmp/venv/bin/sasd-backupctl"
test ! -e "$tmp/venv/bin/sasd-backup-evidence"
test ! -e "$tmp/venv/bin/secctl"
test ! -e "$tmp/venv/bin/sasd-secctl"
test ! -e "$tmp/venv/bin/hwctl"
test ! -e "$tmp/venv/bin/sasd-hwctl"
test ! -e "$tmp/venv/bin/vmctl"
test ! -e "$tmp/venv/bin/sasd-vmctl"
test ! -e "$tmp/venv/bin/containerctl"
test ! -e "$tmp/venv/bin/sasd-containerctl"
test ! -e "$tmp/venv/bin/dnsctl"
test ! -e "$tmp/venv/bin/sasd-dnsctl"
test ! -e "$tmp/venv/bin/dhcpctl"
test ! -e "$tmp/venv/bin/sasd-dhcpctl"
test ! -e "$tmp/venv/bin/webctl"
test ! -e "$tmp/venv/bin/sasd-webctl"
test ! -e "$tmp/venv/bin/dbctl"
test ! -e "$tmp/venv/bin/sasd-dbctl"
test ! -e "$tmp/venv/bin/raidctl"
test ! -e "$tmp/venv/bin/sasd-raidctl"
test ! -e "$tmp/venv/bin/lvmctl"
test ! -e "$tmp/venv/bin/sasd-lvmctl"
test ! -e "$tmp/venv/bin/cgroupctl"
test ! -e "$tmp/venv/bin/sasd-cgroupctl"
test ! -e "$tmp/venv/bin/verifyctl"
test ! -e "$tmp/venv/bin/sasd-verifyctl"
test ! -e "$tmp/venv/bin/sasdctl"
test ! -e "$tmp/venv/bin/playbookctl"
test ! -e "$tmp/venv/bin/sasd-playbookctl"
test -f "$XDG_CONFIG_HOME/sasd-ansible/inventory/hosts.yml"
