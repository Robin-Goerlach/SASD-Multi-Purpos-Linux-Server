# Phase A: service evidence and independent verification (H12/H13)

Development 0.31.3 — implementation, not target acceptance.

Use the matching installed toolbox and a trusted checkout on an explicitly
authorized disposable lab host. Example names and ports are placeholders.
Each command is independent. No auto-dispatch, retry, root-cause algorithm,
service start/restart/stop, reset-failed, daemon-reload or privilege change.

## H12 — identify the failed unit and its context

    playbookctl run diagnose/services/failed-units lab01 -g --source-root . --confirm-diagnostic --format json
    svcctl status -g lab01 --unit example.service --format json
    svcctl dependencies -g lab01 --unit example.service --format json
    svcctl resources -g lab01 --unit example.service --format json
    svcctl restart-count -g lab01 --unit example.service --format json

The first playbook keeps the existing required failed-unit listing and adds
an optional fixed systemctl list-jobs observation. An empty listing does not
prove all expected units are active; jobs are transient and may be absent
by the time of the query. A waiting job is not proof of deadlock. Missing
systemd or a required query failure fails; failed optional query is partial.
There is no cancel or reset operation.

The exact service status command adds raw manager properties:

| Property | Meaning |
| --- | --- |
| Requires | Strong activation relationship, not a health proof |
| Wants | Weaker activation relationship |
| Requisite | Requires pre-existing activation; does not itself start the other unit |
| BindsTo | Stronger lifecycle coupling, especially with After |
| After / Before | Ordering, not requirement or proof of readiness |
| PartOf | Propagation of stop/restart from the named units |
| Conflicts | Negative relationship; may be intentional |
| ConditionResult / AssertResult | Manager-reported last condition/assertion result; not a new test |

Inspect selected related services individually with the existing exact
unit validation. Do not equate ordering with dependency, infer causation
from a relationship alone or assume that a disabled or inactive oneshot
is broken. Unknown and empty properties remain distinct; results may be
stale, change during observation, or omit dynamically loaded units. No
automated recursive collection, graph or recovery decision. The existing
pure relationship-analysis core is not connected to a new runtime here.
No unit file contents, environment, ExecStart or credentials requested.
Unit names and outputs are private. Requires Linux systemd, existing read
permissions, GNU timeout and the existing target Python/Ansible setup.
20-second per-query timeout; overall controller limit still applies.

## H13 — distinguish state, liveness and function

    verifyctl service -g lab01 --unit example.service --format json
    verifyctl tcp -g lab01 --port 8080 --format json
    verifyctl http -g lab01 --port 8080 --path /health --expect-status 200 --format json

Select only a previously authorized read-only endpoint and the relevant
expectation. A loaded and active service does not establish a listener,
protocol response or business function. A successful TCP handshake is not
HTTP success. HTTP status alone is not body/content or transaction health.
Use existing HTTPS (chain/name), DNS (exact answer set), database (native
readiness, not authenticated SQL), filesystem or certificate checks where
appropriate. The controller checks TCP/HTTP/HTTPS; service and DNS use
target-side observations. Do not silently substitute one perspective for
another. Require exit 0 AND explicit data.verification_passed=true for the
specific condition. False means observed mismatch; null/absent means not
established. Never convert either into success or treat all checks as an
automatic policy decision. Ordinary requests may create logs/cache effects.

## Lab acceptance (not executed yet)

| Scenario | Expected observation |
| --- | --- |
| Failed unit with waiting start job | Separate unit and job evidence; no cause inference |
| Wants versus Requires versus After | Preserve distinct raw relationship fields |
| Missing property, unmet condition, inactive oneshot | No guessed value or automatic start |
| Missing manager or denied required query | Failure, not empty healthy report |
| Optional jobs query fails or times out | Partial, no complete-diagnosis claim |
| Active service, HTTP mismatch | State success and independent protocol failure |
| Wrong target or modified playbook | Existing runner refuses or fails closed |
| Check mode | No managed-state mutation |

Repeat on disposable Debian 12/13, then Rocky and openSUSE. Native CI
fixtures are not real SSH or service failure/recovery acceptance.
No H12/H13 package is formally accepted. Next implementation candidate
is narrowly scoped Debian APT cache maintenance, with its own gates.
