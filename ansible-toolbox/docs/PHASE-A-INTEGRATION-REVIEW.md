# Phase A — development integration review (0.31.13)

Development candidate, not operational release.

## Compared baseline

Compared main e8a20e11535d6c701c4e03eae5a4863da2f14cb0 with
feature/ansible-phase-a at 56afbd7aad12c6df970d03e3f16b4546d4138d93
(0.31.12). GitHub comparison reported 14 commits ahead, 0 behind,
58 changed files, all inside ansible-toolbox/, no removed or renamed
files. Three push workflows (repository, syntax, Inventory CLI) passed
for that exact head. The follow-up 0.31.13 is limited to tests,
documentation and version metadata.

Scope review: four new reviewed diagnosis playbooks, two extended
diagnoses, service properties and seven independent maintenance
candidates, tests and acceptance documentation. Existing diagnostic
runner dispatch contract and installed allowlist mechanism retained.
Maintenance entries remain implemented-unverified and not executable
through playbookctl. No SCR framework, scheduler, event router,
root infrastructure changes, production deployment or new runtime
dependency. The protected archive is not a merge source.

Final review finding: existing ad-hoc envelope has no toolbox_version,
unlike playbookctl. Use the existing local --version option on each
fixed smoke executable before any preview or live call instead of
changing the public JSON schema. Require exact version match, strict
numeric status evidence and unique JSON keys. Tests mock execution;
no target connection is made by CI smoke tests.

## Development integration checklist

- [x] Reviewed comparison scope at 0.31.12; no changes outside toolbox.
- [x] Observed all three 0.31.12 push workflows successful.
- [x] Kept 28 diagnostic and seven maintenance candidates; no new
  privileged dispatch path or automatic maintenance.
- [x] Documented H01–H17 coverage and outstanding acceptance gaps.
- [ ] Observe successful CI on final 0.31.13 head.
- [ ] Review PR diff and any new changes to main; explicit merge decision.
- [ ] Disposable Bookworm, real SSH, provider and resource/privacy acceptance.
- [ ] Service-specific real H14/H15 coverage and original full G/H hitlists.

These checks are a scoped integration review, not a line-by-line
independent security audit. No package is declared accepted; none of
the seven candidates has a successful full native VM apply recorded.
H14/H15 remain fixture-only. The original complete 163-scenario
criteria are unavailable in the branch. Keep release and development
integration decisions separate. Do not automatically merge or delete
the archive. No production changes. After integration review, prioritize
real Bookworm evidence and the original Phase B H18–H27 planning scope.
