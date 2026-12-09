# sasdctl 0.25.0 – local interface catalog

    sasdctl tools
    sasdctl list --tool diskctl
    sasdctl list --kind verification
    sasdctl show verify.https
    sasdctl search "thin pool"
    sasdctl capabilities --format json
    sasdctl doctor
    sasdctl version
    sasdctl catalog --format json

No inventory or target is needed. No execution dispatcher, arbitrary
module, shell, playbook invocation, scheduler or new remote probe.
The catalog is generated locally from the trusted installed CLI builders
and their actual argparse definitions, including nested inventory
commands and local backup evidence helper. All 201 diagnostic/verification
command names are included; aliases refer to primary programs, not
duplicated operations. Catalog commands themselves are also described.
The existing repository catalog.json for incident scenarios/playbooks
is separate and remains unchanged. Neither catalog authorizes a change.

Operation IDs match existing single-host result tool_id values
(e.g. disk.usage, cpu.sample, network.dns, verify.https).
Local inventory/helper/catalog IDs are discovery identifiers, not a
claim that their existing output uses the same envelope. Tool and
command tokens, declared parameters, defaults, choices, repeatable
arguments, backend, execution perspective, descriptions, prerequisite
hints, permission assumptions, side-effect notes and documentation
links are returned. Shared inventory options are separate; profile
management does not use inventory scope. Parser required flags are
not the full runtime requirements (e.g. inventory remove --apply,
exact target name, port bounds, provider support and file validation).
Never construct a shell command by concatenating untrusted values.
The catalog does not validate target capabilities or permissions.

All catalog results are JSON (indented text mode or compact JSON).
schema_version 1 envelope: toolbox_version, tool_id, status,
exit_code, data. Catalog payload adds its own schema_version and
operation metadata. No exact per-operation output schema yet: refer
to each tool's documentation and preserve unknown/failed observations.
Exit 3 unknown tool/ID/invalid search; exit 5 missing local ad-hoc
prerequisite in doctor; exit 7 catalog construction defect. argparse
syntax errors retain exit 2. --version prints plain version.
doctor only detects local executable presence and PyYAML package
metadata; it does not execute programs or check compatibility,
inventory, SSH or remote dependencies. ansible-playbook presence is
informational until the playbook runner is implemented. Use inventory
doctor separately to validate the selected inventory.

CI checks coverage against installed script declarations, parameter
metadata, exact IDs, filters, local-only behavior and install/uninstall.
Catalog metadata describes read-only intent, not side-effect-free
execution or authorization. Existing inventory mutation commands
are marked separately, not silently classified as diagnostics.
Target acceptance, detailed output schemas, executor hardening,
dry-run consistency and catalog-registered playbook execution remain
separate milestones.
