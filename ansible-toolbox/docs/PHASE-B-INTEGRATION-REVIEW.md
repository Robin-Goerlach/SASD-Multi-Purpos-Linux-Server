# Phase B — development integration review (0.32.8)

Development candidate, not operational acceptance or production release.
The exact ten original H18–H27 titles and scenario-level hitlist are not
available in the active branch. This matrix names concrete incidents
without inventing a mapping to those IDs. The original Phase A acceptance
gaps remain open.

## Compared baseline

GitHub comparison of main 1a467b4b9e6d5d8d151301d6c55dbc5150983194
with 0.32.7 at 231c95ca2b78fcc149429867b211be89504f7dd8:
17 commits ahead, 0 behind, 70 changed files, no removed files, all
inside ansible-toolbox/. No changes to the seven maintenance playbook
files. Three push workflows for that exact head passed: Ansible toolbox
syntax (49484720268), repository test (49484720323) and Inventory CLI
(49484720288). The branch includes 37 German parallel translations;
ten original Markdown documents had no German counterpart, including
already German or mixed-language material. Translation coverage is
separate from operational acceptance.

The increment from 0.31.13 adds two dedicated network diagnosis playbooks
and extends four existing network playbooks; the existing listeners
playbook remains unchanged. The DHCP and TCP verification extensions
reuse the existing CLI IDs. 26 primary tools, 201 ad-hoc commands,
30 diagnosis and seven unverified maintenance candidates remain the
implementation counts. No new runner, scheduler, policy, event router,
SCR dependency, network mutation or privileged dispatch. No operational
H-package is declared accepted.

## Incident and acceptance matrix

These are separately callable tools, not an automatically executed
sequence. Use the existing single confirmed target, verified SSH identity
for remote probes, and matching installed version/source. Active tests
require a separately authorized endpoint. All practical acceptance
rows below are proposed, not executed against a real target.

| Incident | Existing observation | Separate acceptance condition | Unresolved boundary |
| --- | --- | --- | --- |
| Policy route selects a different path | diagnose/network/routes | Compare all visible IPv4/IPv6 tables and rules with console; explicit authorized endpoint check | No proof of the route of every flow |
| Link or neighbor resolution problem | diagnose/network/interfaces; sasd-netctl statistics/errors/neighbors | Compare link, address, cache and timed counter samples; separately test endpoint | Cache/cumulative counters do not prove present loss |
| Local name resolution differs from DNS reply | diagnose/network/dns-local; dnsctl lookup/records | verifyctl dns against explicit server and expected A/AAAA set; compare NSS separately | Not DNSSEC or authoritative trust verification |
| DHCP assignment or distributed DNS/gateway wrong | dhcpctl status/pool/interfaces/conflicts/expired/errors; diagnose/network/listeners | Compare generated profile and recorded leases with actual disposable client assignment/options | Only SASD dnsmasq IPv4 profile; no DHCP client protocol proof |
| Clock/service reports conflict | diagnose/network/time-sync | Compare the installed provider's reported state with console and an independently trusted reference, explicit tolerance | Independent accuracy measurement not implemented |
| WLAN AP unavailable | diagnose/network/sasd-ap-status; hwctl; svcctl | On supported Pi, separate authorized client association, DHCP, SSH and intended DNS checks | No client-side automated association/physical radio acceptance |
| Suspected loss of one redundant path | diagnose/network/redundant-paths; routes/interfaces | Separate verifyctl tcp source/device checks before, during and after operator-controlled disposable link fault | No physical topology, exact egress/return route or failover proof |
| Service active but not reachable | diagnose/network/listeners; svcctl status | Explicit verifyctl tcp/http/https/dns as appropriate | TCP alone not application health |
| Firewall or isolation concern | diagnose/security/firewall-status; sasd-netctl firewall-status/forwarding | Separate authorized permitted/denied endpoint observations and independent console policy review | No full effective-rule or isolation proof; unavailable privileges remain error |

## Target acceptance sequence (not run)

1. Existing Phase A baseline on disposable Bookworm with independent
   console, trusted inventory and SSH identity, private evidence and
   matching installed version. No production deployment.
2. On the same approved lab, collect each applicable diagnosis separately.
   Compare exact native observations; optional missing providers may
   legitimately give partial evidence. Do not equate partial with healthy
   or failed provider. Never install a second time provider just for CI.
3. On dedicated lab DNS/DHCP/time fixtures, test normal and negative
   conditions. No arbitrary public DNS or time server; no live lease
   solicitation/renewal from the toolbox. Manual client validation only
   on the approved isolated lab. Independent clock reference is separate.
4. Supported Pi hardware: compare AP state with independent console and
   authorized client-side evidence. Maintain isolation; no changes from
   toolbox. Root AP console-only rules continue to apply.
5. Two isolated lab paths and separately approved endpoints: observe both
   before, during and after a link fault manually induced by the operator
   with console access. No automatic disconnection, failover or repair.
   Record each result, not a combined availability verdict. A failed
   bound TCP probe yields unknown verification, not physical fault
   attribution; two successes alone do not prove physical independence.
6. Measure resources, check privacy, output/time limits, failure evidence,
   target config before/after, and negative SSH/identity cases. Repeat
   relevant cases on Debian 13, Rocky, openSUSE and supported Pi only
   before claiming those platforms. See LAB-ACCEPTANCE.md for private
   record format and release gates.

## 0.32.8 regression and integration checks

The exact committed tcp_path_probe.py was copied into the development
container; Git blob SHA-1 bb8a19a0763eefa34a8bf7d8f055250ab5b707d8
matched. Actual isolated child-process probes on lo succeeded with
127.0.0.1 and ::1 (rc 0); a separately reserved non-listening port for
each address returned rc 4 with empty stdout/stderr. These are local
socket tests, not actual SSH, dual NIC, physical link or remote service
acceptance. Added CI regression tests check both address families,
explicit unknown verification on refusal and IPv6 success evidence.
Native tests skip if existing IPv6/binding prerequisites are absent;
a skip is not acceptance. No runtime logic or playbook bytes changed
in 0.32.8. No new packages or target changes. Local full checkout failed
due to GitHub DNS resolution, so codex-start.sh and the complete local
suite were not run.

## Development integration checklist

- [x] Compared the exact 0.32.7 baseline; no root or maintenance file changes.
- [x] Observed all three push workflows for 0.32.7 successful.
- [x] Documented concrete incident coverage, negative cases and evidence limits.
- [x] Preserved individual calls and diagnostic/verification separation.
- [ ] Observe all three 0.32.8 push workflows successful; review exact PR diff.
- [ ] Explicit merge decision; no automatic production release.
- [ ] Disposable Bookworm, real SSH, provider, hardware, dual-path and resource/privacy acceptance.
- [ ] Original full H18–H27 criteria, remaining translation review, Phase A acceptance gaps.

This is a scoped development integration review, not a line-by-line
independent security audit. No automatic merge or archive deletion.
After development integration approval, prioritize concrete Phase C
security-diagnosis scenarios without reintroducing a remediation engine.
