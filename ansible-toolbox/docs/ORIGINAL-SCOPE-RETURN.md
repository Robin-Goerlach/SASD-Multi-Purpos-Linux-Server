# Owner decision — return to the original Ansible operations toolbox

Date: 2026-12-11. Status: accepted direction; no migration performed.

The owner explicitly requests that the implementation developed beyond
the original plan be retained as it is and that the original plan be
resumed. The extra implementation is to be extracted into another
repository later and completed there. This supersedes the proposed
immediate product extraction or continued runtime development in
PRODUCT-BOUNDARY-PROPOSAL.md.

## Preservation baseline

Repository: Robin-Goerlach/SASD-Multi-Purpos-Linux-Server
Branch: feature/ansible-operations-toolbox
Source: cfbd2274ced3f23b44df0934cb0fc9e0363080d2
Package version: 0.36.5 (stabilization).
Observed CI: push and pull request each passed Inventory CLI, test,
and Ansible toolbox syntax (6/6). This does not constitute real-host
acceptance. The baseline includes 26 primary CLI tools, 201 diagnostic
command names and 31 registered playbooks (24 diagnose, 7 maintain).
All maintenance apply gates remain closed.

Preserve Git history and all existing files in place. The baseline
commit is a reproducible extraction starting point; no new repository,
copy, branch migration, tag, dependency, packaging change or code
removal is required now. The future extraction must review shared
dependencies, license, tests, helper digests and provenance; do not
assume everything after one commit belongs to the new product.
No duplicated active implementations and no changed native release
gates. The name, visibility and final boundaries of the future
repository are not yet selected.

## Active versus deferred scope

| Area | Work here now |
| --- | --- |
| Inventory | Keep existing implementation; narrow fixes |
| Ad-hoc diagnosis/verification tools | Keep existing commands; narrow compatibility and defect fixes |
| Ansible playbooks and catalog | Active development from original scenarios |
| Ordinary local preconditions/postconditions | Active, bounded, per playbook |
| Real disposable-VM acceptance | Active when a confirmed lab target is available |
| Complex controller/target remediation policies and native helper architecture | Preserve, defer further feature development |
| Durable cross-scenario attempts, graph/recovery orchestration, simulated workflows | Preserve, defer further feature development |
| Monitoring and triggering | Separate caller/project, no new engine here |
| Future extraction | Deferred until explicitly requested |

Existing safety/security checks are not scope drift to be removed.
A playbook must never become unsafe merely to make it short. When
a safe mutation needs a capability that is not available in the
current toolbox scope, implement read-only evidence and a clear
manual escalation path rather than inventing a larger framework
or bypassing the existing gate.

## Resume work order

Use CATALOG.md, PLAYBOOK-DEVELOPMENT.md and DEVELOPMENT-STATUS.md.
The repository's initial Phase A mapping is a reconstruction of the
original H01–H17 list. The complete G01–G36/H01–H74 and 163-scenario
source documents were supplied separately and are not present in this
branch; retrieve and compare those before claiming exact complete
coverage or assigning undocumented H IDs.

1. Review the existing 31 playbooks against the recorded Phase A
   mapping, preserving H05/H06/H14/H15 and RPM candidate gates.
   Prioritize useful read-only gaps instead of implementing another
   integrated recovery engine. The documented H16 package/reboot
   evidence and H17 storage-health evidence are first candidates;
   compare existing CLI primitives and YAML before adding files.
2. Resume Phase B network/infrastructure diagnosis: link status,
   errors/drops, resolver/upstream evidence, DHCP pool evidence,
   time sources and offsets, using the existing CATALOG.md and
   diagnostics. Avoid duplicating the four existing network playbooks
   and existing CLI implementations. Map precise H IDs only when
   the original list has been checked.
3. Proceed through Phase C security, then Phase D backup, logging,
   storage, VM and application scenarios. Phase E/F remain conditional
   or explicitly manual; prioritize the original backlog.
4. For every new playbook: one problem, one explicit target,
   no implicit escalation for diagnostics, bounded fixed probes,
   FQCN, truthful failure and check-mode behavior, documentation,
   catalog registration, syntax/negative tests. Reuse existing
   runner conventions if suitable. No scheduler, event router,
   general decision engine, broad sudo or arbitrary caller command.
5. Practical acceptance remains separate: Bookworm first, then
   Debian 13, Rocky and openSUSE. Record actual test evidence.
   No production run or merge authorized by this decision.

Each subsequent increment should name the original scenario(s)
covered, what new playbook is callable, its prerequisites, observed
tests, and blockers. Do not measure progress by version increments
or by the number of unaccepted simulated workflows.
