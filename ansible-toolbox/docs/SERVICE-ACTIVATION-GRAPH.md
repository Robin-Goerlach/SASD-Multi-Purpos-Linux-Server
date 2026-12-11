# Selected activation manager and dependency review (0.36.2)

Internal root-context development model, not an installed helper,
public CLI, native start or service state mutation. Existing H14
manager/graph modules and delegated helper artifacts are unchanged.
The 0.36.1 administrative hold is required before and after the
review. No real target contacted.

## Why inactive is not proof of failure

systemd 252 distinguishes pull-in dependencies (Requires, Wants,
BindsTo, Upholds), prerequisites (Requisite), ordering (Before,
After), conflicts and propagation/trigger edges. Conditions may
skip a start without putting the unit into failed state; asserts
can abort the start. ConditionResult and AssertResult describe
previous evaluation, not a fresh guarantee.

References:
- https://www.freedesktop.org/software/systemd/man/252/systemd.unit.html
- https://www.freedesktop.org/software/systemd/man/252/org.freedesktop.systemd1.html
- https://www.freedesktop.org/software/systemd/man/252/systemctl.html
- https://www.freedesktop.org/software/systemd/man/252/busctl.html

## Selected profile and evidence

Reuse the H14 exact disk fixture and mode check, effective manager
profile parser, direct prerequisite/conflict checks, bounded native
read and graph.collect implementation. No generic unit allowlist,
shell, native dispatch or new helper permission. Only the exact
sasd-recovery-lab.service root; additional names derive solely
from manager evidence and must pass graph exact-name validation.
The selected profile is intentionally restrictive: unexpected
drop-ins, ExecStart changes, hooks, trigger/propagation links,
dependencies or manager settings deny. Do not edit a production
configuration to pass this review.

The activation-specific adapter requires current eligible target
intent and clear administrative hold, an exact inactive candidate,
matching fixture bytes and mode, then direct prerequisites active
and shutdown conflict inactive. Check the global job queue before
and after. Query the two root unit D-Bus arrays Conditions and
Asserts with fixed busctl get-property calls against the exact
unit object path. Only exact typed empty arrays are accepted.
Nonempty or unavailable arrays deny; do not evaluate arbitrary
condition arguments, use historical results as authorization or
assume absence from omitted properties. Actual systemd version,
busctl serialization and fixed unit path need VM acceptance.

Traverse the selected H14 graph (64 referenced nodes, 256 edges,
depth 12). Re-read every queried node; distinguish ordering-only
edges from activation, prerequisites and conflicts. The activation
adapter requires inactive graph root and matches overlapping root
relationship sets to the separately observed effective configuration.
Block inactive pull-in/prerequisite units (including Wants), active
or transitional conflicts, contradictory prerequisites, activation
or ordering cycles and selected side-effect edges. Requisite and
conflict targets are observed but not recursively expanded merely
by that relationship; ordering-only targets are counted, not
queried. Do not represent this as a complete native transaction
simulation or dependency health proof.

Repeat condition array checks, compare exact parsed configuration
and runtime snapshot, then recheck jobs, disk fixture and intent.
One shared 120-second monotonic deadline; each fixed read at most
8 seconds, inherited 16 KiB native output cap and graph limits.
Kernel waits and filesystem reads are not hard-preempted. A
systemctl show may cause the manager to load unit metadata; no
start/stop jobs are requested. No raw graph names, commands,
condition arguments, paths or private policy references exported.

## Results and release

selected_review_candidate_only is possible only for the selected
checks; graph blockers produce blocked, inconsistent/missing
evidence raises a fixed internal denial. No public remote route
or privileged entry consumes this module. The existing precheck
and delegated policy/hold check are unchanged. No positive
manager_configuration_verified, conditions_verified,
dependencies_verified, transitive_dependencies_verified,
administrator_intent_verified, shared_service_lock_verified,
transaction_simulated or approval/apply flags. Verification
remains null. Native apply unconditionally denies.

Tests use synthetic systemd and D-Bus observations and substituted
policy/filesystem evidence; they exercise actual reused graph
and parser code, not a live systemd manager. Common Bookworm
implicit dependencies can block the narrow graph; assess rather
than suppress these edges. Actual VM review must establish the
installed property/output contract, all relevant dependencies,
conditions/assertions, jobs, dynamic runtime and security effects,
and functional endpoint. The hold and H14 are not yet coordinated
under a shared operation boundary. Next: common service-operation
lock and durable attempt accounting, with independent intent
revalidation. No native start release.
