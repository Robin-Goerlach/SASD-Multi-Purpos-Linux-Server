# secctl 0.14.0 – read-only security diagnostics

One active inventory host, common Ansible executor and deadlines, no sudo,
configuration changes, account locking, firewall changes, evidence cleanup,
scanner execution or baseline reset. No new Python dependency. This is a
collection of observations, not a security rating or intrusion detector.

    secctl users -g lab01
    secctl privileged-users -g lab01 --format json
    secctl ssh-status -g lab01
    secctl ssh-keys -g lab01
    secctl hardening -g lab01
    secctl firewall -g lab01

| Command | Scope / implementation |
| --- | --- |
| users | Local /etc/passwd names, UIDs, GIDs and shells, no password or GECOS fields |
| privileged-users | UID-zero accounts and local sudo/wheel group candidates (including primary GID) |
| sudo-status | Same group candidates, not effective sudo policy |
| login-history | last -w -n 50, visible wtmp records |
| failed-logins | Last 100 visible matching SSH messages, current boot, fixed unit and message filters |
| ssh-status | Selected default /usr/sbin/sshd -T settings |
| ssh-keys | Current effective user's default .ssh/authorized_keys fingerprints and metadata |
| integrity | Known SASD/AIDE timer listings only |
| firewall | Existing sasd-netctl nftables query and parser |
| security-services | Fixed list of known loaded security-related service units |
| updates | Existing pkgctl cached security-update query |
| hardening | Selected kernel and redirect sysctl settings |

Account probes intentionally do not read /etc/shadow, password fields,
sudoers, remote NSS/LDAP databases or password/lock status. UID 0 is
distinct from group-based candidates; neither group membership nor its
absence proves effective sudo rights. Unusual account names or malformed
records may be refused. No automatic account changes.

SSH configuration uses the installed daemon's default configuration test,
not a live daemon query. A custom service (including SASD sshd with a
separate configuration), command-line override or Match block may behave
differently. No caller-supplied config path, no full config dump; only selected
settings are returned. Existing permissions may prevent sshd -T entirely.
Do not grant access to host private keys merely to enable this probe.

SSH key inspection reads only the current remote account's standard
authorized_keys, with no-follow opens for the .ssh directory and key file,
ownership/write-mode checks and size/line bounds. Home ancestors and ACLs
are not fully audited. Missing/inaccessible files are errors, not an empty
key list. Recognized ordinary public key types produce SHA256 fingerprints
of decoded blobs, with an options-present indicator, not raw key material,
comments or option contents. Unsupported/malformed lines counted separately.
This is not cryptographic key validity, full authorized_keys grammar,
effective key authorization, alternate AuthorizedKeysFile/Command,
certificate authority or other-user audit. No private-key access.
Raw private-source probe outputs are not relayed when validation fails.

Log records may contain personal data, internal IPs and secrets. Keep
results private. Journal filtering is an observed sample, not a count of
all failed logins; not every SSH unit/message format is covered. No read
of btmp, shadow or privileged raw audit logs. Missing journal visibility is
not evidence of no attacks.

Integrity checks remain the responsibility of existing sasd_integrity.py
and its private reports. This tool only observes timers; it does not read
or loosen permissions on those reports, run AIDE or declare the host clean.
Security-service listing is not complete software inventory or a proof of
enforcement. Firewall output requires existing rights and is not an
effective packet-policy test. Updates reuse pkgctl's provider restrictions:
Debian APT security-advisory classification is not yet supported; returns
not_supported, never "no security updates". No metadata refresh.

Hardening output includes current ASLR, kernel pointer/dmesg restrictions,
protected links and global IPv4/IPv6 redirect settings. Missing/unsupported
sysctls fail the query; no automatic writes or desired-state inference.
Target Python, coreutils, procps, util-linux last, systemd and optional sshd/nft
and package tools as applicable. Native target commands bounded to 20 s;
controller default 30 s, 1–120. Common scope flags and JSON output apply.

Tests: synthetic account/key/config/counter results, group candidates,
malformed data, disabled target, output confidentiality, reuse of existing
probes, native local Ansible account inspection and disposable authorized_keys
fixture. No privileged native sshd/nft, actual SSH or production hosts.
Debian Bookworm, Rocky and openSUSE acceptance still required.


## 0.33.0 SSH incident playbook

See [Phase C security](PHASE-C-SECURITY.md). Existing secctl commands remain unchanged; the dedicated playbook includes separate visible accepted and failed authentication samples for the three known units, loaded service units and TCP listeners, without automatic blocking or configuration inspection.
