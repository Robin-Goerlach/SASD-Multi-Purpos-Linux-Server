# Phase B — network and infrastructure (0.32.0)

Development baseline: Phase A PR #2 merged at
1a467b4b9e6d5d8d151301d6c55dbc5150983194 after all three 0.31.13
push workflows passed. None of the seven maintenance candidates is
operationally accepted. Main is not a production deployment instruction.

The archived original planning establishes Phase B H18–H27 as network,
DNS/DHCP, time and Pi/infrastructure scope (conversation archive (2),
PDF pages 178, 251, 255). The full ten exact titles and scenario-level
Markdown remain unavailable. This is a proposed work sequence based on
the actual repository, not a reconstruction of missing H IDs.

## First concrete incident: route policy differs from main table

The existing diagnose/network/routes playbook collected main-table
IPv4/IPv6 routes and default-family rules only. That can miss routes
used by policy routing in a multi-interface host. Reuse the same
registered playbook and diagnostic runner:

    playbookctl run diagnose/network/routes lab01 -g --source-root . --confirm-diagnostic --format json

Run from the toolbox root with matching trusted checkout/installation,
one confirmed disposable target in sasd_targets and verified SSH identity.
No become. Four required fixed probes, each with existing 20-second
timeout, in order:

    ip -4 route show table all
    ip -6 route show table all
    ip -4 rule show
    ip -6 rule show

Sources: Debian Bookworm iproute2 man pages ip-route(8), ip-rule(8):
https://manpages.debian.org/bookworm/iproute2/ip-route.8.en.html
https://manpages.debian.org/bookworm/iproute2/ip-rule.8.en.html

All four commands completed locally on the development container.
This is not SSH, target Ansible or multi-table fixture acceptance.
The new reviewed hash replaces the old routes hash; mixing old installed
runner and new source (or vice versa) rejects dispatch. Existing
sasd-netctl routes/routes6 remain independently callable. No new CLI,
no extra runtime dependencies, no new catalog entries. Output labels and
scope change intentionally; consumers must update exact label expectations.

All observations describe only the current network namespace and
visible unicast route/policy evidence; they do not prove packet
reachability, other namespaces, all VRFs, multipath health, NAT or
firewall behavior. Empty successful output is an observation, not a
healthy verdict. Missing IPv6 support, permission errors, native
failure, warnings and timeout must not be interpreted as clean
configuration. Four probes may approach the default 90-second total
deadline on slow targets; existing controller output bounds remain.
Target-side output/resource bounds remain an open release gate.
Protect routing/address data outside Git. No route get, scan,
neighbor refresh, network configuration, firewall change or repair.

## Proposed lab acceptance (not executed)

| Case | Expected |
| --- | --- |
| Standard IPv4 and IPv6 tables | All four native observations agree with independent console |
| Separate policy route table and rule on disposable fixture | Additional table/rule visible, no route mutation |
| No matching policy rule or empty table | No inferred failure or health verdict |
| IPv6 unavailable, missing ip, permissions or timeout | Incomplete/failed diagnosis |
| Large tables or unexpected host | Existing output/target gates; no false completeness |
| Before/after configuration | No intentional configuration changes |

## Next useful work, provisional order

| Area | Existing tools | Gap |
| --- | --- | --- |
| Link and neighbors | interfaces, sasd-netctl statistics/errors/neighbors | distinguish observed counters from actual link failure |
| Route policy | routes, sasd-netctl routes/routes6 | initial improvement here; independent approved endpoint verification |
| DNS | dns-local, sasd-netctl dns, verifyctl dns | distinguish NSS/resolver and explicit server response |
| DHCP | listener/service diagnostics | provider-specific observation and lease evidence without solicit/renew |
| Time | time-sync, sasd-netctl time-sync | provider-specific offset and source evidence |
| Pi/AP | existing root infrastructure and hwctl | read-only AP/driver/forwarding evidence, no changes to root server |
| Independent checks | hostctl/verifyctl | explicit approved endpoint conditions, no automatic repair |

Console-only network change rules on inf01 remain binding. Continue
Phase A disposable Bookworm acceptance separately. No SCR dependency,
general decision engine, production execution or automatic failover.

## 0.32.1 — distinguish link, counters and cached neighbor state

0.32.0 passed all three push CI workflows. Extend the existing
diagnose/network/interfaces playbook instead of adding another CLI or
duplicating an incident playbook. Four required fixed probes:

    ip -brief link
    ip -brief address
    ip -details -statistics link show
    ip neigh show nud all

The first two output labels remain unchanged. The third replaces
ip -s link with explicit detailed output; the fourth adds neighbor
cache evidence (IPv4 ARP and IPv6 neighbor discovery, where supported).
The nud all filter includes none/noarp entries omitted by the default
show filter. No neighbor get, flush, active discovery, ARP solicitation,
ping, link changes or repair. The commands themselves request only
existing kernel data; normal network activity may continue independently.
All four commands returned zero locally in the development container.
This is not a native Ansible, SSH, multi-interface or physical-link
acceptance test. Bookworm-first target acceptance remains open.

Interpretation guidance (not automatic classification):
- Administrative UP and LOWER_UP/carrier convey different facts.
  NO-CARRIER can indicate a missing lower-layer link, but virtual,
  stacked and wireless devices need context. UNKNOWN is not a fault
  by itself. Details can show interface type, master and other link
  attributes; not a complete topology or cable diagnosis.
- RX/TX errors and drops are cumulative and may reset. One sample
  cannot establish a current error rate, fault cause or packet loss.
  For separate observations use the existing sasd-netctl statistics
  and errors; compare only the same interface identity, accounting for
  resets, replacement and the sampling interval. No automatic delta.
- REACHABLE is cached reachability evidence with a lifetime, not a
  service check. STALE is not failure; INCOMPLETE/FAILED are resolution
  hints. NOARP/PERMANENT may be intentional. Missing entries or an
  empty table do not prove disconnection. Cache evidence is not a
  complete neighbor inventory. Use an independently authorized endpoint
  check if actual reachability must be established.
- Current network namespace only; no complete VLAN, bridge, bonding,
  driver, wireless or redundant-path health verdict.

Documentation:
https://manpages.debian.org/bookworm/iproute2/ip.8.en.html
https://manpages.debian.org/bookworm/iproute2/ip-link.8.en.html
https://manpages.debian.org/bookworm/iproute2/ip-neighbour.8.en.html

The changed playbook digest requires matching installed runner and source.
Existing consumers must update the third label and expect the fourth.
Each query retains its 20-second timeout; four probes can approach the
90-second controller deadline. Target-side output and resource limits
remain open; controller report limits still apply. Keep MAC/IP addresses,
neighbor and topology evidence private. No added privilege or runtime
dependency.

### Proposed independent acceptance cases (not executed)

| Observation | Expected interpretation / test |
| --- | --- |
| Administratively down vs. up without carrier | Compare flags and independent console evidence; no automatic enable |
| Virtual/loopback interface with UNKNOWN state | No physical-link assumption |
| Existing RX/TX errors or drops | Native counters visible; no automatic current loss verdict |
| IPv4/IPv6 cached neighbors including stale/noarp | Compare against independent cache observation; no solicited traffic |
| Empty cache or failed neighbor resolution | Report observation, not absence of peers |
| Missing ip, failure, warning, timeout or excessive output | Existing diagnostic runner fails or marks incomplete |
| Before/after configuration | No intentional state change or cache flush |

Next: DNS incident analysis, separating configured resolver, NSS and
independently verified DNS response. No change to inf01, Phase A
maintenance approval or archive.
