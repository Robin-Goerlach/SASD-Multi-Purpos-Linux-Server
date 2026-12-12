#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
python3 tests/check_catalog.py
command -v ansible-playbook >/dev/null
inventory=$(mktemp)
trap 'rm -f "$inventory"' EXIT HUP INT TERM
printf '[sasd_targets]\nsyntax-only.invalid ansible_connection=local\n' > "$inventory"
find playbooks -type f -name '*.yml' | sort | while IFS= read -r playbook; do
    ansible-playbook -i "$inventory" "$playbook" --syntax-check
done
