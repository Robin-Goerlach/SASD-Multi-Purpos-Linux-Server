# Common result contract — schema 1, toolbox 0.27+

Scope: the 201 single-host diagnostic/verification commands using run_cli.
Inventory CRUD/export, local backup evidence helper, catalog and future
playbook results have distinct contracts. See schemas/single-host-v1.schema.json
for the common envelope, not every operation-specific field. The schema
is a documentation artifact, not a new runtime dependency or an automatic
validation guarantee. Older pre-0.27 results lack the execution-mode fields.

| Field | Meaning |
| --- | --- |
| schema_version | 1 |
| tool_id / host | exact registered operation and requested inventory host |
| request_id | generated controller UUID per invocation |
| started_at_utc / finished_at_utc | controller wall-clock UTC timestamps |
| elapsed_ms | total CLI elapsed monotonic time |
| duration_ms / backend_rc | optional backend duration and native backend code |
| execution_mode | execute or preview |
| probe_invoked | probe function entered, not proof a remote command actually ran |
| changed | false for read-only intent, not absence of normal side effects |
| status / exit_code | outcome and process code |
| data | operation-specific evidence; empty on caught parsing errors |
| inventory / note / error | optional location, interpretation or failure details |

0: completed observation (status ok) or valid local preview (status planned).
2: syntax error before envelope, argparse stderr. 3: invalid inventory,
target or operation parameter. 4: connection/probe failure. 5: prerequisite
unavailable, unsupported operation or local I/O error. 6: deadline/timeout.
7: execution, parsing, output limit or verification failure. Native
codes remain separate. Unexpected interpreter/runtime errors or interruption
can produce no envelope; callers must fail closed on missing/invalid output.
Do not infer a healthy host from a diagnostic exit code.

## Local dry-run

    diskctl usage -g lab01 --dry-run --format json
    verifyctl https -g lab01 --port 443 --name lab.example --path /health --expect-status 200 --dry-run

Every registered diagnostic/verification CLI accepts --dry-run after
the command. Scope flags still work before/after command. Preview validates
the locally selected inventory and exact active non-root target, declared
parameters, timeout and static operation-specific restrictions. It does
not call the probe, execute a program, perform DNS lookup, connect, check
target prerequisites, detect a package provider or inspect a certificate.
It does not print an executable shell command or claim that a real
operation would succeed. Runtime checks remain authoritative; provider-
specific constraints (e.g. APT architecture suffixes) can only be fully
established during execution. Local preview cannot eliminate inventory
or target changes between preview and execution. Inventory's existing
mutation-specific approval semantics are unchanged.

Example successful preview:

    {"execution_mode":"preview","probe_invoked":false,"status":"planned","exit_code":0,
     "changed":false,"data":{"local_validation_passed":true,
     "verification_passed":null,"target_readiness":"not_checked","timeout_seconds":30}}

This is an excerpt, not a full result envelope. A preview is NEVER
verification evidence. A caller must require mode execute, status ok,
process and envelope exit code 0, and matching host/tool identity for
a completed observation. For verifyctl also require explicit
data.verification_passed true; for other operation families inspect
their documented meaning. Never execute arbitrary argv extracted from
a result or catalog. Keep results private; native logs and device names
can be confidential. No persistent report store is supplied by the CLI.
