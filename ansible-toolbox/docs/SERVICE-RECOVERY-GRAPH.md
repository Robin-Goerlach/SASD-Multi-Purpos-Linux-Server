# H14 indirect relationship analysis and elapsed attempt budget (0.33.6)

Internal development snapshot, no install or native apply. The existing
check-only helper bytes, controller policy, public CLI and operation
registry are unchanged. The graph reviewer is separate from the direct
lab reviewer and is not an authorization source.

## Relationship graph

service_graph.py is a reusable stdlib-only model with an internal reader
interface. Start from one exact unit. Validate each manager property and
canonical Id, loaded state, no pending daemon reload, bounded ASCII output,
and exact non-wildcard unit names. Unsupported escaping or uninstantiated
templates fail closed. No general shell, arbitrary command or URL.

- Traverse Requires, Wants, BindsTo and Upholds breadth-first. These
  selected activation edges may pull in other units; a prerequisite
  already seen is not expanded again.
- Observe Requisite targets without expanding solely on that relation.
- Observe Conflicts and ConflictedBy targets without traversing their
  activation closure. Require inactive conflicts, active pull-in and
  Requisite prerequisites. A unit that is both required and conflicting
  is a blocker.
- Record Before and After as directed ordering edges. Ordering alone
  does not pull in a unit. Check ordering cycles on the expanded closure,
  with opposite direction for After. Distinguish activation cycles:
  those require conservative manual review, not a claim that systemd
  necessarily rejects every dependency cycle.
- Count selected forward and reverse hook, trigger, propagation and
  coupling relationships without expanding them. Any such relationship
  in an expanded unit requires manual review. This includes common
  reverse relationships and is deliberately likely to block real hosts.
- Re-read every actually observed unit; differences in selected
  property sets or active states invalidate the result. A repeated
  observation is not an atomic systemd transaction snapshot.

Limits: 64 distinct referenced names, 256 typed edges, 12 activation
levels from the root, 16 KiB raw output per query. Boundary observations
are validated but their outgoing edges are not added to the closure.
All limits fail closed, never produce a truncated positive result.
The summary exposes only counts, booleans and fixed blocker codes, not
raw native output, unit names or command lines.

selected_graph_complete refers ONLY to the specified traversal.
selected_graph_clear means no blockers in that traversal, not complete
transitive safety. Ordering cycles outside the expanded closure,
unexpanded boundary effects, implicit/unsupported property semantics,
manager defaults, state races, and the actual job transaction remain
outside the proof. transitive_dependencies_verified, transaction_simulated,
approval_granted and apply_enabled remain false even with no blockers.

## Local native adapter

service_graph_review.py uses the fixed lab root, validates all observed
names, and calls only bounded systemctl show and list-jobs through the
existing native reader. No caller-supplied root or argv, no remote
registry, sudo rule, CLI or packaging into the check-only bundle. Root
console candidate only. Empty job queue is required before and after;
90-second shared observation deadline and at most eight seconds per
query. Querying units may load metadata in the manager; no start job
is intentionally queued. Failure, unknown output and time exhaustion
deny a result. Not yet wired into native apply or accepted on Bookworm.

## Internal attempt elapsed budget

service_apply.py now establishes a 240-second monotonic total elapsed
budget for the fixture-tested sequence. It checks budget before review,
reservation, dispatch, after dispatch, around the lock and policy
guards and before finalizing. Requires at least 20 seconds left before
dispatch. Native start already has its own 20-second subprocess timeout.
The local postcheck receives the smaller of its normal timeout and the
remaining total budget, and requires at least 30 seconds available for
the stability window. Bound individual post reads by remaining time.

This is an orchestration deadline, not hard preemption of arbitrary
callbacks, kernel I/O, fsync or external systemd jobs. Trusted native
adapters still need bounded execution and a reviewed outer deadline.
If time expires after reservation, mark unknown where possible;
otherwise the reservation remains spent. If native start was attempted,
never claim rollback or retry automatically. Durable ledger completion
itself may take longer than the remaining budget. The native start
gate remains false, and no public operation changes the ledger.

## Acceptance and future reuse

Synthetic tests cover indirect pull-in, inactive prerequisite, conflict,
ordering-only reference, boundaries, cycles, contradictory edges, side
effects, strict parser, node/edge/depth limit, changed second observation,
fixed native adapter and deadline, and total attempt deadline before and
after reservation/dispatch and before verification.

On the disposable Bookworm VM, capture actual systemd properties and
relationships first. Review missing fields, escaped instance names and
implicit/reverse edges without automatically relaxing blockers. The
adapter is intentionally conservative and may not return a clear graph
even on an ordinary healthy installation. Establish transitive effects,
endpoint ownership, incident review, trusted privileged packaging and
real SSH/sudo/systemd acceptance before enabling start. No VM was
accessed for this increment. Later the pure graph model can be reused
by read-only diagnostics and other maintenance workflows.
