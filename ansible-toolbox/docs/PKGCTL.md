# pkgctl 0.11.0 – M11 package diagnostics

Read-only package inspection through the shared single-host Ansible executor.
No additional Python dependencies, no automatic metadata refresh, installation,
removal, upgrade, cleanup, repair or privilege escalation. Native query tools
may create their ordinary logs, locks or derived caches. Do not treat this
as a filesystem read-only sandbox. Trust installed package manager config.

    pkgctl manager -g lab01
    pkgctl list -g lab01
    pkgctl installed -g lab01 --package bash --format json
    pkgctl updates -g lab01
    pkgctl verify -g lab01 --package bash

Alternative installed name: sasd-pkgctl. Check both names for conflicts.
Scope flags may appear before/after command. The target's /etc/os-release is
parsed (not sourced) first. Exact supported IDs: debian/ubuntu, rocky,
opensuse-leap/opensuse-tumbleweed/opensuse. Detection is not proof of
executable availability. Unknown IDs fail closed. No auto-discovery of
additional managers and no fallback that might alter the wrong database.

| Command | APT | DNF | Zypper |
| --- | --- | --- | --- |
| manager | expected provider | expected provider | expected provider |
| list/info/installed | dpkg-query | rpm -qa | rpm -qa |
| updates | apt-get --simulate --no-download upgrade | dnf --cacheonly --noplugins check-update | zypper --non-interactive --no-refresh --no-cd list-updates |
| security-updates | unsupported | cached updateinfo --list --available security | list-patches --category security without refresh |
| cache-size | standard archives | standard dnf cache | standard zypp packages cache |
| repositories | unsupported | cached repolist --all | repos without requested URI detail |
| verify | dpkg --verify one name | rpm -V --noscripts one name | rpm -V --noscripts one name |
| broken | dpkg --audit | dnf --cacheonly --noplugins check | unsupported |

info and installed select exact records locally after a successful whole
database query. No arbitrary package patterns, options, paths, versions or
shell; APT accepts name:architecture. RPM exact name can match multiple
installed versions/architectures. Dpkg residual config records are excluded;
installed=false means no matching observed installed database record.
Package lists can exceed the existing shared output limit; errors are not
treated as empty lists. Verify performs limited native integrity checks and
does not authenticate a trusted baseline or repair files; RPM verify scripts
are disabled. Nonzero native verification/audit codes remain failures;
inspect stdout/stderr for discrepancies even when native exit is zero.
Cache sizes are allocated bytes at fixed standard paths, not all package
metadata or custom locations. Missing paths or permissions remain errors.

Updates use existing metadata, freshness/completeness unverified. APT is an
upgrade simulation, not a complete list including held packages; DNF exit
100 from check-update is normalized to successful observation with
updates_available=true and native rc retained. Security advisories depend on
available metadata. Zypper suppresses automatic refresh, but strict offline
operation and cache-missing behavior still need lab acceptance; these
commands are not a network sandbox. DNF disables plugins; plugin-based
policies can differ from actual configured upgrades. No claim that a host is
fully patched. Repository names, package names, output and native diagnostics
may be sensitive; do not send them to public logs.

Unsupported provider/operation gives exit 5 and not_supported, not a false
negative. All other shared codes apply. The 30-second default controller
deadline covers both provider detection and subsequent query; each remote
command has a 20-second limit. No automatic retries. Native query data
retained where useful; JSON fields are versioned via the existing schema.

Deferred: APT security classification and sanitized repository enumeration;
reboot-required, transaction locks, history (potential secrets), Zypper
dependency audit, custom cache paths, metadata freshness/coverage and actual
DNF/Zypper integration on lab hosts. Existing maintenance playbooks remain
unchanged. No package writes or policy engine.

Tests: simulated provider and failure cases, native local dpkg-query on a
disposable CI runner, installed scripts. Real SSH, Debian Bookworm, Rocky
and openSUSE acceptance outstanding.

References:
- https://manpages.debian.org/bookworm/apt/apt-get.8.en.html
- https://manpages.debian.org/bookworm/dpkg/dpkg-query.1.en.html
- https://dnf.readthedocs.io/en/stable/command_ref.html
- https://manpages.opensuse.org/Leap-15.6/zypper/zypper.8.en.html
- https://man7.org/linux/man-pages/man8/rpm.8.html
