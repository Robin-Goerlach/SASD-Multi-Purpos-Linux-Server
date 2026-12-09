# Shared execution hardening — 0.26.0

This release does not add remote operations. The 201 existing diagnostic and
verification interfaces continue to use the single-target core.

## Controller guarantees and limitations

- Capture stdout/stderr through nonblocking pipes under one monotonic deadline.
  Maximum 1 MiB per stream; no unbounded temporary capture file. Exceeding
  either limit fails with 7 and withholds partial captured output. Controller
  timeout is 6. Kill the original local process group on error, including if
  a descendant retains a pipe after the leader exits. Reap with a bounded
  grace period. Uninterruptible tasks or descendants escaping the process
  group are not guaranteed terminated; remote termination is not guaranteed.
- The Ansible result callback writes an exclusive, private 0600 file, maximum
  1 MiB encoded JSON. no_log/censored results cannot be successful diagnostic
  evidence. Native failure messages are replaced with a generic explanation.
  Ordinary native stdout/stderr can still contain private operational data.
- The temporary one-host inventory and config use mode 0600; Ansible local
  temporary path is inside the private workspace. SSH adds one connection
  attempt, no requested TTY and no X11 forwarding to the existing strict
  host-key/noninteractive/direct connection settings. The controller's
  binaries, PATH, HOME, SSH keys, agent and trusted filesystem remain part
  of the trust boundary.
- A successful command callback must have native rc 0; ping must return pong;
  setup must supply a facts dictionary. Contradictory status flags fail.
- Common remote CLI results add request_id (UUID), started_at_utc,
  finished_at_utc and elapsed_ms (controller elapsed monotonic time).
  Existing backend duration_ms remains optional. Parser failures clear
  partial data; serialization failure produces a safe JSON failure.
  Syntax errors before execution still use argparse exit 2. Successful
  diagnostic evidence is not a general health verdict.
- Mount queries request only TARGET,FSTYPE,VFS-OPTIONS. Source and
  filesystem-specific options omitted before transfer; normalized options
  means per-mount VFS flags, not the complete former options field.
  A mount without ro may still have a read-only superblock. This is an
  intentional pre-1.0 schema change. Other probes and logs are not universally
  redacted. Keep results private.

## Remaining release gates

Local capture bounds do not cap Ansible's internal module output or target
memory, temporary files, native logging, remote command output, or internal
child capture in specialized target helpers. End-to-end bounds need separate
review and tests. No blanket privilege grants. No new remote dry-run mode:
a preview must validate operation-specific parameters without contacting the
target, and must never be treated as verified success. Design and test that
contract before adding it. Existing local inventory preview/apply contracts
are unchanged. Maintenance playbooks need independent approval, prechecks,
check-mode review and postchecks.

CI uses local fixtures for dual-stream bounds, timeouts, lingering descendants,
private files, censored callbacks, contradictory results and malformed
output. Physical SSH and distribution acceptance remain outstanding.
No production deployment or readiness claim.
