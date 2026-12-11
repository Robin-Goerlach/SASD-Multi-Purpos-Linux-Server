# DNF4 selected native configuration review (0.35.1)

Development snapshot. No DNF CLI, package transaction, plugin activation,
repository initialization, metadata refresh, privilege escalation or
cleanup dispatch. No actual Rocky VM acceptance.

## Sources and scope

Conf.read loads main configuration into a configuration object, preserving
defaults for omitted options. CLI options, installroot, variable
substitution, user/system cache selection and plugins can change the
effective configuration. OS identification alone does not establish
the installed DNF generation.

References:
- https://dnf.readthedocs.io/en/latest/api_conf.html
- https://dnf.readthedocs.io/en/stable/conf_ref.html
- https://dnf.readthedocs.io/en/latest/command_ref.html
- https://github.com/rpm-software-management/dnf/blob/master/dnf/cli/cli.py
- https://docs.rockylinux.org/books/admin_guide/13-softwares/

## Observation

The DNF precheck brackets the two cache scans with two selected native
configuration observations within the existing 12-second monotonic
budget. Require trusted /usr/bin/dnf or exact known link target, an
executable Python DNF launcher and selected system interpreter
(/usr/bin/python3 or /usr/libexec/platform-python). Check resolved
interpreter location and ownership. Launcher shape is not cryptographic
or RPM ownership verification. DNF5/unknown launchers are not executed;
large binaries may return unavailable rather than unsupported_launcher.

Read only the fixed root-owned /etc/dnf/dnf.conf through no-follow
directory/file descriptors. Limit 16 KiB, regular singly-linked file,
non-writable by group/others, unchanged metadata around the read.
The restrictive static gate accepts one simple [main] section with no
includes, duplicate keys, continuations or path substitutions in
cache-critical settings. Complex or non-ASCII configurations may be
unavailable. Do not edit actual configuration to satisfy this profile.

Invoke system Python as the non-root SSH identity with isolated mode
and bytecode generation disabled (-IB), fixed environment and working
directory. System site packages are necessary for the bindings. Import
dnf, require API major version 4, construct Conf and read the fixed main
file; do not instantiate Base, initialize plugins or repos, fill a sack
or run dnf/config-manager/rpm. Installed interpreter, OS libraries and
system site initialization remain trusted. This is not a network or
filesystem sandbox. Verify actual library behavior on disposable VMs.

Native output is limited to 4 KiB and each child to four seconds, inside
the shared deadline. Unexpected output, dependency failure, malformed
report or unsupported API denies positive configuration evidence.
Compare private file bytes, metadata and launcher evidence before/after
each read and across both scans. No raw file content, credentials, URLs,
custom paths or native stderr returned. Kernel I/O is not hard-preempted.

## Decision and report

Successful DNF cache observations now require dnf_configuration:
observed (API version, boolean comparisons for config file, cachedir,
system_cachedir, installroot, persistdir, reposdir, plus plugins_enabled,
keepcache and cacheonly); or unavailable/unsupported_launcher with no
extra fields. Old DNF observed reports are rejected; Zypper's report
and APT are unchanged. Unknown configuration, nonstandard settings or
enabled plugins block a candidate. The exact repository directory
comparison may reject legitimate multi-directory setups. keepcache and
cacheonly are observations, not settings changes. No plugin override.

Even a review_candidate_only result is not proof of effective root CLI
configuration, repository-specific settings, locks or reclaimable bytes.
All corresponding verification/authorization/apply flags remain false.
Never substitute an observed custom path into a command.

## Tests and next stages

Tests substitute the native library read and compile the child source;
they cover static gate, strict schema, DNF5 rejection, unknown launcher,
no root execution, changed config/launcher, controller rejection.
Actual Rocky 8/9/10 tests must verify installed Python compatibility
(including Python 3.6 and directory-FD support on older installations),
DNF4/5 selection, native Conf attributes/defaults, plugin/override
behavior, race and timeout handling and absence of unexpected changes.
Supported OS selectors do not imply native provider acceptance.
Next: selected Zypper/libzypp configuration review, then lock and
operation boundaries, independent postcheck and lab acceptance.
Repository and effective privileged CLI review remain open for DNF.
No cleanup release.
