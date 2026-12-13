# Phase A — maintenance review, first consolidation (0.31.11)

Review scope: seven maintenance YAML candidates at 0.31.10, existing
operation-specific documentation and regression contracts. This is not
an exhaustive security audit of the controller, all 201 commands,
provider source code or target OS. Previous 0.31.10 push CI: three
workflows passed. No actual target execution in this increment.

| Candidate | Concrete review finding and correction |
| --- | --- |
| APT | Mount target alone insufficient; require reviewed ID/device/target and pre/post observations. Reject group/other-writable archive entries. |
| DNF | Same mount identity issue; native package command unchanged. |
| Zypper | Same mount identity issue; separate-download and retention guards retained. |
| Scratch | Recheck both file and parent mount before unlink. |
| Failed fixture | Skipped start only for initially running service; require active state before HTTP and stable initial invocation when skipped. |
| Inactive fixture | Same action/skip and HTTP gate; separate intent approval retained. |
| Synthetic log | Validate mount ID/device format and recheck both mounts before reload. |

Capacity candidates must accept a skipped action only if initial free
bytes already met the requested threshold; if action was needed, require
not skipped and native rc zero. Final capacity still must meet goal.
Scratch additionally requires absence after attempted unlink. A skipped
service start must match the initial running state. Native assertions
are tested with synthetic observations, not simulated remote command
execution. No changes to the diagnostic allowlist, native mutation argv,
catalog status, tmpfiles configuration, dependencies or runner privileges.

## Compatibility and operational consequences

The three package-cache apply procedures now require a new explicit
sasd_<provider>_expected_mount_identity string copied from independently
reviewed check-mode output. Older approval JSON must be updated after a
fresh preview; missing or changed identity rejects. This is a deliberate
pre-1.0 safety change, not automatic migration. Mount ID and major:minor
are namespace-local and can be reused; they do not prove filesystem
identity across reboots or eliminate races. Quiescent disposable VM
and separate approval still mandatory. Action attempts and independent
condition observations remain distinct; no retry or automatic rollback.

## Open review and acceptance work

- All seven candidates are unaccepted. Native provider behavior,
  locks, positive and negative full apply, real SSH, Bookworm-first
  tests and supported distro/version combinations are still open.
- Fixed HTTP and log fixtures do not recover real installed services.
  The HTTP probe is not a hard response-size bound or process identity
  authentication; target trust, reviewed configuration and dependencies
  remain prerequisites. Real log/evidence loss is prohibited.
- Cache provider configuration, path races, ACLs, mount namespaces and
  effective privileges require deeper review. The native playbooks are
  not a security sandbox. No blanket sudo for automated execution.
- Keep small operation-specific playbooks. Do not factor unrelated
  native commands or authorization into a general remediation framework.
  Shared test scaffolding is appropriate; shared privileged runtime is not.
- Reconcile original G01–G36 and H01–H74 acceptance criteria; H01–H17
  mapping exists but is partial and no package is formally accepted.
  Next: coverage/acceptance preparation and remaining resource/privacy
  review before Phase B. Do not infer completion from catalog counts.

No main merge, production rollout or SCR changes in this increment.

## Follow-up 0.31.12

See PHASE-A-ACCEPTANCE-MATRIX.md for exact Phase A title reconciliation,
remaining gaps and the lab sequence. The optional smoke extension checks
read-only native dispatch evidence, not health or native maintenance.
