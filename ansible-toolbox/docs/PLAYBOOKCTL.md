# playbookctl 0.28.0 — local catalog, validation and native syntax

First stage of the registered playbook interface. Uses the existing
catalog.json in a reviewed ansible-toolbox checkout as the sole source
of registered IDs. No duplicate static catalog. Explicit --source-root
is required (including after pip installation); the Python package does
not install the playbook library. Do not select an untrusted checkout.

    playbookctl --source-root . list
    playbookctl list --kind maintain --source-root .
    playbookctl show diagnose/filesystem/disk-usage --source-root .
    playbookctl search filesystem --source-root .
    playbookctl capabilities --source-root .
    playbookctl catalog --source-root . --format json
    playbookctl validate diagnose/filesystem/disk-usage lab01 -g --source-root .
    playbookctl syntax diagnose/filesystem/disk-usage --source-root .

Run these examples from ansible-toolbox/. The host is a placeholder.
list/show/search/catalog/capabilities/validate are purely local metadata
operations. validate also reads the selected private static inventory
and requires one exact active non-root SSH account in sasd_targets.
Inventory scope flags before/after command, only for validate.
No free-form playbook path, extra vars, shell, tags, groups as targets,
arbitrary Ansible options or privilege escalation. No user-defined
playbook parameters in this stage. No approval or execution capability.

Catalog validation checks exact schema, unique IDs, canonical path
correspondence, allowed kinds/status, opt-in field for maintenance,
bounded regular files, owner and write modes, and a single play with
hosts sasd_targets. Reads refuse final symlinks and symlink directories
below the supplied checkout, hardlinks and oversized or detectably
changing files. Trusted checkout and ancestors are required; these
checks are not an atomic filesystem boundary or a defense against a
privileged local adversary. Hashes identify observed bytes only, not
signature, authorization, semantic safety or an assertion of a specific
Git commit. The whole catalog is checked before selection. Unregistered
files are never selected; CI separately checks catalog completeness.
Currently status implemented-unverified only. The existing two
maintenance playbooks remain marked as potentially changing state.
Registration and validation do not enable execution.

syntax is an explicit local native ansible-playbook --syntax-check,
using only copied registered bytes, private workspace, synthetic
syntax-only.invalid inventory in sasd_targets, fixed limit and isolated
Ansible config/environment. No intended target connection and no real
inventory loaded. It is not a sandbox for malicious YAML or plugins:
only reviewed trusted source and installed Ansible/modules are allowed.
It uses the shared bounded controller process runner; native output is
not echoed. Syntax success does not prove a task can run, that privileges
are appropriate or a recovery is effective. Runtime includes/roles are
not supported as a library mechanism in this release.

JSON envelope schema 1: tool_id, toolbox_version, execution_mode
(local-only or local-syntax), target_contacted false, changed false,
execution_enabled false, status, exit_code, data. validate success uses
status planned, local_validation_passed true, approval_granted false and
verification_passed null. Exit 3 invalid metadata/target/arguments;
5 unavailable file or local executable; 6 controller deadline;
7 syntax/other execution failure. argparse syntax errors remain exit 2.
No remote check or run command yet: neither maintenance nor diagnosis
is dispatched by playbookctl in 0.28.0. Direct native playbook use remains
subject to repository safety rules and is not authorized by this command.

Next: isolated single-target diagnostic runner, robust play-level recap,
bounded/private per-task evidence and rejection of empty/unreachable
runs. Maintenance requires a separate host-specific authorization and
privilege design, explicit apply, independent postcheck and lab evidence.
See PLAYBOOK-DEVELOPMENT.md and LAB-ACCEPTANCE.md.
