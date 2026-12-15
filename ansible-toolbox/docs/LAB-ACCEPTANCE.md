# Laboratory acceptance plan — 0.31.13

Status: prepared, not executed against actual hosts. All environments
below need independent evidence. CI local connection tests do not establish
SSH transport, real hardware, native provider or resource acceptance.
Do not use production hosts. Prepare disposable VMs and a separate Pi lab
where hardware-specific probes are needed, with console access and snapshots.
Use one explicitly confirmed target per run, existing least-privilege
non-root SSH access and independently verified host key. No blanket sudo,
Docker socket access or block-device grants for diagnostics.

## A. Baseline controller and transport

Record exact commit, controller distro/Python, ansible-core, OpenSSH,
target distro/kernel/Python, inventory hash (not contents), target alias,
test date and operator. Check installed version, catalog count and
inventory validation. Run repository tests/check.sh and unit tests as
documented by the workflow. Use a private evidence directory outside Git.
Execute previews first; verify zero probe calls for preview and invalid
targets. Then run the explicit lab smoke command below.

    python3 tests/lab_smoke.py --inventory /absolute/private/hosts.yml --host lab01 --confirm-disposable-lab

Run from the toolbox root with the installed toolbox venv activated.
Script uses fixed read-only commands for a single authorized lab host,
no package installs, no elevation, no change operations. It stops on
first failed required observation; reports private JSON results under
a new local temporary directory. It does not declare overall acceptance.
Do not run it against an unconfirmed target. Hostname/IP from inventory
must be independently confirmed; the confirmation flag is not an
authorization boundary. All data remains local and private.

| Gate | Expected evidence |
| --- | --- |
| A01 | controller version and catalog discover 201 diagnostic/verification operations |
| A02 | valid active exact inventory target; disabled, unknown and group targets rejected |
| A03 | dry-run returns planned, probe_invoked false, no network/SSH activity |
| A04 | correct host key and authorized account: SSH true and Ansible pong |
| A05 | wrong/missing host key or unauthorized key fails; no auto-accept or password prompt |
| A06 | facts, uptime, filesystem, CPU sample, memory and service listing complete |
| A07 | network disconnection, missing native tool, inaccessible metadata and timeout fail explicitly |
| A08 | output limit and parser failures do not produce success or disclose partial parsed data |
| A09 | uninstall leaves inventory intact; source/build and install lifecycle repeatable |

Negative cases A05/A07 are separate controlled lab tests. Do not alter a
real known_hosts database or firewall. Use a dedicated test controller
account, disposable test VM and verified original key. Restore snapshots
or test state after each scenario. Never run network changes remotely
on the infrastructure Pi. A05 requires observing the actual refusal,
not only reading SSH option strings.

## B. Platform matrix

| Platform | Required role coverage | Current status |
| --- | --- | --- |
| Debian 12 Bookworm | first baseline; APT, systemd, GNU tools; RAID/LVM and cgroup v2 where configured | not run |
| Debian 13 Trixie | same baseline and package/runtime compatibility | not run |
| Rocky Linux | selected supported version; DNF cache-only behavior, systemd/SELinux permissions | not run |
| openSUSE | selected supported release; Zypper no-refresh behavior, systemd/permissions | not run |
| Raspberry Pi Debian/Raspberry Pi OS | actual model and architecture; firmware/thermal, SASD AP/Pi-hole evidence only if provisioned | not run |

Record versions actually tested; do not generalize to all releases.
Optional provider tests: Docker/Podman with preexisting authorized
restricted access; KVM/libvirt; MariaDB/PostgreSQL loopback readiness;
DNS/Pi-hole/dnsmasq in authorized isolated lab; verified HTTPS with lab CA;
MD RAID and LVM on disposable virtual devices; cgroup v2 with existing
sample services; backup evidence fixture publisher. Each provider test
must check positive observation, missing/denied access, malformed or
partial evidence and documented limitations. No deliberate disk failure,
volume changes, daemon restart or network configuration in this baseline.
Btrfs-specific coverage remains optional. Record unsupported and untested
separately; never relabel them passed. Use fixture or native admin
comparison to verify each observed metric.

## C. Resource budget for older hosts

Measure baseline idle load and memory on the selected disposable target,
then run inexpensive probes sequentially. Record wall time, CPU time,
controller peak RSS (e.g. /usr/bin/time -v if available), target CPU/RAM
and disk I/O, network volume if measured, and tool/host identity. Repeat
three times with recovery time between samples. Record median and maximum,
not an invented production threshold. Compare cpuctl sample overhead with
a native one-second sample; do not benchmark expensive probes repeatedly.
Document actual per-operation polling guidance from measurements.
No continuous agent is installed. Proposed review gate: baseline
diagnostics finish within configured deadline without target swapping
or persistent increase in idle load; agree numeric resource budgets
after first measured baseline. This is not yet a performance claim.

## D. Acceptance record

Keep a separate private record per commit/platform/role with fields:
test ID, exact command (without secrets), expected/observed outcome,
process exit code, result status, execution_mode, request_id, evidence path,
pass/fail/unsupported/not-run, explanation, reviewer. Record negative
cases and discrepancies. Verify no real managed state changes and note
ordinary connection logs/cache effects. Do not commit raw output.

Release gate: all required baseline checks pass for each claimed platform,
relevant optional providers independently accepted, output/privacy limits
reviewed, no known critical unresolved defects, release reviewer approves.
No automatic merge or production rollout. If lab access is unavailable,
mark implementation candidate and continue playbook design/development on
the branch, but do not claim lab acceptance or enable production mutation.

## E. H05 native maintenance candidate (0.31.4)

See [APT cache maintenance](APT-CACHE-MAINTENANCE.md) for the separate
explicit disposable Debian 12 VM procedure and negative cases. Do not run
it as part of the read-only lab smoke script. Native cleanup is not yet
accepted on a real VM; no production mutation or playbookctl apply.

## F. H05 DNF native maintenance candidate (0.31.5)

See [DNF cache maintenance](DNF-CACHE-MAINTENANCE.md) for a separate disposable Rocky 9/DNF 4.14 experiment. Not part of baseline smoke testing; no production mutation or acceptance yet.

## G. H05 Zypper native maintenance candidate (0.31.6)

See [Zypper cache maintenance](ZYPPER-CACHE-MAINTENANCE.md) for a separate disposable Leap 16.0 experiment. Not part of baseline smoke testing; no production mutation or acceptance yet.

## H. H06 single released scratch file (0.31.7)

See [Scratch maintenance](SCRATCH-MAINTENANCE.md). Separate disposable Bookworm experiment, no production or baseline smoke mutation. No automatic producer integration or actual acceptance yet.

## I. H14 fixed failed service (0.31.8)

See [Failed service recovery](FAILED-SERVICE-RECOVERY.md). Separate disposable Bookworm fixture experiment; no production or baseline smoke mutation. Actual systemd start/SSH acceptance open.

## J. H14 inactive service activation (0.31.9)

See [Inactive service activation](INACTIVE-SERVICE-ACTIVATION.md). Separate disposable Bookworm fixture experiment; no production or baseline smoke mutation. Actual systemd start/SSH acceptance open. Synthetic state-gate tests do not establish native service recovery.

## K. H15 synthetic deleted-open log (0.31.10)

See [Deleted-open log](DELETED-OPEN-LOG.md). Separate disposable Bookworm fixture experiment. Local Python process test is not a systemd reload or actual SSH acceptance. No production or baseline smoke mutation.

## L. Phase A maintenance consolidation (0.31.11)

[Consolidation](PHASE-A-CONSOLIDATION.md) adds mandatory mount-identity
review for cache apply and negative action/skip consistency cases.
The assertion-only CI matrix is not a native mutation/SSH acceptance.

## M. Optional native diagnostic runner smoke (0.31.12)

On the same explicitly confirmed disposable Bookworm VM, with matching
installed toolbox and independently verified SSH identity, add the absolute
reviewed checkout path to the existing smoke command:

    python3 tests/lab_smoke.py --inventory /absolute/private/hosts.yml --host lab01 --confirm-disposable-lab --playbook-source-root /absolute/reviewed/ansible-toolbox

Without the new option the existing nine preview and nine live ad-hoc
steps are unchanged. With it, preflight also requires sasd_targets and
reviewed catalog bytes for two fixed diagnostic playbooks; after all
baseline steps pass, run disk-usage and process-limits sequentially
using playbookctl with strict normal known-host checking. No arbitrary
IDs, maintenance, become, new SSH trust or automatic retries. Check the
installed version, source/catalog digests, exact host/ID, complete
diagnosis, zero changes and explicit absence of a health verdict.
Each report is saved privately with mode 0600; no raw output printed.
Any failure or partial observation stops; do not infer host health.
Use matching trusted checkout, stable inventory/SSH configuration and
console-confirmed host. This smoke cannot validate all 28 playbooks,
negative SSH cases or target-side resource/privacy limits. Local tests
mock command dispatch; actual SSH and resource tests are still required.

See [Phase A coverage and laboratory sequence](PHASE-A-ACCEPTANCE-MATRIX.md)
for incident-specific acceptance cases and merge prerequisites.

## N. Final smoke preflight (0.31.13)

Before any preview/live invocation, the harness checks the installed version
of each of its five fixed ad-hoc executables using local --version, plus
playbookctl if requested. A failed/mismatched version stops the run before
remote contact; the baseline JSON contract remains unchanged. This check
is not an executable signature or protection against concurrent replacement.
Use a trusted stable installation. Duplicate JSON keys and boolean numeric
result fields fail rather than being accepted as successful evidence.

## O. Phase B integration and network acceptance (0.32.8)

See [Phase B integration review](PHASE-B-INTEGRATION-REVIEW.md) and [German version](PHASE-B-INTEGRATION-REVIEW.de.md) for separate network incident acceptance conditions. No new probes in baseline smoke, no automatic link fault or production access. Local IPv4/IPv6 loopback success and refusal are not dual-path acceptance; retain private evidence and explicit acceptance per platform.
