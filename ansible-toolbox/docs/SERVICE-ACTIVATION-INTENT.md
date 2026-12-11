# Independent activation intent and administrative hold (0.36.1)

Development snapshot. No service changes, native manager calls in
the new helper, automatic hold creation/release, sudoers modification
or installation. Existing H14 check-only helper bytes are unchanged.
H14 does NOT yet enforce these hold records; neither scenario has
a released native start path.

## Independent target policy

Fixed root-owned mode 0600 files:

- /etc/sasd-maintenance/service-activation.json
- /etc/sasd-maintenance/service-activation-hold.json

Both are mandatory; missing, malformed, symlinked, untrusted or
unreadable evidence denies. Reuse H14 bounded JSON, UTC parser and
trusted directory/file/local-account primitives. The policy requires
schema 1 and one exact grant (null denies). Grant fields: account,
uid, unit, action, desired_state, approval_ref, not_before_utc,
expires_at_utc, stop_disposition. Exact lab unit only, action
review-activation, actual non-root local account and delegated UID,
UTC window positive and at most 30 days. Stop disposition is
reviewed-restart-permitted, do-not-start or unknown. Neither
controller eligibility nor enablement implies this disposition.

The independent hold requires schema 1, exact unit, mode,
review_ref, not_before_utc, expires_at_utc. Modes:
clear, maintenance, intentional-stop, security-isolation,
manual-recovery. Every non-clear mode blocks regardless of whether
its window is past, future or current. A clear record must be
current and reference the exact grant approval_ref. Expiry is never
an automatic release, even on reboot. Require an explicit reviewed
clear record; no default absence=clear. No free-form reason, paths,
credentials or operator notes in the report. Private references
remain on target. Digests identify observed bytes, not signatures
or proofs of independent administrator consent.

Observe policy, hold, and local identity twice; compare private
records, digests and current-window result. This detects selected
changes, not all races or clock manipulation. No lock is acquired
yet. A separate service-operation boundary and administrative
hold-update protocol must coordinate H14 and activation before any
future dispatch. An administrator may still change policy or service
state independently. Never assume a check is a reservation.

## Delegated check

Separate reproducible stdlib bundle service_activation_bundle,
fixed installed path /usr/local/libexec/sasd/service-activation-check,
root-owned 0755, exactly --check-delegated, isolated/no-site Python
and matching sudo identity. Build as non-root; never execute a
user-writable checkout as root. No automatic provisioning.
15-second helper alarm, 20-second remote command timeout.
Controller matches exact helper digest, version, delegated account,
provider-specific fields, desired state and policy constraints, and
existing pinned SSH and policy revalidation.

On confirmed disposable lab with separately reviewed check-only
installation and matching private grants:

    playbookctl privileged-precheck maintain/services/inactive-service-activation lab01 -g --source-root . --confirm-privileged-precheck

Positive intent evidence yields intent_review_candidate_only.
All hold, disposition or intent conflicts yield administrative_block.
Both are blocked/7 at the controller, deliberately. Manager state,
dependencies, shared service lock, privileges, verified administrator
intent and approval remain unverified. The unprivileged precheck
is unchanged and cannot see the root-only hold. Do not treat either
route or their combination as authorization.

Lab examples contain a null grant and an expired non-clear hold;
they cannot permit activation. Actual installed helper and policy
tests remain open. Next review effective manager configuration,
conditions/assertions, dependency and activation graph, and shared
service-operation/attempt coordination. No native apply.
