# backupctl 0.13.0 – recorded backup and restore evidence

Read-only diagnostic client. No repository connection, password, backup,
restore, prune, unlock, retention change, or automatic verification job.
Existing sasd_backup.py remains the actual Restic runner. No new dependency.
A separate trusted publisher is necessary; no publisher is automatically
installed or scheduled.

    backupctl status -g lab01
    backupctl age -g lab01 --job lab-system
    backupctl verify-age -g lab01 --max-hours 48 --job lab-system
    backupctl restore-status -g lab01 --format json

| Command | Evidence returned |
| --- | --- |
| status | last backup attempt, last success, check and restore evidence |
| age | age of last recorded successful backup |
| history | bounded chronological recorded history |
| errors | failed/partial events with fixed error categories |
| capacity | last reported capacity and age, null if absent |
| repositories | opaque repository IDs, not URLs or credentials |
| verify | last recorded integrity check, no live check |
| restore-status | last recorded restore test and snapshot-ID match |
| verify-age | explicit age assertion for latest successful backup, latest attempt success and publication freshness |

All use the same fixed report on the chosen host:
 /var/lib/sasd-backup-evidence/status.json.
The report and its immediate directory must be root-owned; the directory
must not be group/world writable, the file must be regular, single-linked,
not a symlink, not world-accessible or group-writable. Maximum 256 KiB.
Recommended directory 0750 and report 0640, dedicated authorized readers.
No blanket sudo or change to the private backup config/report permissions.
The reader uses fixed target Python code and no caller path. No ancestor ACL
or remote-host integrity attestation; trust the host and publisher.

## Evidence contract and publication

See examples/backup-evidence.example.json (synthetic only; never deploy as
actual evidence). Version 1 accepts up to 32 jobs and 50 recorded events
per job; chronological UTC times, explicit outcomes success/failed/partial,
snapshot identifiers, check/restore coverage (unknown/metadata/subset/full),
coarse error categories, optional independently observed capacity. No free
text, destinations, paths, command output, credentials or arbitrary fields.
Identifiers are non-secret aliases; do not encode credentials in them.
A successful restore requires a snapshot identifier, but the client cannot
establish that the test really occurred. Missing data remains null/unknown.
A matching snapshot identifier is reported only when a successful recorded
restore is at or after the recorded backup; even then scope and provenance
must be assessed. Short IDs can collide. No proof of current recoverability,
repository freshness, authenticity or completeness. Report timestamps are
compared with controller UTC clock; future publication fails.

The local sasd-backup-evidence utility validates an explicitly selected
JSON file or converts a legacy successful sasd_backup.py backup report
containing exactly one intact Restic summary with snapshot_id:

    sasd-backup-evidence validate --file candidate.json > validated.json
    sasd-backup-evidence from-restic --file /path/to/private-backup-report.json \
        --job lab-system --repository-id lab-repository > candidate.json

Run conversion only as the already authorized local backup operator, on a
trusted installation, with private output files (umask 077). Never grant
read access to the private legacy report for the remote diagnostics account.
Conversion creates a single-event report, not a history merge; it does not
infer a check, restore, failed attempt, full coverage or capacity. Legacy
reports only record successful commands and can have truncated output.
A missing summary is refused. A trusted site publisher must merge real
events, including failures and restore tests, and publish updates atomically
after validation. A stale report cannot show a new unrecorded failure.
For controlled installation at the local console, stage the validated
report in the approved destination directory with root ownership and
0640, then atomically rename within that directory. Use an already authorized
reader group; never loosen the original backup secrets or reports. Do not
overwrite a newer/multi-job report with a single converted event. This
increment does not implement a history writer or automated publisher.
Do not run root commands from a user-writable source checkout.

## Execution and limitations

Scope switches before/after command, one explicit active target, non-root
SSH account, --format json and common exit codes. Default 30-second
controller deadline, 20-second remote deadline. Missing report or permission
failure is a query failure, not a healthy backup. Malformed reports are
rejected without relaying the raw content. Exit 0 means observation completed;
verify-age additionally requires the last recorded backup attempt successful
and age/publication within --max-hours (1..87600). It cannot see unreported
failures. A live integrity/restore check, provider adapter for Borg/other
tools, capacity collection and retention policy remain separate work.
Restic-specific conversion does not invoke Restic or read passwords.

Tests: synthetic valid/invalid reports, stale/failure cases, no raw-output
leak, fixed registry, native local Ansible missing-report fixture and
installation lifecycle. Real root-owned report access and end-to-end backup
producer, physical target and restore acceptance remain outstanding.


## H35 — optional capacity requirement (0.34.0)

    backupctl verify-age -g lab01 --job lab-system --max-hours 48 --min-available-bytes 1073741824

The optional positive byte threshold (1..2^64-1) adds a restrictive
condition to the existing verify-age operation. The last backup attempt
must still succeed, and the backup, publication and capacity observation
must all be no older than the explicitly chosen --max-hours. The reported
available bytes must meet the threshold, including equality, and total
capacity must be positive. Missing or stale capacity, a failed/partial
latest attempt or insufficient space yields verification_failed / exit 7.
All selected jobs must pass; --job restricts the assertion to one exact ID.
The output includes each capacity observation, age and capacity_requirement_passed.
Time boundaries use exact UTC timestamp differences. --dry-run validates
parameters without a probe; it does not assert capacity. Without the option,
verify-age retains its previous scope. This is recorded evidence only, not a
live measurement, authenticated provider response or proof of recovery.
No capacity collection, backup, restore, retention or pruning is performed.
