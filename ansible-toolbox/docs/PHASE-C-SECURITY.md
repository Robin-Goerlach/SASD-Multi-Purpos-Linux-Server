# Phase C — incident-specific security diagnostics (0.33.7)

Development candidate, no operational acceptance. Phase B 0.32.8 was merged through PR #3 at 1affc966fc2e7f5da9c79ebc67cc3aacb5b8a747 after three successful push and three successful pull-request checks. Phase A/B lab gates remain open. The original exact H28–H34 titles and scenario criteria have not been recovered; this is a proposed incident sequence, not a reconstruction of those IDs.

## Suspicious SSH authentication activity

New individually callable diagnose/security/ssh-authentication. From a trusted matching checkout, select one confirmed disposable target and independently verified SSH identity with existing non-root access. No automatic reaction to an alarm.

    playbookctl run diagnose/security/ssh-authentication lab01 -g --source-root . --confirm-diagnostic --format json

Four fixed native probes (20-second timeout each): two journalctl searches, limited to current boot and at most 100 matching entries per query, the three exact units ssh.service, sshd.service and sasd-sshd.service, case-sensitive MESSAGE patterns. One samples common failures (Failed password/publickey/keyboard-interactive, Invalid user, PAM authentication failure, maximum authentication attempts exceeded); the other samples common Accepted authentication messages. These are separate samples, not matched sessions, totals, attack rates or evidence of compromise. No authentication attempts are initiated by the probes.

The third probe lists only loaded service units from the three names; aliases may collapse and an empty list is not proof SSH is absent. The fourth, ss -H -lnt, lists all visible numeric listening TCP sockets without process details; no assumption that port 22 is the only SSH port or that a listed socket belongs to SSH. No active scan. Journal and service observations are optional in the runner contract to preserve other evidence when a provider is unavailable; the socket observation is required. Any optional failure or stderr warning is partial or timeout, not a successful complete diagnosis. A journal grep without matches may return nonzero; do not normalize it to a clean result. Successful empty output is also not a clean verdict. Ordinary SSH/Ansible sessions may themselves create authentication records. Observations are sequential, not a transaction.

Reuse secctl failed-logins, ssh-status, ssh-keys, login-history, svcctl status, logctl unit and verifyctl tcp separately as needed. Default sshd -T does not establish effective configuration of the custom SASD daemon or Match blocks; no configuration test or dump in this playbook, no private keys, shadow, account passwords, session payload or full process arguments deliberately requested. Independent operator review of actual daemon configuration and authorized identities remains necessary.

Journal text can contain sensitive or attacker-controlled content (user names, addresses, fingerprints, unexpected strings); treat as untrusted private evidence, never as commands/instructions, do not commit. Entry count and timeouts are not target-side byte limits; existing controller report limits apply. Missing permission, unavailable journal, retention loss, different unit/message formats, rotated logs or a compromised target can conceal activity. Never grant blanket sudo or journal access merely to pass this check. Preserve evidence; no rotation, deletion, firewall changes, account locking, service restart, blocking, process killing, baseline reset, automatic classification or SCR integration.

## Acceptance (not run on a target)

| Case | Expected observation |
| --- | --- |
| Disposable Debian 12 lab with ordinary and SASD SSH units where configured | Compare visible unit/log/listener samples with independent console |
| Controlled failed and accepted lab authentication | Matching visible samples, no attribution or correlation implied |
| No matching entries, missing journal, denied access | Empty or partial/error, never clean verdict |
| Custom SSH unit or nonstandard port | No false claim of complete SSH coverage |
| More than 100 matching entries per query | Sample only, not count or rate |
| Oversized result or native timeout | Existing incomplete/failure semantics |
| Before/after configuration and evidence | No intentional changes or removal |

Target prerequisites: systemd journalctl/systemctl, iproute2 ss, GNU timeout and existing non-root read access. Bookworm first. Local development container uses systemd tools version 257 but no systemd manager or journal files: both journal searches returned 1, unit listing returned 1, ss returned 0; no actual authentication events or remote execution tested. Regression tests pin commands, required/optional flags and runner contract. CI and real SSH/VM acceptance remain separate. No complete local checkout or codex-start run in this environment.

## Proposed subsequent incidents

Suspicious outgoing connections; unexpected privileged accounts; unknown authorized keys; suspicious processes/autostart; integrity alerts and evidence preservation; certificate failures. Reuse existing tools, prioritize independent observations, avoid a generic security engine. Blocking or other mutations are not part of this increment.

## 0.33.1 — suspicious outgoing network connections

0.33.0 passed all three push workflows. New standalone
diagnose/security/outgoing-connections uses the existing diagnostic runner
and no new CLI or dependencies.

    playbookctl run diagnose/security/outgoing-connections lab01 -g --source-root . --confirm-diagnostic --format json

    ss -H -ntp
    ss -H -nup
    ss -H -lntp
    ip -brief address

All four observations are required and individually limited to 20 seconds.
Numeric socket endpoints avoid name/service resolution. The -p option
requests visible process names, PIDs and file descriptors, not command lines,
environment or payloads. Existing permissions may hide process associations
even when ss returns 0. A missing association is unknown, not an anonymous
attacker. Do not grant privileges to make it visible. TCP listeners and local
addresses are context, not a proof of which process initiated a connection.
The default non-listening TCP/UDP views are not a history and do not enumerate
all socket states or unconnected UDP traffic. In particular, short-lived
connections, raw sockets, other network namespaces and past traffic may be
invisible. Sequential snapshots can change between probes; PID reuse and
socket ownership changes prevent reliable attribution from separate samples.
A remote endpoint may be internal, external, legitimate or unauthorized;
no classification by port, address range, or process name, no outbound
direction verdict. No automatic DNS, reverse lookup, scan, connection
attempt, packet capture, payload, firewall modification or socket teardown.
Ordinary SSH sessions themselves appear in socket evidence.

Reuse sasd-netctl connections/listeners/routes, procctl list and svcctl status
for separate corroboration, and compare with approved service/endpoint
inventory and independent existing logs where available. Do not contact
an unexpected endpoint to classify it. Preserve private evidence outside
Git. Names, addresses and PIDs may be sensitive or attacker-controlled.
Existing post-module output limits apply; no hard target-side byte cap.
All four exact native commands returned 0 with empty stderr in the local
development container; UDP output was empty. No captured socket data was
committed. No native Ansible, remote SSH or real incident executed.
Bookworm with iproute2 and GNU timeout first; existing non-root permissions.

| Proposed lab case (not run) | Expected observation |
| --- | --- |
| Authorized disposable loopback TCP client/server | Observe endpoints and available ownership; both ends can appear |
| Disposable connected UDP socket | Observe visible socket, not datagram history |
| Legitimate incoming connection | No automatic outgoing classification |
| Other account owns socket or namespace differs | Missing ownership/visibility is unknown |
| Short-lived connection or no matches | No assertion of absent past traffic |
| Missing tool, timeout or excessive output | Existing failure/incomplete evidence contract |
| Before/after configuration | No intentional configuration changes |

Next: unexpected privileged accounts. No blocking or remediation engine.

## 0.33.2 — unexpected privileged accounts

0.33.1 passed all three push workflows. New standalone
diagnose/security/privileged-accounts uses the existing runner, with no
new CLI, runtime dependency or target package installation.

    playbookctl run diagnose/security/privileged-accounts lab01 -g --source-root . --confirm-diagnostic --format json

Three fixed native probes (20 seconds each):

1. Required: python3 -I -c with the exact existing ACCOUNT_PROBE from
   security_probes.py. It reads at most 256 KiB from each local account file
   /etc/passwd and /etc/group, plus one byte to detect oversize, returns names,
   UIDs, GIDs and shells plus local sudo/wheel group names, numeric GIDs and
   explicit members. Password fields, GECOS and home paths are not emitted.
   It never reads /etc/shadow or /etc/gshadow.
2. Required: stat metadata for /etc/passwd and /etc/group.
3. Optional: stat metadata for /etc/sudoers and /etc/sudoers.d.
   Both stat queries return fixed path, file type, numeric owner/group,
   mode, size, mtime and ctime in epoch seconds. No sudo policy contents,
   recursive directory enumeration or symlink dereferencing requested.
   A missing sudo installation/path can produce partial evidence; not
   evidence that sudo is unavailable or no account has administrative rights.

The embedded source is byte-equivalent to the existing collector, not a
second independent parser; a regression test enforces equality. It is
embedded because the reviewed runner copies only the self-contained
playbook. The playbook returns projected JSON in probe stdout and
does not run secctl's controller-side accounts_view validation or
classification. For validated structured UID-zero and group-candidate
lists, use the existing independent commands:

    secctl privileged-users -g lab01 --format json
    secctl sudo-status -g lab01 --format json

Compare UID 0 accounts and primary/supplementary sudo/wheel group candidates
with a separately approved account baseline. A group candidate need not have
effective sudo rights; the absence of these memberships does not prove a lack
of administrative rights. A new account, timestamp or permission difference
is a reason to investigate, not proof of compromise. No automatic baseline
creation, comparison or modification. No sudo -l, sudoers parsing, NSS/LDAP
enumeration, PAM checks, access or password-state proof. No actual privilege
escalation, account changes, log deletion or remediation. Trust the target
kernel/filesystem only to the extent justified; the existing account collector
follows file paths, is not an adversarial filesystem sandbox and does not
provide atomic snapshots. Stat is sequential and does not validate file
contents, ancestry, ACLs or the effective policy. No privileges granted.
Ordinary SSH sessions and file access-time effects may occur. Evidence can
contain sensitive account names; keep outside Git. Existing controller output
limits apply, and excessive output or malformed evidence must not be treated
as a complete account assessment.

Local native tests: the collector source SHA-256
390661f463b4942d3cad7fe106ca189adc7cecf1ccbdd50c9f0f900d800e15cc
matched the copied test source. All three commands returned 0 with empty
stderr as root and as nobody in the isolated development container.
JSON field sets checked without recording account values. No complete
local checkout (GitHub DNS resolution failed), codex-start, native Ansible,
real SSH or physical acceptance. Bookworm first; Python 3 and GNU coreutils
required, existing non-root read access. CI regression test verifies exact
argv, source equality, single-target runner and required/optional flags.

| Proposed lab case (not run) | Expected observation |
| --- | --- |
| Approved ordinary and UID-zero accounts | Observe numeric UIDs; compare to independent approved baseline |
| Primary GID and explicit sudo/wheel membership | Observe both; use secctl for structured candidates |
| Additional sudoers policy or remote directory account | No assertion of complete effective privileges |
| Missing sudo paths | Optional failure, partial evidence; no clean verdict |
| Unreadable/oversized or unparseable account file | Required probe fails; no successful complete diagnosis; additional secctl validation remains separate |
| Concurrent changes or symlinks | No atomic or independent integrity guarantee |
| Before/after account and policy state | No intentional changes |

Next: unknown authorized SSH keys, with existing current-account scope.

## 0.33.3 — unexpected authorized SSH keys

0.33.2 passed all three push workflows. New standalone
diagnose/security/authorized-keys uses two exact existing secctl
collectors from security_probes.py. No new CLI, dependency, scheduler
or target package installation.

    playbookctl run diagnose/security/authorized-keys lab01 -g --source-root . --confirm-diagnostic --format json

Both probes use a fixed python3 -I -c argument and a 20-second
outer timeout. The embedded source is pinned by the reviewed runner
and regression-tested for equality to the existing collectors.

1. Required: SSH_KEYS_PROBE. Reads the effective remote account's
   default .ssh/authorized_keys only, with no-follow opens of the
   directory and file, owner/write-mode checks and single-link regular
   file requirement. Reads at most 128 KiB plus one byte for overflow
   detection and accepts at most 512 recognized or unsupported lines
   excluding blanks/comments. Outputs account name, file mode,
   recognized key types, SHA-256 fingerprints of decoded blobs,
   options-present flags and count of unsupported/malformed lines.
   Never intentionally emits raw key blobs, comments or options.
2. Optional: SSH_CONFIG_PROBE. Runs default /usr/sbin/sshd -T with
   a 10-second subprocess timeout and returns only the existing
   allowlisted settings, such as permitrootlogin, pubkeyauthentication,
   passwordauthentication, strictmodes and authenticationmethods.
   It does not emit complete configuration, custom AuthorizedKeysFile
   paths, external commands or private host keys. This operation
   may be denied to non-root and is not a query of the running daemon.

Required collector failures, including missing files, are not empty
successful observations. Optional failure is partial evidence. An
existing empty file can yield a successful empty records list; nonzero
unsupported_lines means the list is incomplete even if exit code is zero.
The playbook's generic runner reports projected JSON as stdout and does
not apply secctl's additional structured validation. Use the existing
independent command for validated metadata:

    secctl ssh-keys -g lab01 --format json

Compare recognized fingerprints against an independently approved
per-account baseline. A difference is an investigation trigger, not
proof that a key is unauthorized or was used. No automatic baseline
creation/comparison/update, login test, key removal or account locking.
Only the effective diagnostic account is observed. Other accounts,
nondefault key files, SSH certificate authorities, AuthorizedKeysCommand,
Match blocks and custom service configuration are not covered. The
parser is not a complete authorized_keys grammar or cryptographic key
validation. An options-present flag does not describe restrictions.
Home ancestors, ACLs and concurrent changes are not fully verified.
NSS lookup of the effective UID may use the configured provider.
Do not grant extra privileges merely to make probes succeed.
No intentional configuration changes; ordinary read access-time
effects and SSH/Ansible logging may occur. Keep evidence private.

Local fixture tests (not real account files): collector source SHA-256
5f32011d07754a7883632a9632422898ed643e7aa667c5d5c0d84eeed54f594d
matches the copied source. With only the home path replaced by a
temporary directory, the isolated child process passed six cases:
expected fingerprint and redaction including one unsupported line,
empty file, oversized file, group/other writable file, missing file,
and symlink. No actual default daemon configuration query was tested
locally. Additional fixture regressions cover empty, oversized, writable
and missing key files; the existing fixture covers redaction and symlink.
No complete local Git checkout (DNS resolution failed), codex-start,
native Ansible or real SSH/VM acceptance. Bookworm first; Python 3,
GNU timeout and existing permissions; installed OpenSSH server optional
for configuration evidence.

| Proposed lab case (not run) | Expected observation |
| --- | --- |
| Approved and additional synthetic public keys | Fingerprints for independent baseline comparison |
| Restricted key and unsupported record | Options flag, unsupported count; no option contents |
| Empty file versus absent/unsafe file | Empty observation versus required probe failure |
| Default sshd -T denied | Partial evidence, no automatic elevation |
| Custom service, CA, different account or key source | No effective authorization claim |
| Before/after key and configuration contents | No intentional changes |

Next: suspicious processes and autostart, with passive scoped observations.

## 0.33.4 — suspicious processes and systemd autostart

0.33.3 passed all three push workflows. New standalone
diagnose/security/process-autostart uses the existing single-target runner.

    playbookctl run diagnose/security/process-autostart lab01 -g --source-root . --confirm-diagnostic --format json

Four fixed observations with 20-second deadlines:
- Required: ps -eo pid,ppid,ruid,euid,stat,comm --sort=pid.
  Visible process identifiers, parent, numeric real/effective UID, state
  and command name; no full arguments, environment or memory.
- Optional: systemctl --no-pager --no-legend --full list-unit-files
  --type=service,timer,socket,path. All visible system unit-file states,
  not just enabled units. Enabled does not imply currently running;
  static/disabled units may be activated by dependencies or triggers.
- Optional: systemctl --no-pager --no-legend --full list-timers --all.
  Visible loaded system timers and timing/activation information.
- Required: fixed Python PROCESS_EXE_PROBE, embedded in the playbook
  and pinned by an exact equality regression. Enumerates at most 4096
  visible numeric /proc entries, reads only the exe symlink target,
  and returns visible_pid_entries, readable_exe_links,
  unavailable_exe_links and up to 512 deleted_suffix_pids. Exceeding
  either bound fails without partial stdout. No executable pathname
  or contents returned, no traversal of executable targets.

A suffix " (deleted)" is a hint, not proof of unlink or malicious
activity; ordinary upgrades, memfd-backed programs and literal
filenames may produce it. Unavailable links can reflect permissions,
kernel threads, zombies or process exit; hidden PIDs are not counted.
The counts describe the observed iteration, not the complete machine.
PID reuse and exec races prevent reliable joins between snapshots.
Neither a clean-looking list nor rc 0 proves integrity.
Process and unit names can themselves contain sensitive or untrusted
text. Keep results private; never interpret them as commands.
Existing output limits after module completion apply to native probes;
no hard target-side byte cap for ps or systemctl.

Scope is the visible PID namespace and system unit metadata. No
user managers, cron contents, desktop autostart, shell startup files,
container or other namespace enumeration, unit contents, ExecStart,
environment, file hashes or full persistence audit. Reuse procctl,
svcctl and existing timers separately for corroboration. Compare
with independently approved service/process expectations and logs.
No ptrace, signal, process termination, service changes, file deletion,
automatic classification or new privileges. No new runtime dependency.
Read-only observation may still generate ordinary SSH/Ansible logs.

Local tests: exact ps and unit-file commands returned 0 with empty
stderr; list-timers returned 1 because the development container has
no running systemd manager. Exact Python source SHA-256
0c336674e4e3da9a066d1fc7ba44f52b791d2c2003f37688565465a585024088
returned 0 with consistent counts as root and nobody. A temporary
synthetic proc tree, substituting only its root in the test source,
passed projection of deleted/normal/unavailable links with no path
disclosure. Added regression tests also exercise both bounds with
reduced synthetic limits; CI results pending. No actual deleted
executable process was created. No complete local checkout, codex-start,
native Ansible or actual SSH/VM acceptance. Bookworm first, procps,
systemd where applicable, Python 3 and GNU timeout.

| Proposed lab case (not run) | Expected observation |
| --- | --- |
| Approved ordinary/root processes | Visible real and effective UID and parent metadata |
| Disposable executable unlinked during execution | Suffix hint if readable; no compromise verdict |
| Other account or process exits during observation | Unavailable link counted; hidden PIDs remain unknown |
| Enabled, static, disabled or triggered system unit | Report state, not inferred persistence or activity |
| Missing systemd manager | Optional failure; partial evidence |
| Excessive PID/link count or timeout | Failure without successful complete diagnosis |
| Cron or user-managed autostart | Explicitly outside coverage |
| Before/after configuration | No intentional changes |

Next: integrity alerts and evidence preservation; reuse existing
sasd_integrity.py and approved private reports, never reset baselines.

## 0.33.5 — integrity alerts and evidence preservation

0.33.4 passed all three push workflows. The existing root project
sasd_integrity.py already executes AIDE, debsums, debsecan,
check-support-status and needrestart, with optional scanners, and
writes its private version-1 JSON report. Reuse that report format;
do not run scanners again merely because an alert arrives.
See ../../docs/INTEGRITY.md (relative to the toolbox docs directory).

### Remote observations

New standalone diagnose/security/integrity-alert uses the reviewed
single-target diagnostic runner:

    playbookctl run diagnose/security/integrity-alert lab01 -g --source-root . --confirm-diagnostic --format json

Three fixed native queries, each limited to 20 seconds:
- Optional: systemctl show for the exact sasd-integrity.service,
  restricted to Id, LoadState, ActiveState, SubState, Result,
  ExecMainCode and ExecMainStatus.
- Optional: list-timers for sasd-integrity.timer, aidecheck.timer
  and aide.timer; same timer selection as secctl integrity.
- Required: stat of the exact /var/lib/sasd-security/integrity.json
  path, without following a final symlink: file type, UID, GID,
  mode, size, mtime and ctime in epoch seconds.

No report contents are read remotely. Missing report or denied
metadata access is a required-probe failure; missing manager or
timer query failure is partial evidence. A successful stat of a
symlink is metadata, not confirmation of a valid report. Timer state
is not evidence that checks ran; service status and file timestamps
are not scanner results, proof of freshness or proof of authenticity.
The root project's integrity-full.json and nonstandard paths are
outside the remote probe. No arbitrary path or extra-vars accepted.

### Separate local report projection

For an explicitly approved private local copy already obtained
through a separately authorized evidence-preservation procedure:

    python3 src/sasd_admin/integrity_report.py /private/integrity-copy.json

Run from the toolbox checkout, or use python3 -m
sasd_admin.integrity_report with the installed package. The helper is
not an installed console entry point, remote operation or scheduler.
It never acquires the original report from a target, changes its mode,
calls sudo, runs scanners or updates the baseline. Do not copy
sensitive reports into Git or grant blanket access. Preserve the
original and its provenance separately; this helper does not implement
forensic acquisition or chain-of-custody management.

The helper accepts a trusted local path in an operator-controlled
directory. It opens without following a final symlink, requires a
regular single-link file owned by the effective user with mode 0400
or 0600, reads at most 256 KiB plus one byte, and compares descriptor
metadata before and after the read. Parent paths are not independently
validated; this is not a sandbox against malicious filesystems or
privileged concurrent writers. Reading may affect access time.
The output is a reduced JSON projection of schema 1 with validated
UTC timestamp, reported status, known scanner names and individual
status/exit code or timeout reason. Missing scanners remain
not-installed; error remains error; finding remains finding.
The producer's aggregate status can be ok even when scanners are
not installed, so all_listed_checks_returned is separate. Even true
does not mean all optional checks ran, or that each scanner succeeded.
No scanner summaries or arbitrary source fields are echoed.
Reject duplicate JSON keys, unsupported schema, inconsistent
aggregate status, missing mandatory scanner records, unknown
scanner names, unexpected fields and baseline_updated other than false.
Exit 0 means successful projection, not a clean host; exit 3 means
unavailable or invalid report. Source authenticity and system
integrity are explicitly unverified. No automatic freshness threshold,
risk score, evidence deletion, baseline refresh or SCR integration.

### Tests and remaining acceptance

The exact local helper SHA-256
ca1c185ca0d3d09fe78be77941f2c0342aead221296b0aaf5665d4a352529319
passed synthetic fixtures: valid projection and redaction, missing
scanner, timeout, inconsistent status, invalid schema/timestamp/
baseline/coverage, duplicate key, unsafe mode, symlink, hardlink,
FIFO, absent file and oversized input. Regression tests cover the
playbook argv and local helper. The three native remote queries
returned 1 in the development container (no systemd manager and no
SASD report); no real target report or scanner was accessed. CI
pending. GitHub DNS resolution prevented a full local checkout;
codex-start and native Ansible/SSH acceptance not run.

| Proposed lab case (not run) | Expected observation |
| --- | --- |
| Known service and timer on disposable Bookworm | Compare exact metadata with console |
| Report missing or inaccessible | Required failure, not a clean verdict |
| Protected report mode 0600 | No remote read or permission change |
| Existing synthetic finding, timeout or absent scanner | Preserve distinct statuses in approved local copy |
| Report stale or forged | No authenticity/freshness claim |
| Concurrent modification or malformed file | Reject detected inconsistency; no raw output |
| Baseline and report before/after | No intentional writes, deletion or scanner run |

Next: certificate failures; reuse certctl and verifyctl.

## 0.33.6 — certificate and TLS failures

0.33.5 passed all three push workflows. No new playbook is needed:
existing certctl and verifyctl already provide separately callable
certificate inspection, lifetime verification and trusted TLS/HTTPS
observations. The concrete gap is an explicit comparison of the
served leaf fingerprint against an independently approved expectation.

    certctl inspect -g lab01 --file /etc/ssl/certs/lab.pem --format json
    verifyctl certificate -g lab01 --file /etc/ssl/certs/lab.pem --minimum-days 30 --format json
    certctl tls -g lab01 --port 8443 --name lab.example --format json
    certctl tls -g lab01 --port 8443 --name lab.example --expect-sha256 <approved-64-hex-digits> --format json
    verifyctl https -g lab01 --port 8443 --name lab.example --path / --expect-status 200 --format json

Replace the entire placeholder with the independently approved
64-digit hexadecimal SHA-256 digest of the DER leaf certificate.
These commands are independent, not an automatically executed sequence.
Use only an explicitly authorized inventory target and endpoint. File
queries require an accessible dedicated certificate-only file in the
existing supported paths, not a combined private-key bundle such as
the Pi-hole deployment bundle. Use a separately approved public
certificate copy if needed; no automatic copying or permission grants.

The additional certctl tls option is purely restrictive. Existing
Python TLS chain and hostname checks remain mandatory, without a new
CA import, trust override or insecure observation. The actual peer leaf
fingerprint comes from the same verified handshake. Strictly validate
the child result including duplicate JSON keys, exit/status consistency,
success field set, boolean trust/name evidence and SHA-256 shape.
Dry-run and invalid expectations never initiate a connection.
Exit 0 plus explicit data.verification_passed=true with this option
requires matching fingerprint, current validity and trusted identity.
Exit 7 with false denotes an observed condition mismatch; failed
handshake leaves comparison unknown (null), while pre-report errors
may omit the comparison. Without the option no fingerprint expectation
is asserted. Normal TLS errors retain their diagnostic status.
No automatic file-to-live correlation, no inference of unauthorized
replacement from a difference, no proof about all load-balanced
instances, TLS revocation or application health. Time is the controller's
clock; check independent time evidence when validity is disputed.
Internal CA trust must already be configured. No service reload,
renewal, key handling, DNS change or SCR integration. HTTPS GET is a
separate explicitly authorized observation, not part of certctl tls.

| Proposed lab case (not run in this increment) | Expected observation |
| --- | --- |
| Valid approved certificate and trusted endpoint serving same leaf | Explicit fingerprint verification succeeds |
| Different trusted certificate for same identity | Fingerprint mismatch, exit 7 |
| Expired or not-yet-valid file certificate | Existing validity observation/threshold distinguishes it |
| Untrusted chain, expired peer or wrong hostname | Handshake fails; fingerprint cannot override trust |
| Invalid fingerprint or preview | No connection |
| Incorrect or duplicate child result | Reject; no successful verification |
| File inspection succeeds but endpoint differs | Separate observations; investigate deployment, SNI or load balancing |
| Trusted TLS but wrong HTTP response | Separate application-level verification |

Regression tests added for exact expectation, mismatch, invalid
arguments and preview, trust failure and malformed evidence, plus
extension of existing disposable OpenSSL loopback test. Full local
Git checkout again failed due to DNS resolution; no full local suite,
codex-start or real SSH/VM acceptance run. CI pending. No new CLI
command ID, playbook, runtime dependency or target changes.
Next: Phase C consolidation; do not declare operational acceptance.

## 0.33.7 — development integration review

See [Phase C integration review](PHASE-C-INTEGRATION-REVIEW.md) and [German version](PHASE-C-INTEGRATION-REVIEW.de.md) for the incident matrix, safety boundaries, SCR ownership review and outstanding acceptance. No operational acceptance; review CI and exact PR diff before explicit merge.
