# Maintenance SSH trust — 0.31.2

The existing policy-gated unprivileged APT precheck now uses an exact
administrator-provisioned Ed25519 host public key on every SSH connection.
This is not a new SSH user authentication mechanism and does not provide
a privileged dispatch or an apply command. The standalone root check
remains console-only by procedure, not remotely exposed.

## Policy schema migration

The controller maintenance policy advances from schema_version 1 to 2.
Every grant must contain ssh_host_ed25519, the canonical 68-character
base64 blob of a plain OpenSSH Ed25519 host public key, not a fingerprint,
private key, certificate, whole known_hosts line or user authentication
key. The empty shipped policy is now schema 2. Old schema 1 policies,
even if empty, fail closed. There is no automatic conversion or key
discovery. The separate target helper policy remains schema 1.
No existing deployed policy is modified by this release.

On the confirmed disposable target console, inspect the public file and
fingerprint of the actual Ed25519 host key configured for its sshd:

    ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
    cat /etc/ssh/ssh_host_ed25519_key.pub

Confirm the actual SSH daemon key, port and host identity independently.
A public key line has three fields: algorithm, base64 blob and optional
comment. Only the second field goes in ssh_host_ed25519. The controller
administrator reviews the new policy and installs it at the existing
fixed root-owned path. Compare the SHA256 fingerprint in policy-check
with the console fingerprint. Never trust a key merely obtained by
ssh-keyscan or an unverified connection. If the key changes, reapprove
the policy after independent console verification. No automatic rotation.
Keep policies outside Git. Only plain Ed25519 host keys are accepted in
this version; other host-key algorithms and host certificates are not
supported for maintenance. No change to ordinary diagnostic SSH trust.

## Connection behavior

After policy-check matches, precheck validates the pin, reads the
root-owned policy again and rejects changed or expired eligibility before
dispatch. This is a point-in-time check, not an atomic revocation lease.
The selected literal IP/port/account and pin are passed to the fixed
Ansible ad-hoc invocation. A private temporary workspace under /tmp
contains a 0600 known_hosts file with exactly one alias and public key.
All native SSH connections for that invocation use the same fixed trust
configuration: StrictHostKeyChecking=yes, HostKeyAlias=sasd-maintenance-target,
HostKeyAlgorithms=ssh-ed25519, UserKnownHostsFile set to the private file,
GlobalKnownHostsFile=/dev/null, VerifyHostKeyDNS=no, CheckHostIP=no,
KnownHostsCommand=none, UpdateHostKeys=no, no proxy or connection reuse.
The alias is independent of port because this isolated file contains only
the single exact pinned key, with the destination fixed in inventory.
No inherited ordinary known_hosts trust is accepted in this mode.
The administrator must explicitly revoke a compromised key in the policy;
normal global known_hosts revocations are not imported. Existing strict
non-root key-based SSH login, no interactive passwords and no forwarding
remain. Trusted installed OpenSSH, Ansible, controller runtime, account
and filesystem are prerequisites; this is not a sandbox against a
compromised controller user. Target privilege enforcement is separate.
The private workspace is removed on normal completion.

The policy-check result exposes the public key fingerprint only,
host_key_verified=false. A successfully parsed remote precheck
observation from the pinned connection sets host_key_verified=true.
This means the configured SSH transport accepted the exact policy key
and the probe returned structured evidence; it does not prove host
integrity, authorization to mutate or correctness of evidence from
a compromised target. On failed/absent evidence do not infer successful
host verification. No key material or native SSH error text is emitted.
All existing execution_enabled, approval_granted and verification_passed
semantics remain unchanged. No maintenance run or privileged helper call.

## Acceptance

Unit tests validate canonical SSH wire encoding, isolated private trust
file, mandatory pin, policy schema, stale policy rejection, and mocked
unreachable results. Native local tests use ssh-keygen and ssh -G to
check the fingerprint and effective SSH configuration without connecting.
Before apply, use a separately authorized disposable Debian VM and
observe correct key success, incorrect key rejection even when the ordinary
known_hosts file trusts it, missing/changed key refusal, wrong port and
account rejection, rotation only after review, and no fallback to other
algorithms. No actual SSH handshake acceptance is claimed by ssh -G.
Verify effective Ansible SSH settings on the supported controller version.
Also review target caller identity, exact target helper binary/config,
local serialization, APT configuration and lock handling before apply.

Reference: https://manpages.debian.org/bookworm/openssh-client/ssh_config.5.en.html
