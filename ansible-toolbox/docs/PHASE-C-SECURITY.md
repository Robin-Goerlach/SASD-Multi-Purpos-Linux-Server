# Phase C — incident-specific security diagnostics (0.33.1)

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
