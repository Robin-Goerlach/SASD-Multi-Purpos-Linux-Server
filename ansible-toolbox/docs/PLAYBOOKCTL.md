# playbookctl 0.31.0 — diagnostic runner and APT maintenance precheck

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
Inventory scope flags before/after command, only for validate, run, policy-check and precheck.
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
Currently status implemented-unverified only. The existing two
maintenance playbooks remain marked as potentially changing state.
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
No remote maintenance apply; 0.31 adds the separate read-only APT precheck described below. Direct native playbook use remains
subject to repository safety rules.

## Native diagnostic execution (development candidate)

Use only a confirmed disposable lab target, with an explicit authorized
non-root SSH account and independently verified host key. run requires
--confirm-diagnostic, one exact active host in sasd_targets, matching
installed SHA-256 allowlist and explicit source root. The flag is not an
authorization boundary. All 24 diagnostic files are eligible in this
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

Maintenance next requires a separate host-specific authorization and
privilege design, explicit apply, independent postcheck and lab evidence.
See PLAYBOOK-DEVELOPMENT.md and LAB-ACCEPTANCE.md. Native local tests do
not establish actual SSH, physical storage or production acceptance.

## Maintenance eligibility (local only)

    playbookctl policy-validate --source-root .
    playbookctl policy-check maintain/filesystem/apt-cache-cleanup lab01 -g --source-root .

See [MAINTENANCE-POLICY.md](MAINTENANCE-POLICY.md). No apply, policy write or privilege grant. A matching local policy is not an approval.

## APT cache precheck

    playbookctl precheck maintain/filesystem/apt-cache-cleanup lab01 -g --source-root . --confirm-precheck

Requires matching policy and explicit confirmation of a disposable target. This read-only probe is not apply, authorization, or verified repair. See [APT-CACHE-MAINTENANCE.md](APT-CACHE-MAINTENANCE.md).

## Delegated APT precheck (0.31.3)

    playbookctl privileged-precheck maintain/filesystem/apt-cache-cleanup lab01 -g --source-root . --confirm-privileged-precheck

Requires the separately accepted target check-only executable and narrow sudo boundary. See [APT-DELEGATED-CHECK.md](APT-DELEGATED-CHECK.md). No apply; only a lab candidate.

## Combined APT maintenance readiness (0.31.5)

    playbookctl maintenance-check maintain/filesystem/apt-cache-cleanup lab01 -g --source-root . --confirm-maintenance-check

One explicit check-only workflow with revalidation, shared time budget and independent baseline; not a cleanup or approval. See [APT-WORKFLOW-ACCEPTANCE.md](APT-WORKFLOW-ACCEPTANCE.md).

## Scratch readiness (0.32.2)

    playbookctl maintenance-check maintain/filesystem/tmp-scratch-cleanup lab01 -g --source-root . --confirm-maintenance-check

The existing privileged-precheck also accepts this ID. The private workspace cannot be inspected by the ordinary precheck. Combined readiness uses independent pinned root measurements and a check-only helper. See [SCRATCH-WORKFLOW-ACCEPTANCE.md](SCRATCH-WORKFLOW-ACCEPTANCE.md). No apply.

## Delegated service recovery precheck (0.33.2)

    playbookctl privileged-precheck maintain/services/failed-service-recovery lab01 -g --source-root . --confirm-privileged-precheck

Requires the separately reviewed, exact check-only target helper and policy/ledger. See [SERVICE-RECOVERY-HELPER.md](SERVICE-RECOVERY-HELPER.md). No apply or combined service maintenance-check yet.

## Independent lab service postcheck (0.33.3)

    playbookctl postcheck maintain/services/failed-service-recovery lab01 -g --source-root . --confirm-postcheck

Read-only fixed lab HTTP and systemd stability observations under pinned SSH and current controller policy. See [SERVICE-RECOVERY-POSTCHECK.md](SERVICE-RECOVERY-POSTCHECK.md). No apply, attempt completion or proof of repair causality.

## Combined service readiness (0.33.4)

    playbookctl maintenance-check maintain/services/failed-service-recovery lab01 -g --source-root . --confirm-maintenance-check

Compares initial, delegated and final independent observation; candidate_only is not authorization. See [SERVICE-RECOVERY-LAB.md](SERVICE-RECOVERY-LAB.md). No apply.

## H15 deleted-open log precheck (0.34.0)

    playbookctl precheck maintain/logging/deleted-open-log lab01 -g --source-root . --confirm-precheck

Exact lab unit, policy-pinned read-only allocation observation. See [DELETED-OPEN-LOG.md](DELETED-OPEN-LOG.md). No apply.

## H15 delegated precheck (0.34.1)

    playbookctl privileged-precheck maintain/logging/deleted-open-log lab01 -g --source-root . --confirm-privileged-precheck

Requires the exact reviewed check-only helper and matching independent target policy; see [DELETED-OPEN-LOG-HELPER.md](DELETED-OPEN-LOG-HELPER.md). No apply.

## RPM cache observation (0.35.0)

    playbookctl precheck maintain/filesystem/dnf-cache-cleanup lab01 -g --source-root . --confirm-precheck

The corresponding zypper-cache-cleanup ID selects the Zypper scope. Both are pinned policy prechecks only. See [RPM-CACHE-MAINTENANCE.md](RPM-CACHE-MAINTENANCE.md). No apply.

## RPM lock hint privileged precheck (0.35.3)

The DNF and Zypper cache IDs also accept privileged-precheck with the existing explicit confirmation and matching controller/target policies. The exact delegated check-only helper must be separately reviewed and installed on a disposable target. See [RPM-CACHE-LOCKS.md](RPM-CACHE-LOCKS.md). Both hint classifications remain blocked; no native lock acquisition or apply.

## Inactive service activation review (0.36.0)

The exact maintain/services/inactive-service-activation ID supports policy-pinned precheck only. Required constraints are the existing synthetic H14 lab unit, action review-activation and desired_state running/stopped/on-demand. See [SERVICE-ACTIVATION.md](SERVICE-ACTIVATION.md). No start, stop, boot configuration change or privileged operation.

## Activation intent privileged precheck (0.36.1)

The inactive-service-activation ID also supports exact delegated privileged-precheck for target policy and administrative hold. Both completed intent decisions remain blocked/7. See [SERVICE-ACTIVATION-INTENT.md](SERVICE-ACTIVATION-INTENT.md). No manager operation, shared service lock or apply.
