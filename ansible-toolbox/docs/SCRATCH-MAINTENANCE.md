# H06 — one explicitly released scratch file (0.31.7)

Unaccepted implementation candidate for one disposable Debian 12 VM.
No production execution, playbookctl apply, new sudoers grant or
automatic cleanup. The existing tmpfiles example stays unchanged:
d /tmp/sasd-remediation 0700 root root -
It is not installed by this playbook.

## Contract

Only an existing, root:root, mode 0600, regular single-link file directly
inside the existing root:root 0700 /tmp/sasd-remediation directory is
eligible. Exact basename released-<ASCII identifier>.scratch (1–64
identifier characters, first alphanumeric, remaining alphanumeric,
underscore or hyphen). No glob, arbitrary path, subdirectory, symlink,
hardlink, special file or recursive removal. No age criterion. The name
does NOT prove release. The operator must independently establish that
a known producer has finished or is quiescent, all consumers have
released the file, and it is disposable scratch data, never logs,
evidence, user data or backups. No actual producer integration exists.
If release cannot be established, leave the file untouched.

The target must be quiescent for the entire preview/apply window:
no producer/consumer, directory, mount or file changes, no competing
tmpfiles cleanup. No process stop or kill. Native lsof checks the exact
file with root visibility, explicitly enables warnings (+w), uses field
output (-F p rather than -t, which suppresses warnings), and requires
rc 1, empty output and no warnings. See https://man7.org/linux/man-pages/man8/lsof.8.html.
That is only corroborating evidence: rc 1 is ambiguous, namespaces and
races can hide open references. It cannot prove the absence of future
access. Missing lsof or unexpected response fails closed. Root context
must be separately authorized; no implicit become. This is not a
security boundary against a privileged or concurrent writer.

## Manual lab use

Use a verified disposable Bookworm VM with snapshot, trusted checkout,
GNU coreutils, util-linux findmnt, lsof, target Python and Ansible.
Prepare a disposable fixture with the documented name and permissions
on the VM; do not use a real workload's file for first tests. Inspect
existing diskctl and procctl evidence. Keep private approval JSON outside
Git. Example, after confirming the actual mount and goal:

    {
      "sasd_allow_scratch_cleanup": true,
      "sasd_scratch_disposable_lab": true,
      "sasd_scratch_producer_quiescent": true,
      "sasd_scratch_file_released": true,
      "sasd_scratch_lab_host": "lab01",
      "sasd_scratch_name": "released-fixture.scratch",
      "sasd_scratch_expected_mount": "/",
      "sasd_scratch_min_available_bytes": 1073741824
    }

Only for the confirmed disposable VM:

    ansible-playbook -i /secure/lab.yml playbooks/maintain/filesystem/tmp-scratch-cleanup.yml --limit lab01 --become --ask-become-pass -e @/secure/scratch-lab.json --check

Check mode observes only; no unlink. It reports file_identity (device,
inode, logical bytes, mtime, ctime) and mount_identity (mount ID,
major:minor, target). Review actual values and add exact JSON
sasd_scratch_expected_identity (array, preserve numeric values) and
sasd_scratch_expected_mount_identity (string) to the private approval.
They are required for apply. Do not copy fictional values or global
approval. Independently re-confirm lifecycle and quiescence, then only
with separate authorization repeat without --check on that VM.
Never override internal vars, skip tasks or feed alert-supplied variables.

If sufficient bytes are already available, skip unlink. Otherwise check
file identity again and invoke only unlink -- <exact file>, once.
No recursive rm or deletion of the parent. Path checks are not atomic;
a privileged concurrent replacement can race with unlink. The quiescent
window is mandatory. Commands have 20-second timeouts; stat/Ansible
transport have their ordinary limits. File contents are not read.
Normal logs and Ansible temp files may be written.

Check file absence if attempted, same mount evidence and actual available
bytes after action. Report native rc and capacity separately. A successful
unlink may not free space (open references, filesystem allocation, other
activity). A delta is not attribution. Missing evidence is failure or
unknown. No automatic retry, no rollback except snapshot or backup.
Independently verify using actual mount and threshold:

    verifyctl filesystem -g lab01 --mount / --min-available-bytes 1073741824 --format json

Require exit zero AND explicit data.verification_passed=true.
A repeated apply after deletion rejects missing file; it is not an
idempotent bulk cleanup loop.

## Acceptance matrix — not executed on a VM

| Case | Expected |
| --- | --- |
| Missing approval, wrong host/OS/account, producer not quiescent | Reject |
| Traversal, glob, newline or wrong suffix | Reject before probes |
| Missing path or unexpected directory mode | Reject |
| Symlink, hardlink, special file, wrong owner/mode | Reject |
| File mount or changed mount identity | Reject or unknown |
| Open file or unavailable lsof | Reject |
| Valid check mode | Report identity; no deletion |
| Wrong approved identity or changed file | Reject |
| Threshold already met | No unlink |
| Eligible released fixture and insufficient capacity | One unlink; other files unchanged |
| Native failure, inadequate bytes, missing postcheck | Failure/unknown, no retry |

Record exact versions, producer release evidence, private identities,
native result and independent capacity, sentinel files and directory
identity. Restore snapshot between cases. No producer lifecycle or
concurrency integration, actual SSH or production acceptance yet.

## 0.31.11 consolidation

Recheck directory and exact file mount immediately before unlink. A skipped
unlink is valid only if the initial capacity threshold was already met;
otherwise require actual invocation with zero exit and absence of the file.
No atomic guarantee, no automatic retry.
