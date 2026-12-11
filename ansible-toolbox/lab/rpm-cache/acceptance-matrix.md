# RPM cache acceptance matrix — template

All cases are NOT TESTED. Fill a separate private copy for each
actual disposable VM; do not commit real host identifiers, credentials
or raw evidence. Record commit, artifact SHA256, OS/kernel, Python,
provider/library version, root/cache mount type, reviewer and date.
Use the release gate and existing check-only installation guidance.
No native apply test is authorized by this template.

| ID | Case | Expected evidence | Status |
| --- | --- | --- | --- |
| R01 | Debian Bookworm regression | Existing suite/check contracts unchanged | NOT TESTED |
| R02 | Debian 13 regression | Existing suite/check contracts unchanged | NOT TESTED |
| R03 | Exact Rocky OS/provider | Confirm actual DNF version and configuration behavior | NOT TESTED |
| R04 | Exact Leap OS/provider | Confirm actual Zypper/libzypp version and layers | NOT TESTED |
| R05 | Wrong OS/provider | Denied before positive observation | NOT TESTED |
| R06 | Missing/expired/wrong grant | No privileged positive evidence | NOT TESTED |
| R07 | Wrong host key | No dispatch to unpinned target | NOT TESTED |
| R08 | Altered helper/identity/args | Denied, no fallback sudo | NOT TESTED |
| R09 | Nonstandard configuration or plugin | Block candidate | NOT TESTED |
| R10 | Vendor/client/drop-in/environment override | Block unreviewed layers | NOT TESTED |
| R11 | Retention marker or offline dependency | Block release | NOT TESTED |
| R12 | Additional mount, symlink, hardlink | Block/unknown, no changes | NOT TESTED |
| R13 | Btrfs/RPM DB alias | Unknown or blocked, no layout change | NOT TESTED |
| R14 | Missing/empty native lock marker | Never claim exclusive access | NOT TESTED |
| R15 | Existing marker, waiter or concurrent actor | Review/blocked, never remove lock | NOT TESTED |
| R16 | Evidence changes or limits | Unknown, no positive result | NOT TESTED |
| R17 | Check-only side effects | Compare config, cache, database, network and filesystem behavior | NOT TESTED |
| R18 | Two simultaneous internal rehearsals | One held scenario lock, second denied | NOT TESTED |
| R19 | Cross-provider reservation | One host RPM budget, no fallback | NOT TESTED |
| R20 | Partial reserve/fsync/disk-full | No dispatch, retain uncertain state | NOT TESTED |
| R21 | Interrupted attempt/reboot/clock rollback | No automatic retry | NOT TESTED |
| R22 | Wrong attempt or provider completion | Deny | NOT TESTED |
| R23 | Policy/lock/identity changes after reserve | No simulation; spent reservation | NOT TESTED |
| R24 | Protected metadata changes | Unknown selected result; no retry | NOT TESTED |
| R25 | New package/insufficient free space | No positive selected result | NOT TESTED |
| R26 | Two consistent synthetic postchecks | Selected conditions only; apply and verification remain disabled | NOT TESTED |
| R27 | Insufficient budget/deadline | Fail closed; no automatic retry | NOT TESTED |
| R28 | Native lock lifetime/scope and protected integrity | OPEN RELEASE GATE; independent review required | NOT TESTED |
| R29 | Power loss / snapshot rollback | OPEN RELEASE GATE; durable state semantics required | NOT TESTED |
| R30 | Unsupported native apply | Denied unconditionally | NOT TESTED |

For each row append observed result, evidence reference and reviewer
in the private copy. Mark unavailable profiles explicitly NOT TESTED.
CI and synthetic tests are separate from physical/native acceptance.
