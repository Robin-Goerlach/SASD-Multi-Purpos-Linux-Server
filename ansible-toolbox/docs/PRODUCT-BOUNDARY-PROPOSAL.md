# Architecture decision proposal: toolbox, Ansible and controlled remediation

Status: HISTORICAL PROPOSAL — superseded by the owner's 2026-12-11
[return to original scope decision](ORIGINAL-SCOPE-RETURN.md). Retain
all existing code and defer extraction and further remediation runtime
features. The original Ansible backlog is active again. No repository
creation, source move, rename, release, dependency change or production
rollout is authorized. The future repository name and boundary remain open.

## Context and scope drift

The original toolbox README defines an independent library of
individually callable Ansible playbooks, explicitly excluding a
monitoring, scheduler, event, policy or decision engine. AGENTS.md
requires individually callable single-target operations and no
scheduler/event router. The original G01–G36 foundation and H01–H74
incident hitlists remain the planning reference.

At commit 73669117bc391644f0e0679ca7fba165be51683c the subtree has
31 playbooks (24 diagnosis, 7 maintenance candidates), 103 Python
source files (698135 bytes, about 682 KiB), 66 test files
and 64 documentation files. Counts include supporting files and are
not counts of accepted functions. The package already identifies as
sasd-administration-toolbox, with 26 primary CLIs and 201 diagnostic
command names. The seven maintenance playbooks have no released
apply path. CI is not real-machine acceptance.

From 0.30 onward substantial controller and target policy logic,
privileged artifacts, evidence validation, durable attempts,
dependency graphs, native-provider handling and independent
postconditions have accumulated. These are now the beginnings of
a controlled remediation runtime, not merely a playbook collection.
No automatic monitoring integration, scheduler or production
self-healing engine exists or is proposed for the MVP.

The direction has value, but increasingly deep simulated maintenance
models have displaced breadth and early operational utility. Stop
adding speculative layers and new incident scenarios in the
multipurpose-server repository pending an explicit scope decision.
Bug fixes and preserving existing work are appropriate. The first
useful real lab workflow is more important than a new version count.

## Proposed repository ownership

Recommendation: extract the existing ansible-toolbox subtree as a
coherent independent product repository, suggested name
SASD-Administration-Toolbox. This name is not reserved or confirmed.
Avoid an immediate module-by-module multi-repository split, since
remote.py, playbookctl, policy, verification and provider modules
currently share imports, tests and result contracts.

SASD-Multi-Purpos-Linux-Server remains the server provisioning and
deployment project, owning server roles, infrastructure profiles and
installation integration. It can consume a reviewed pinned toolbox
release later; no copied implementations or mandatory installation.
Preserve existing paths/history until compatibility is demonstrated.

In the proposed toolbox product keep separately usable components:
- Ansible operations library: individually callable YAML, bounded
  diagnostics, catalog and instructions. No mandatory decision
  runtime for read-only playbooks. Any existing disabled mutation
  must stay disabled until a separate reviewed release.
- Administration CLI: inventory, host diagnostics, verification and
  explicit single-target orchestration. Keep existing interfaces
  while testing compatibility.
- Controlled remediation core: target/controller policy intersection,
  scoped delegated helpers, native-provider operations, holds,
  attempt accounting and independent evidence. Optional and
  independently installable only after packaging review.
- Laboratory fixtures and acceptance tests: disposable systems,
  never deployed as production services.

Monitoring remains a separate producer of observations. It may
later request exact actions via a documented adapter, but cannot
grant itself privileges or replace administrator intent. No always-on
agent, scheduler, central event router or arbitrary command API in
the first product. Historical Automating_Unix_SysAdmin remains a
separate research scope; reuse a documented interface or cite
upstream implementations rather than duplicate modern tools.

Dependency direction should be explicit: optional orchestrator uses
operations and verification contracts; native privileged helpers
do not import or trust the controller's scheduling or raw events.
Ansible is an execution adapter, not the security boundary. Do not
claim SSH-only/agentless production remediation: selected privileged
operations require separate target-side artifacts and grants.

An alternative is two separate new repositories, pure Ansible
collection and remediation runtime, but this would require a
versioned compatibility boundary and coordinated release/CI.
Consider it after the first working workflow, if independent
release and installation needs warrant it. A wholesale rewrite
or duplicate repository maintained in parallel is not recommended.

## Staged extraction and compatibility checks (not executed)

1. Stabilize the existing branch and record exact source SHA, CI
   failures/results, license, third-party notices, public interfaces,
   dependency graph and artifact digests. The 0.36.4 Inventory CLI
   failures are tracked in the 0.36.5 stabilization changes.
2. Owner approves repository name, visibility, license and scope.
   Preserve provenance and history using an appropriate subtree
   extraction or documented history-preserving equivalent; retain
   original branch and source snapshot. No secrets, private inventory
   or target state. Review extracted tree for unintended contents.
3. Reproduce package installs, 31 catalog paths and digests, CLI
   behavior, all test suites, helper artifact hashes and direct
   read-only YAML use. Establish independent CI and versioning.
   No main merge, deletion, or source-of-truth change until parity.
4. Choose one canonical ownership location for each implementation.
   The original server project references a pinned version rather
   than maintaining a second mutable copy. Document compatibility
   and migration; keep old commits accessible.
5. Freeze new features. Validate Debian Bookworm installation and
   actual SSH, host-key, sudo/negative cases on disposable hosts.
   First accept a small read-only set (inventory, disk, service,
   verification and one Ansible playbook). Then accept one narrowly
   scoped maintenance scenario end-to-end (APT cache OR lab service,
   to be chosen after reviewing existing prerequisites). Explicit
   approval before any actual mutation. No production authorization
   implied by test success. Preserve rollback and evidence.
6. Only then add missing H scenarios by practical priority and
   decide whether optional component packaging or a separate
   Ansible collection repository provides sufficient value.

## Acceptance and unresolved decisions

Provenance and independent CI must be reproducible. Existing
diagnostics and direct YAML interfaces must not regress. Product
MVP is operational usefulness on one real disposable host, not
another set of hypothetical workflows. No native apply has been
released. H05/H06/H14/H15/RPM and shared service gates remain open;
do not weaken them to make a product demo. Existing original
hitlists remain available as backlog, not promises of complete
coverage. Owner must decide whether to retain pure collection as
a distinct product, and exact new repository identity/visibility.
