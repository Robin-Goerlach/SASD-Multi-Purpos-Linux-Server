#!/bin/sh
set -eu

repository_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$repository_dir"

python3 -m unittest discover -s tests -v
python3 sasd_host_inventory.py --output local/host-facts.json --force

printf '%s\n' \
  "Codex-Vorbereitung abgeschlossen." \
  "Bestandsaufnahme: local/host-facts.json" \
  "Nächster Schritt: docs/CODEX-RUNBOOK.md und AGENTS.md abarbeiten."
