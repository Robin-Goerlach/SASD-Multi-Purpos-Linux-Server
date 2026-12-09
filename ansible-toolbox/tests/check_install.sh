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
"$tmp/venv/bin/sasd-diskctl" --help >/dev/null
"$tmp/venv/bin/sasd-hostctl" --help >/dev/null
"$tmp/venv/bin/inventory" init
"$tmp/venv/bin/inventory" add lab01
test "$("$tmp/venv/bin/sasd-inventory" list)" = lab01
"$tmp/venv/bin/python" -m pip uninstall -y sasd-administration-toolbox
test ! -e "$tmp/venv/bin/inventory"
test ! -e "$tmp/venv/bin/sasd-inventory"
test ! -e "$tmp/venv/bin/hostctl"
test ! -e "$tmp/venv/bin/sasd-hostctl"
test ! -e "$tmp/venv/bin/diskctl"
test ! -e "$tmp/venv/bin/sasd-diskctl"
test -f "$XDG_CONFIG_HOME/sasd-ansible/inventory/hosts.yml"


