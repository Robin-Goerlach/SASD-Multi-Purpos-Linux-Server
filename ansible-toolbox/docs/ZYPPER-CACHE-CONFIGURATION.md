# Zypper/libzypp selected static configuration review (0.35.2)

Development snapshot. No native Zypper, libzypp or RPM execution,
no privilege escalation, package transaction, repository refresh,
cache modification, signal, or cleanup. Actual openSUSE acceptance
and effective privileged configuration remain unverified.

## Source-based provider distinction

The Leap 15.6 Zypper manual describes separate package, raw metadata
and solver caches, user/system zypper.conf precedence and CLI
overrides. Its clean command defaults to downloaded packages;
metadata and all-cache operations have distinct switches.
The newer upstream zypp.conf manual documents vendor files and
drop-ins as additional configuration layers. Do not infer the
newer merge semantics for all Leap installations.

References reviewed:
- https://manpages.opensuse.org/Leap-15.6/zypper/zypper.8.en.html
- https://manpages.opensuse.org/Tumbleweed/libzypp/zypp.conf.5.en.html
- https://opensuse.github.io/libzypp/classzypp_1_1ZConfig.html
- https://opensuse.github.io/libzypp/zypp-envars.html
- https://sources.debian.org/src/libzypp/17.36.7-1/zypp.conf

The native ZConfig interface is C++; this increment deliberately
does not add a compiled helper, invoke the CLI even for version,
or initialize the library. It is a bounded static review, not
an implementation of the full libzypp parser.

## Cache roles

| Selected key | Documented default | Scope |
| --- | --- | --- |
| cachedir | /var/cache/zypp | Parent |
| packagesdir | /var/cache/zypp/packages | Selected RPM observation |
| metadatadir | /var/cache/zypp/raw | Excluded |
| solvfilesdir | /var/cache/zypp/solv | Excluded |
| configdir | /etc/zypp | Configuration |
| reposdir | /etc/zypp/repos.d | Definitions, not read here |
| servicesdir | /etc/zypp/services.d | Definitions, not read here |
| varsdir | /etc/zypp/vars.d | Variables, not read here |
| vendordir | /etc/zypp/vendors.d | Vendor rules, not read here |

Temporary files and unrecognized entries inside the selected
package tree remain blockers; no temporary-directory cleanup.
No files outside the fixed package tree are measured or removed.
The three cache roles are configuration comparisons, not three
independent disk-usage measurements. No path from configuration
becomes a probe or cleanup target.

## Static trust and configuration layers

Observe root-owned executable /usr/bin/zypper using a no-follow
open and the first four ELF header bytes, with stable metadata.
Do not infer actual package ownership, version or library ABI
from the header. Symlinked/custom launcher layouts are not
accepted in this development profile.

Read at most 64 KiB per selected root-owned config file, via
trusted directory descriptors and no-follow regular-file checks.
Compare exact bytes and fingerprints locally. Inspect optional
/etc/zypp/zypp.conf and /usr/etc/zypp/zypp.conf, plus their
zypper.conf counterparts. Observe the four corresponding
.conf.d directories (64 entries per directory, metadata only).
Require exactly one system/vendor main file, at most one client
file, and no entries in those drop-in directories. Missing both
main files, simultaneous main/client layers, nonempty drop-ins,
symlinks, malformed or unreadable files cannot yield a positive
candidate. No attempt to emulate vendor override precedence,
including /dev/null masks. This intentionally rejects legitimate
configurations until the exact libzypp version and native merge
semantics are reviewed.

The main parser accepts a single simple [main] section.
No includes, continuations, duplicate keys (including case
variants), inline comments, nonliteral cache paths or parent
traversal. Commented options are omitted; documented dependent
defaults are compared to standard paths only if the corresponding
parent is also standard, unless the child is explicitly set.
Unrelated well-formed main values are not interpreted. Client
configuration may contain simple sections; any active client
setting is a conservative review blocker, including harmless
display settings. User/root home configuration and future
privileged CLI settings are NOT reviewed by this probe.
Observe whether any ZYPP_/ZYPPER_ environment key is present
in the current probe, not the environment of a future root
process. Do not return variable names or values.

The Leap manual documents .no_auto_prune in the package cache.
Observe presence of that exact name without following links
or reading content. Treat any presence as a preservation blocker.
It does not constitute a complete retention policy or protection
against explicit native clean; no override or removal is allowed.

## Controller integration

Bracket both existing fixed package-tree observations with
the same static configuration evidence, including private
file bytes/metadata, launcher identity, directory entries,
marker and current environment-presence flag. The existing
12-second shared monotonic budget and 20-second native timeout
remain. No hard preemption of kernel I/O. Missing evidence
is unavailable; a changed snapshot invalidates the observation.

Observed Zypper reports require zypper_configuration with
state observed, source system/vendor, nine standard-path flags,
client/environment/retention booleans and native_version_verified
false. Other accepted states are unavailable, unsupported_launcher
and unreviewed_layers, with no additional fields. Old observed
Zypper reports without this field are rejected. Strict controller
schema checks and fail-closed classification reject unsupported
configuration, nonstandard paths, active client settings,
environment overrides or retention marker. Positive result is
review_candidate_only, not authorization. Effective privileged
CLI, repository configuration, native version, native locks and
reclaimable allocation remain unverified. APT and DNF behavior
are unchanged. Existing schema-2 policy and pinned precheck
route are unchanged, with no new apply path.

The current ext4/xfs and no-extra-mount profile can block normal
openSUSE Btrfs/subvolume layouts. Do not change filesystem,
retention settings or configuration to satisfy this development
probe. Btrfs allocation and independent mount analysis remain
separate work.

## Acceptance and next steps

Tests exercise documented default dependencies, nonliteral and
ambiguous INI, system/vendor/drop-in cases, environment/client
and retention blockers, strict controller schema, real temporary
drop-in metadata, permission failure and changed snapshots.
No actual Zypper/libzypp execution or openSUSE VM acceptance.
Test supported Leap selectors on isolated VMs; identify installed
Zypper/libzypp version and real config precedence, review root
and repo/service settings, cache aliases and mount identity,
verify no side effects, native locking and package-only behavior.
Next: shared lock/privilege architecture with provider-specific
lock semantics. No cleanup is released.
