# H06 scratch readiness integration — 0.32.2

The existing playbookctl privileged-precheck and maintenance-check now
accept maintain/filesystem/tmp-scratch-cleanup. No apply entry point
or real deletion is exposed. Use only a separately authorized
disposable lab target after local preparation and review.

    playbookctl maintenance-check maintain/filesystem/tmp-scratch-cleanup lab01 \
        -i /absolute/private/hosts.yml --source-root . \
        --confirm-maintenance-check --format json

    playbookctl privileged-precheck maintain/filesystem/tmp-scratch-cleanup lab01 \
        -i /absolute/private/hosts.yml --source-root . \
        --confirm-privileged-precheck --format json

The scratch directory is private, not readable by the SSH account.
The ordinary APT precheck command therefore refuses the scratch ID.
The combined workflow starts with a pinned, unprivileged df measurement
of root. If the controller trigger is not met, it stops without acquiring
the workspace lock or invoking sudo. Otherwise it calls only the
fixed scratch-check executable with the single --check-delegated
argument, then measures root available bytes independently again.
Every step revalidates the exact active inventory target and controller
policy. The default 120-second shared controller budget and native
timeout caveats are the same as for APT. The direct delegated check
uses the existing 45-second default and a 40-second native timeout.

The helper must be built and reviewed as described in
SCRATCH-PRODUCER-API.md. The exact 0.32.1 helper source and version
remain unchanged. Bundle package initialization bytes are pinned to
the previous 0.32.1 content so a controller-only version bump does not
change the expected bundle digest. Any actual helper-source change
still requires review and rebuilding. A digest is consistency evidence,
not attestation of the remote process or host.

A local administrator must prepare the dedicated workspace and target
policy, verify external cleanup exclusion, and review the exact
check-only sudo boundary separately. No sudoers file is supplied,
installed or automatically modified. Permit no generic interpreter,
shell or Ansible become. Follow the APT delegated check privilege
principles for this distinct fixed executable and argument. No broad
rights, environment override, automatic policy changes or retries.
The controller requires schema 2 with an exact Ed25519 host public
key. The target policy and helper must independently validate the
account and UID. Both threshold sets constrain readiness:
min(trigger) and max(required minimum).

The controller verifies the exact helper success envelope, version,
digest, account, count bounds, byte values and consistent target
decision. No names or file contents are returned. Nonzero native
result, unexpected stderr, malformed evidence or a changed policy
blocks readiness. Positive results are planned/candidate_only or
not_needed; no approval or recovery is claimed. The second df
measurement is a baseline, not an actual cleanup postcondition.
A measured low free-space value can be valid evidence despite df
verification returning 7 for unmet required minimum.

## Lab gates

| Gate | Expected result |
| --- | --- |
| S01 | Disposable ext4/XFS Debian 12 VM, console and snapshot; approved target |
| S02 | Pinned SSH: correct key works; wrong key fails even if ordinarily trusted |
| S03 | Workspace root-owned 0700, marker/lock valid; no external cleanup rules |
| S04 | Producer API exercised with real cooperating applications; no leaked handles |
| S05 | Exact check-only sudo rule, wrong account/argument/environment denied |
| S06 | Helper digest/version mismatch rejected |
| S07 | Active work, recent discard, old discard counted correctly |
| S08 | Busy lock, links, unsafe modes, wrong mount and foreign entries block |
| S09 | Above trigger skips sudo; stricter target/controller thresholds respected |
| S10 | Revoked policy, changed inventory, missing baseline fail without further dispatch |
| S11 | Actual privileged apply integration: NOT IMPLEMENTED |
| S12 | Native cleanup, independent postcondition, unchanged unrelated files: NOT RUN |
| S13 | Repeat applicable gates on Debian 13: NOT RUN |

CI tests use temporary fixture files, local bundle creation and mocked
transport. No native SSH or sudo acceptance is claimed. Existing
APT apply and lab gates also remain open. No scheduler or monitoring
decision engine is added.
