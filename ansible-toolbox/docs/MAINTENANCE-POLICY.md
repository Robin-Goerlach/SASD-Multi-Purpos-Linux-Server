# Maintenance policy — schema 2 (0.31.2), local eligibility

The policy is an administrator-maintained allowlist, not a monitoring
decision engine. Default deny. No maintenance execution, approval token,
policy writer, sudo configuration or target changes are implemented.

    playbookctl policy-validate --source-root .
    playbookctl policy-check maintain/filesystem/apt-cache-cleanup lab01 \
        -i /absolute/private/hosts.yml --source-root . --format json

Both commands are local. Only the second resolves an exact active
inventory host in sasd_targets. No DNS, SSH, executable or target
precondition check. The fixed path is
/etc/sasd-ansible/maintenance-policy.json on the controller. No CLI,
environment, home-directory or profile override. A missing, unreadable,
malformed or unsafe file fails closed. The reader opens all path components
with nofollow directory FDs, requires root ownership and no group/world
write permission for every directory, and a single-link root-owned regular
file with mode 0600, 0640 or 0644. The 256 KiB/256 grant limits and read
consistency checks are enforced. The trusted kernel, root, mounts, installed
code and administrator-controlled filesystem/ACLs remain part of the trust
boundary. This is not a security sandbox.

The example file is an EMPTY policy (no grants); it is deliberately not
installed by the Python package. An administrator may later create the
fixed directory and install a reviewed policy at the local controller
console. Do not overwrite an existing policy. Prefer 0640 with an
administrator-selected dedicated read-only group; do not make that group
a writer. A root-owned 0644 file is readable by other local users, so
do not put secrets in policy. Maintain grants and review evidence outside
Git. Do not grant the monitoring account write access to the policy,
its ancestor directories, installed code or target privilege helpers.

## Grant schema

Example structure only, with documentation IP, illustrative thresholds,
UID and dates; not a deployable grant. Replace the digest with the exact
SHA-256 from playbookctl show after reviewing the actual file. Verify
the target account and host key independently at the target console.

    {
      "schema_version": 2,
      "grants": [{
        "host": "lab01",
        "address": "192.0.2.10",
        "ssh_user": "ops",
        "ssh_port": 22,
        "ssh_host_ed25519": "<canonical 68-character public key blob>",
        "controller_uid": 1001,
        "playbook_id": "maintain/filesystem/apt-cache-cleanup",
        "playbook_sha256": "<64 lowercase hexadecimal digits>",
        "approval_ref": "LAB-001",
        "not_before_utc": "2026-12-10T00:00:00Z",
        "expires_at_utc": "2026-12-11T00:00:00Z",
        "constraints": {
          "mount": "/",
          "trigger_max_available_bytes": 1073741824,
          "required_min_available_bytes": 2147483648
        }
      }]
    }

Supported eligibility records in this release: APT download-cache
cleanup and dedicated SASD scratch cleanup only. Both still have
execution_enabled false. The root filesystem is the only supported
constraint scope. The trigger is inclusive; the postcondition is at
least the explicitly required available bytes, strictly greater than
the trigger. These are future execution conditions, not measurements
taken by policy-check. Later prechecks must establish that the actual
cleanup affects that exact filesystem. No general /tmp cleanup, no
arbitrary service, arbitrary command, wildcard, root SSH or broad
privilege grant. The controller UID is its real effective numeric UID,
not a supplied username/environment variable. UID 0 is not eligible.
UID reuse and account lifecycle require manual grant review.

All fields are mandatory; extra fields, duplicate JSON keys,
duplicate host/operation/UID records or approval references, unknown
operation, changed digest, malformed timestamp, invalid thresholds or
noncanonical/non-unicast/special target address invalidate the policy.
Some classes of special addresses are explicitly rejected (loopback,
unspecified, multicast, link-local, IPv4 limited broadcast); the
administrator must verify actual routing and target identity. DNS
aliases are not supported for maintenance eligibility. Validity is
[start, end) using controller UTC, maximum 30 days; expiration
does not remove a record. The administrator must maintain accurate
controller time. A stale record invalidates the entire policy.
No automatic renewal or policy changes. This is a conservative
initial design, subject to lab review.

## Result contract and security boundary

policy-validate: exit 0/status ok means structurally valid policy and
catalog binding. Counts include all grants and currently time-active
grants, not permission to run on any host.

policy-check: exit 0/status planned/data.policy_matched true means
local matching grant only. Also returns policy digest, matching
approval reference, expiry and typed constraints. A mismatch produces
status denied/exit 3 with a generic reason. Invalid policy or inventory
returns error/3; missing/unreadable file error/5. Every result remains
execution_enabled false, approval_granted false, target_contacted false,
changed false and dispatch_attempted false at envelope level where
applicable. On a matching grant privileges_verified and
preconditions_verified are false; verification_passed is null.
No reusable approval token or signed authorization is issued.
A policy match never enables either existing maintenance YAML.

This check cannot prevent an account from invoking Ansible or SSH
directly with its existing rights; it is not the final enforcement
boundary. Target-side least privilege must be enforced independently.
Do not add unrestricted sudo, grant shell/Python/module execution as
root, or treat Ansible become as a constrained command allowlist.
The original maintenance playbooks contained become tasks. In 0.31 the APT
apply path is disabled; the scratch candidate still contains become tasks.
Their direct native use is not authorized by this policy. Before
enabling the first apply operation, replace or isolate that path
using a narrowly scoped, administrator-installed target helper with
fixed behavior, trusted configuration, independent preconditions,
safe execution and local enforcement. No privileged helper or sudoers
rule is installed or provided by this release.

Future runner must re-read policy and current target identity before
dispatch, check the exact authorized bytes, enforce a trusted host-key
binding (beyond the current literal address/account/port), prevent
concurrent unsafe maintenance, independently measure pre/postconditions
and distinguish no effect, partial completion and unknown outcome.
A local check is not a durable authorization or guarantee against
policy, clock, account or target changes after checking. Any real apply
will require separate explicit invocation and laboratory acceptance.

0.31 adds a separately confirmed read-only APT precheck after the local policy match. The APT YAML digest changed; administrators must not automatically renew old grants. See APT-CACHE-MAINTENANCE.md.

0.31.2 requires schema 2 with an independently verified Ed25519 host public key per grant. Schema 1 is rejected; no automatic migration. See [MAINTENANCE-SSH-TRUST.md](MAINTENANCE-SSH-TRUST.md). The precheck now pins SSH to the policy key and revalidates the policy immediately before dispatch. No privileged execution is enabled.

0.32.0 disables the remaining legacy scratch apply path and changes its YAML digest. Existing scratch grants must be reviewed, not automatically renewed. The internal scratch target policy is separate; no privileged scratch command is exposed. See SCRATCH-MAINTENANCE.md.

0.33.0 extends schema 2 to the registered `maintain/services/failed-service-recovery` candidate with the exact constraint object `{"unit":"sasd-recovery-lab.service","action":"start-failed"}` (illustration only). The original storage thresholds remain unchanged for H05/H06. Only one unit per host/operation/controller grant; the exact supported list and read-only precheck are described in [SERVICE-RECOVERY.md](SERVICE-RECOVERY.md). No privileged execution or approval token is enabled.
