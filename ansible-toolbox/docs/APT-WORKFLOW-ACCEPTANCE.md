# APT workflow and laboratory handoff — 0.31.5

The new combined readiness command is the controller-side integration
of the existing check-only components. There is still no production or
lab remote apply endpoint. The actual archive removal algorithm is
tested on disposable fixture files, not a native privileged APT cache.
The separately installed helper remains version 0.31.3 and is unchanged.

From ansible-toolbox/ on an authorized disposable lab controller:

    playbookctl maintenance-check maintain/filesystem/apt-cache-cleanup lab01 \
        -i /absolute/private/hosts.yml --source-root . \
        --confirm-maintenance-check --format json

Requires reviewed checkout, matching root-owned controller policy schema
2, exact active host in sasd_targets, correct pinned SSH key, matching
target policy and separately accepted exact check-only sudo rule.
This is not routine polling: privileged checks temporarily hold native
package-manager locks. No installation, privilege grant or deletion.

The controller re-resolves the exact inventory target and revalidates
the unchanged policy before every probe and after the last successful
observation. It uses a shared monotonic controller budget (default 120
seconds, 1..120). Native subprocess and remote termination caveats
remain; rounding individual subprocess limits can exceed the nominal
budget slightly. Stages are ordered and never retried. A failed stage
halts the chain. An unprivileged not_needed observation skips further
checks. Otherwise the privileged check obtains historical evidence
of policy, account, installed helper version and native locks. The
independent pinned df observation then measures current root available
bytes against the combined policy. For this baseline a measured value
below the minimum is normal evidence, not a transport failure.
If the independent observation is above the effective trigger, no
cleanup is needed; if observations disagree about the need for cleanup,
block rather than dispatch. No observation proves a future state.

The status planned / exit 0 / decision candidate_only means only
readiness evidence. not_needed is also exit 0; blocked/denied/error
are nonzero. Results include per-stage evidence, effective constraints
if established, mutation_attempted=false, apply_enabled=false,
approval_granted=false and verification_passed=null. The independent
baseline retains its own measured condition; it is not proof of
recovery. No persistent authorization or lock reservation is issued.
A controller-side attempt flag is not proof of actual SSH contact.

## Future completion contract

apt_workflow.completion validates the cleanup report (counts, tri-state
changed, before/after available bytes and consistent status) together
with independent pinned measurement evidence. If apply was dispatched
but the cleanup report is missing, represent it as None, not a synthetic
no-change report. An observed sufficient filesystem condition cannot
upgrade an unknown cleanup to completed. The contract distinguishes
blocked, not_needed, no_improvement, insufficient_improvement,
condition_verified and unknown. Independent condition_met and verified
operation outcome are separate. No proof of causality is asserted.
The completion function is an internal integration primitive; no remote
mutation calls it in this release. The old check-only helper does not
import the cleanup module. APPLY_ENABLED remains false.

## H05 acceptance matrix for Codex/operator

Record exact commit, controller/target versions, model/filesystem,
reviewed helper SHA-256, policy hashes, approved lab scope, expected and
observed outcome, exit status, request ID, and pass/fail/not-run.
Keep evidence and host details outside Git. No automatic release.

| Gate | Test | Expected evidence |
| --- | --- | --- |
| A01 | Debian 12 disposable VM, ext4 or XFS, console and snapshot | documented independent lab identity |
| A02 | controller install and policy, independent target key | schema 2 valid, wrong/missing/changed key fails |
| A03 | target helper and exact sudo rule | approved account succeeds, wrong account or argument fails; no broader privileges |
| A04 | expired grant, changed policy/inventory | stops before next observation |
| A05 | separate cache/bind mount, symlink, unsafe entry | blocked; no deletion |
| A06 | real APT/dpkg lock contention and nonempty partial | blocked; lock files preserved |
| A07 | enough space, below/equal trigger, different policy limits | correct readiness and effective bounds |
| A08 | pinned df unavailable or malformed | no readiness success |
| A09 | sufficient root condition without mutation | baseline evidence only; no recovery claim |
| A10 | real fixture cleanup and completion contract | stop at goal; preserve lock/partial; unknown remains unknown |
| A11 | reviewed actual apply integration | NOT IMPLEMENTED in 0.31.5; separate code/review gate |
| A12 | native successful/partial/failed cleanup and independent postcheck | NOT RUN; requires A11 and explicit lab approval |
| A13 | compare installed package state, logs and unrelated data | NOT RUN for native apply |
| A14 | repeat applicable gates on Debian 13 | NOT RUN |

CI fixture tests do not satisfy actual SSH, sudo, mount or native
package-manager gates. Do not fill the physical root disk or change
network/firewall settings to simulate an incident. Use disposable
VM disk/snapshot, suitably scoped cache fixtures and approved thresholds.
The exact actual apply request/privilege boundary still needs review
and implementation; do not enable by editing a release gate. Never
grant unrestricted sudo or general Python execution. No production
deployment or automated retry.

H06 scratch development may proceed in parallel using the established
readiness/result patterns. H05 remains implementation candidate until
A01–A14 applicable gates are reviewed and passed.
