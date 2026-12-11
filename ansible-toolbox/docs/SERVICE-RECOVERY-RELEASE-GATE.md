# H14 endpoint evidence and release boundary (0.33.7)

Implementation snapshot, not lab acceptance or authorization. Native
start is still unavailable. This closes the current H14 development
increment and freezes H14 for actual lab work while other read-only
maintenance development can proceed independently.

## Fixed endpoint evidence

An HTTP 200 on 127.0.0.1:18080/healthz alone is insufficient to identify
the process providing the response. The internal Linux-only adapter
service_endpoint.py adds selected listener evidence. It does not accept a
caller-provided port, PID or path through any public operation.

Before a future start, the internal preflight requires no observed TCP
listener on port 18080 in the reader's network namespace. A successful
observation is not a port reservation.

For every future ownership-bracketed HTTP observation:

1. Read fresh exact systemd service state and stable invocation identity.
2. Require the systemd MainPID's network namespace to match the reader.
3. Read its /proc/PID/stat starttime (field 22), not just its numeric PID.
4. Parse bounded /proc/self/net/tcp and tcp6. Require exactly one observed
   TCP LISTEN row on the fixed port and an exact IPv4 loopback address.
   Wildcard, other address, IPv6 or duplicate listeners deny the check.
5. Require a matching socket inode in /proc/PID/fd; recheck namespace and
   process starttime.
6. Perform the existing fixed HTTP GET with a bounded timeout.
7. Repeat manager and listener observations. Require matching invocation,
   PID, starttime, namespace and listener inode. Validate the existing
   HTTP result schema. Return status evidence only, not process/socket IDs.

Limits: little-endian Linux initially, 512 KiB and 4096 rows per table,
256 descriptors in the main process, at most 30 seconds supplied to the
internal endpoint observation, each native operation bounded by remaining
budget. Missing tcp6, unsupported formatting, access errors, races,
excessive data or time exhaustion fail closed. Proc I/O is not hard
preempted; an outer execution deadline remains a release gate.

This establishes that the expected main process held the sole observed
listener inode at the sampled times in the same network namespace.
It does NOT prove exclusive FD ownership, that this exact process
handled the HTTP request, that a socket was not handed to another process,
or uninterrupted identity between samples. No systemwide process scan,
connection tracing, arbitrary endpoint or automatic socket manipulation.
Namespace changes, hidden proc data, a compromised kernel/root,
intervening events and redirection remain limitations. The adapter is
internal and not yet wired into native apply or included in the deployed
check-only bundle. Controller postcheck semantics are unchanged.

References:
- https://docs.kernel.org/5.19/networking/proc_net_tcp.html
- https://man7.org/linux/man-pages/man5/proc_pid_fd.5.html
- https://manpages.debian.org/bookworm/manpages/proc.5.en.html

## Explicit native start gate

service_lab_gate.py exposes an internal deny-only status and requires a
reviewed replacement of the gate before a native start is released.
Both the existing service_apply.APPLY_ENABLED flag and the new gate
deny execution; simply toggling either or both flags does not authorize
a start. No user input, environment variable, policy grant, CLI argument
or externally supplied report can override it.

The following eight gates remain open, not satisfied by mock tests:

| Gate | Required evidence |
| --- | --- |
| Native Bookworm acceptance | actual SSH pin, delegated sudo and systemd/property checks in a disposable VM |
| Effective manager profile | accepted native property values, exact fixture, no unexpected hooks or overrides |
| Transitive transaction review | real dependency/ordering/conflict graph and explicitly reviewed side effects |
| Incident and intent review | administrator confirms no deliberate shutdown or unresolved incident, reviews cause |
| Trusted privileged packaging | immutable reviewed artifact, exact privilege boundary, policy and target identity |
| Outer execution deadline | bounded full native operation, fail-closed persistence after timeout |
| Endpoint observation | real proc socket ownership evidence, wrong listener and instance replacement tests |
| Concurrent actor/crash acceptance | native concurrency, interrupted operation, durable ledger and power-loss tests |

CI and positive read-only observations are not substitutes. Do not edit
the flags or implement a generic sudo command to bypass acceptance.

## Bookworm lab evidence sheet

Use the disposable snapshot-capable lab described in SERVICE-RECOVERY-LAB.md.
Record VM identifier, OS/kernel/systemd/Python versions, reviewed commit and
helper digest, private policy references and test case outcomes. No secrets
or raw proc/socket identifiers in public Git. Preserve evidence and the
ledger hash; never reset an active ledger to repeat an attempt.

Test the existing read-only workflows and actual effective manager graph;
compare native values with the selected strict profiles. Independently
check endpoint absence on failed fixture, positive listener-to-main-PID
match after manual start, wrong process bound to the port, wildcard and
IPv6 listener, namespace mismatch, failed HTTP, and instance replacement.
Use only the isolated fixture; no production service manipulation.
Use mock tests for the still disabled native attempt path. Record pass,
fail, not-tested and evidence references separately; never mark an
untested gate passed.

Future work: after the actual lab evidence exists, design and review
the narrow privileged bundle and bind the final verified result to the
same protected attempt. This work was not performed on a live VM.

## Next independent development

H14 remains implemented-unverified, with no production apply route.
The next development increment may begin H15 (deleted but still open
log files) as read-only observation and a reviewed recovery candidate.
Do not infer H14 release or deploy permission from progress on H15.

## Common service-operation boundary (0.36.3)

Before any future native H14 dispatch, replace the legacy-only attempt entry with the common H14/activation boundary. It shares the existing flock, requires current administrative hold and a matching H14 grant, and denies any nonempty legacy history. See [SERVICE-OPERATION-BOUNDARY.md](SERVICE-OPERATION-BOUNDARY.md). Existing check-only and synthetic legacy rehearsal remain unchanged and do not enforce the new persisted reservation. No native release.
