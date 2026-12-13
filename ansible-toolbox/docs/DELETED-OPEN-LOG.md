# H15 — reopen a deleted synthetic log (0.31.10)

Implementation candidate only: disposable Debian 12 VM, fixed
sasd-lab-reopen.service. No real log handling, production deployment,
playbookctl apply, arbitrary PID/signal, new sudoers grant or restart.
The playbook never deletes, truncates, creates or rotates a log.
Closing the last reference to an unlinked inode destroys access to its
contents. This is permissible here ONLY for independently confirmed
synthetic disposable fixture data with evidence separately preserved.
Real logs, forensic evidence and unknown producers are out of scope.

## Fixture and contract

Review examples/log-reopen/reopen_fixture.py and sasd-lab-reopen.service.
The non-root Python writer opens an existing private regular file, writes
only synthetic markers on FD 3 and handles its own documented SIGHUP
reopen. It opens the replacement first and refuses a linked old inode,
same inode, different device or unsafe replacement. It never creates or
truncates files. The unit's fixed ExecReload signals only its own main
process. There is no generic privileged helper. SHA-256 pins, root-owned
path chains, regular single-link fixture files, active/running state,
static unit, no drop-ins/pending reload/OnFailure/OnSuccess, and no
observed pending jobs are required. Independently review effective
dependencies, aliases, triggers, console access and exact VM identity.
No other actor may change paths, configuration, process or mounts
during the experiment (normal synthetic writer continues). These checks
are not atomic or an authorization boundary.

The playbook observes the exact /proc/MainPID/fd/3 deleted path, regular
old inode with zero links, distinct same-device replacement, both UID/GID
65534 and mode 0600, and fixed directory/approved mount. Apply requires
reviewed old/new device+inode and mount ID from preview; rechecks state
and inode metadata just before native reload. One 30 s reload only; no
reset, retry or job cancellation. Timeout may leave changed state.
After two bounded waits, independent stat observations require the same
service invocation, new inode in FD 3 and named file, and growth of the
replacement file. A successful reload alone is insufficient. This proves
only the observed fixture descriptor moved and writes continued; other
processes or kernel references could still hold the old inode. df before
and after reports available bytes, not causation or global inode release.
No capacity success verdict. Use independent verifyctl filesystem with
the actual mount and threshold if addressing capacity.

## Manual lab preparation (console, snapshot only)

On the disposable VM, check no existing paths/service conflict. Manually
stage the exact unit and script, root:root 0644, at
/etc/systemd/system/sasd-lab-reopen.service and
/usr/local/lib/sasd-lab-reopen/reopen_fixture.py. Root-owned 0755
directories; /var/log/sasd-lab-reopen must be root:root 0755.
Prepare an existing fixture.log owned nobody:nogroup (65534:65534),
0600, no links except its name. Check account IDs and systemd-analyze
verify, then load/start this fixture manually only on the VM. Do not
enable it. Confirm synthetic writer and FD 3. Preserve synthetic
evidence if needed, manually create the deleted-open test condition
by removing ONLY the disposable fixture log entry and preparing a
distinct empty replacement at the same path/owner/mode. No real log
may be used for this experiment. Ensure disk capacity is sufficient.
Do not perform these preparations on inf01 or a real service host.
Restore snapshot between cases.

Private JSON example (do not use global or alert-supplied variables):

    {
      "sasd_allow_deleted_open_log": true,
      "sasd_reopen_disposable_lab": true,
      "sasd_reopen_fixture_reviewed": true,
      "sasd_reopen_synthetic_only": true,
      "sasd_reopen_evidence_preserved": true,
      "sasd_reopen_quiescent": true,
      "sasd_reopen_lab_host": "lab01",
      "sasd_reopen_unit": "sasd-lab-reopen.service",
      "sasd_reopen_expected_mount": "/"
    }

Use existing diskctl open-deleted, svcctl status/dependencies and
logctl for private evidence. Confirm actual mount and host. On the
explicitly approved VM only, trusted checkout and separate root context:

    ansible-playbook -i /secure/lab.yml playbooks/maintain/logging/deleted-open-log.yml --limit lab01 --become --ask-become-pass -e @/secure/reopen-lab.json --check

Check mode observes only; no reload. Independently review preview,
then include sasd_reopen_expected_old and sasd_reopen_expected_new
(JSON arrays of device,inode) and sasd_reopen_expected_mount_identity
(exact string) from the reviewed observation. Confirm quiescence and
separate approval before repeating without --check on that VM.
Never skip tasks or override internal variables. Normal logs and
Ansible temp files may be written. 20 s command probes; ordinary
stat/transport limits. No rollback except snapshot or backup.
Re-running after a successful reopen rejects the missing deleted path;
this is not a repeated cleanup loop.

    verifyctl service -g lab01 --unit sasd-lab-reopen.service --format json
    verifyctl filesystem -g lab01 --mount / --min-available-bytes 1073741824 --format json

Use actual threshold and mount; require exit zero AND explicit
data.verification_passed=true for the specified condition. State check
alone is not proof of logging. Recheck diskctl open-deleted independently;
restricted visibility and lsof rc 1 remain ambiguous.

## Lab acceptance (not executed on VM)

| Case | Expected |
| --- | --- |
| Missing approval, wrong host/OS/unit/account, non-synthetic evidence | Reject |
| Changed unit/script, unexpected paths, drop-ins or jobs | Reject |
| No deleted descriptor, linked old file, wrong replacement | Reject |
| Symlink/hardlink or unexpected mount | Reject |
| Valid check mode | Identities only, no reload |
| Wrong preview identity | Reject |
| Reopen eligible synthetic log | Same PID/invocation, FD moves, writes continue |
| Native timeout/nonzero result | Failure/unknown, no retry |
| No descriptor switch, no growth, process restart | Failure |
| Other open references or inadequate bytes | No capacity-clearance claim |
| Other files and real logs | Unchanged; compare independent snapshots |

Local tests exercise a disposable process in a temporary directory,
not systemd or real SSH. Record exact versions, before/after device and
inode IDs, PID, native status, file growth and capacity evidence. Real
service-specific reopen (nginx, rsyslog etc.) requires separate provider
review and evidence policy; none supported by this candidate. No H15
acceptance claim. Consolidation is the next development block.

## 0.31.11 consolidation

Validate numeric mount ID and major:minor and re-observe both directory and
replacement mount immediately before reload. Same-name remounts can change
identity; observations remain non-atomic and namespace-local.
