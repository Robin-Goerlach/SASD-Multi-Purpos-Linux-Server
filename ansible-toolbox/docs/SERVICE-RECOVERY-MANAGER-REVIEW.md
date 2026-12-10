# H14 effective systemd configuration review (0.33.5)

Internal lab-only code, not an installed helper or a public command.
Native start remains disabled. No changes to the deployed check bundle,
controller grant schema, systemd state or attempt ledger.

## Why disk content is not enough

An enabled service can have changed drop-ins, loaded configuration that
differs from disk, command hooks, conflicting units, automatic activation
edges or pending manager jobs. Even an exact expected unit file cannot
establish all of those properties. systemd adds implicit dependencies
(e.g. sysinit.target and shutdown.target); distinguish pull-in (Requires,
Wants) from ordering (After, Before). Conflicts may stop other units.
See systemd.unit(5), systemd.service(5), systemctl(1) for systemd 252:
https://www.freedesktop.org/software/systemd/man/252/systemd.unit.html

## Selected profile

service_native_review.py checks only sasd-recovery-lab.service. It uses
fixed read-only argv and the existing bounded native process reader.
Raw command lines, environment and dependency names are not emitted.
All queried properties must exist exactly once, including empty ones.
Unknown formats, warning, timeout or missing evidence deny the review.

- Exact fixture unit and program bytes, trusted paths/ownership/mode,
  and root-controlled mode file containing ok followed by newline.
- Loaded identity, fragment path, no drop-ins or source override,
  no pending daemon reload, enabled/simple unit, DynamicUser,
  NoNewPrivileges, selected filesystem and device protections,
  restricted address families and exact single ExecStart command.
- No unexpected command hooks, environment injection fields,
  root or bind paths, supplementary groups or activation hooks.
- Direct Requires/Wants restricted to a small reviewed set of basic
  infrastructure targets, system slice, root/temp mounts and journal
  socket. Every observed pull-in dependency must already be loaded
  and active; missing or inactive dependency blocks.
- Separate direct ordering and reverse-edge checks; only the expected
  shutdown conflict, which must be inactive. No arbitrary service
  conflict, activation/stop/reload propagation or trigger edges.
- Global job queue must be empty before and after the observations.
- Re-read selected effective properties and exact disk/mode checks;
  changed values block. One 45-second monotonic review deadline,
  at most 8 seconds for each native query.

The selected profile is intentionally conservative and may deny legitimate
Bookworm configurations (e.g. implicit dependencies, output format or
distribution-specific defaults). Do not loosen a check merely because a
fixture is blocked. Establish actual systemd property availability,
serialization and implicit edge evidence on the disposable VM first.

A passed check means selected_manager_checks_passed, not comprehensive
manager_configuration_verified, dependencies_verified, incident_reviewed,
endpoint_ownership_verified, approval_granted or apply_enabled.
Those remain false. No actual transitive dependency closure, transaction
simulation, external actor exclusion, manager-wide default verification,
binary/library integrity, security-incident review or socket ownership
proof is established. Empty job queue is a point-in-time observation,
not a reservation. The systemd manager and root remain trusted.
Never treat this report as authorization for start.

## Native independent observation adapter

The internal post_read adapter reuses the same fixed systemd properties
and HTTP backend as the independent controller postcheck, without SSH.
No caller-supplied argv, URL, service or additional operation. It provides
a local candidate for later attempt-bound completion under the same lock.
It is not bundled, installed or wired into a released apply path.
A reviewed privileged packaging boundary, total apply deadline,
fresh target policy/lock revalidation, actual endpoint ownership and
transitive effects still need acceptance. No native service start.

## Tests and Bookworm acceptance

Synthetic tests cover exact settings, unexpected hooks/environment,
drop-ins, unit/command mismatch, direct edge types, conflicts,
inactive prerequisites, pending jobs, changed snapshots, missing
or duplicate properties, mode file mismatch, native errors and deadlines,
and fixed native postcheck operations. No actual manager query is made.

Use SERVICE-RECOVERY-LAB.md to prepare the isolated Debian 12 VM.
Capture the actual properties and job output on the console, review
the dependency graph and compare the selected profile without weakening
the gates automatically. Test altered drop-ins, unexpected direct and
transitive dependencies, an active conflict, pending jobs, mode changes
and a configuration reload between checks. Preserve evidence privately.
Only then evaluate the remaining native apply gates; do not enable apply
from this release. Later repeat for Debian 13, Rocky and openSUSE.

## 0.33.6 follow-up

A separate bounded graph reviewer traverses selected indirect activation edges and distinguishes ordering cycles, conflicts and boundary observations. It does not establish a safe complete transaction or change the prior direct reviewer. See [SERVICE-RECOVERY-GRAPH.md](SERVICE-RECOVERY-GRAPH.md).
