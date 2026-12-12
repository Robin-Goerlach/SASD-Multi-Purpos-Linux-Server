# playbookctl 0.31.10 — catalog, validation, syntax and diagnostic runner

Diagnostic stage of the registered playbook interface. Uses the existing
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
    playbookctl run diagnose/system/uptime lab01 -g --source-root . --confirm-diagnostic

Run these examples from ansible-toolbox/. The host is a placeholder.
list/show/search/catalog/capabilities/validate are purely local metadata
operations. validate also reads the selected private static inventory
and requires one exact active non-root SSH account in sasd_targets.
Inventory scope flags before/after command, only for validate and run.
No free-form playbook path, extra vars, shell, tags, groups as targets,
arbitrary Ansible options or privilege escalation. No user-defined
playbook parameters in this stage. Validation alone grants no approval or execution authorization.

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
Diagnostic status is implemented-unverified; maintenance may be planned or implemented-unverified but is never executable through this runner. All seven maintenance entries are implemented-unverified lab candidates: APT, DNF, Zypper, scratch, failed-service, inactive-service and synthetic log reopen. None can run through playbookctl. See the respective maintenance documentation, including FAILED-SERVICE-RECOVERY.md, INACTIVE-SERVICE-ACTIVATION.md and DELETED-OPEN-LOG.md. The may_change_managed_state field denotes the maintenance category, not permission or actual effects.
Registration and validation alone do not enable execution. Diagnostic eligibility requires an exact SHA-256 match with the installed reviewed-code allowlist.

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
Local command envelopes still have execution_enabled false (no dispatch);
the catalog row or capabilities payload describes diagnostic eligibility.
No remote maintenance check or apply. Direct native playbook use remains
subject to repository safety rules.

## Native diagnostic execution (development candidate)

Use only a confirmed disposable lab target, with an explicit authorized
non-root SSH account and independently verified host key. run requires
--confirm-diagnostic, one exact active host in sasd_targets, matching
installed SHA-256 allowlist and explicit source root. The flag is not an
authorization boundary. All 28 diagnostic files are eligible in this
checkout; changed bytes must be reviewed and repinned in a later release.
Maintenance remains disabled even with confirmation. No arbitrary
extra-vars, tags, paths, local connection override or become. The private
one-host inventory and copied playbook bytes are used with fixed SSH
connection, limit, fork count and isolated callback/config. Default
controller deadline 90 seconds; 1..120 configurable. Native probe
timeouts remain 20 seconds each. No retries or scheduling.

A separate callback records exactly one play, only sasd_target, the
expected four tasks, per-probe labels/required flag/return code, successful
stdout and a boolean indicating stderr was present. Failure stderr and
Ansible debug/raw controller output are not returned. Successful stdout
can still contain sensitive device names, network data, journal text
and firewall details: keep all evidence private. Censored/no_log, oversized
or inconsistent evidence fails closed. Controller streams are bounded
to 1 MiB each, report to 512 KiB, each stdout/stderr to 64 KiB. These
are post-module/controller bounds, not target or Ansible-internal memory
limits. Remote termination is not guaranteed after controller timeout.
Mount diagnostics now omit filesystem-specific options and sources from
findmnt; df may still include source names. No managed-state changes
are intended, but routine logs, I/O, runtime artifacts and connection
effects are possible.

Run results use execution_mode diagnostic, dispatch_attempted, host,
playbook_id, SHA-256 identifiers, request_id, UTC timestamps and elapsed
time. Before dispatch target_contacted=false/changed=false; after an
unverified dispatch both may be null. A valid zero-change recap sets
changed=false; completed/partial probe evidence sets target_contacted=true.
A failure without a valid recap is never success. Require process exit 0,
envelope exit_code 0, status ok, matching host and playbook ID/digest,
and data.diagnosis_complete true. The recap and probe evidence are checked
against the reviewed task sequence. Optional failed probes or stderr
warnings return partial (7, or 6 for optional GNU timeout 124), not
success; required task failure returns 7, unreachable returns 4. An empty
host recap, skipped required task, contradictory counters or absent
result fail. A completed diagnosis is not a health verdict; independent
verification remains verifyctl. No automatic decision or mutation.

Future independently callable maintenance requires separate explicit host-specific authorization and
reviewed privileges, explicit apply, independent postcheck and lab evidence.
See PLAYBOOK-DEVELOPMENT.md and LAB-ACCEPTANCE.md. Native local tests do
not establish actual SSH, physical storage or production acceptance.

### Optional exact SSH host public key

`run` accepts `--host-key ED25519_BASE64` (the canonical base64 field of an independently verified `ssh-ed25519` host public key). The administrator must confirm the exact host/address/port and key via an independent trusted channel. No auto-discovery, TOFU, alternate-key fallback or automatic rotation. A private temporary known-hosts file and fixed alias restrict the isolated SSH invocation to the given key. Existing strict known-host checking remains when omitted; the option does not change inventory or approve execution. Never use an alert-provided key. Native OpenSSH config and fixture tests are not a real SSH handshake. See [DIAGNOSTIC-SAFETY.md](DIAGNOSTIC-SAFETY.md).
