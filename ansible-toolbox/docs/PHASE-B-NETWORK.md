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

## 0.32.2 — local resolver configuration is not a DNS response

0.32.1 passed all three push workflows. The existing dns-local playbook
now observes the following in a fixed order (20-second command deadlines):

    stat -c '%N' -- /etc/resolv.conf
    cat /etc/resolv.conf
    grep -E '^[[:blank:]]*hosts[[:blank:]]*:' /etc/nsswitch.conf
    resolvectl status

The stat query describes the path itself, including an immediate symlink
target, not all symlink hops or the configuration owner. The cat query
reads the resolved file. Both are required observations. The NSS query
prints only matching hosts policy lines (optional: no match can mean
implicit libc defaults). It is not a full parser or proof of the effective
NSS policy. The optional resolvectl status reports systemd-resolved
runtime settings, including per-link resolver information when supported.
Missing resolvectl, inactive systemd-resolved, absent hosts line, errors
or warnings produce incomplete/partial evidence according to the existing
runner; do not conclude DNS is broken merely because a provider is absent.
No new provider dependency, no privileges or repair commands.

The previous implicit getent hosts localhost probe is removed: localhost
can resolve without a functioning DNS server and some NSS configurations
may generate traffic even for it. No explicit name lookup is performed by
the playbook. It does not read the whole hosts file, flush caches, renew
leases, write resolv.conf or automatically contact a public DNS server.
Existing SSH connection/normal background service activity is separate
from the probe operations. Local path/configuration observations are
sequential, not an atomic snapshot. Trusted ordinary local configuration
files are assumed; the existing target-side output/resource and special
file/path concerns remain open. No automatic symlink/path repair.

The first three native commands completed with rc 0 in the local
development container. resolvectl is not installed there; no runtime
resolved observation or real DNS query was performed. No Ansible or
SSH target execution. Bookworm-first acceptance remains open.

### Separately callable diagnosis and verification

Examples below are placeholders, not actual SASD endpoints. Run only on
a confirmed disposable target with independently verified SSH identity.
Replace the name, server and expected address with explicitly authorized
values. Use matching trusted source/installed runner.

    playbookctl run diagnose/network/dns-local lab01 -g --source-root . --confirm-diagnostic --format json
    dnsctl lookup -g lab01 --name lab.example
    dnsctl records -g lab01 --name lab.example --server 192.0.2.53 --type A
    verifyctl dns -g lab01 --server 192.0.2.53 --name lab.example --type A --expect-address 192.0.2.10

These are independent calls. A successful lookup may come from hosts
or cache rather than DNS. A direct server response is not a proof of
resolver trust or upstream connectivity. NXDOMAIN/SERVFAIL/REFUSED are
distinct DNS observations; a timeout is not NXDOMAIN. A valid response
with the wrong expected address is a verification mismatch. Require
verifyctl exit 0 AND explicit data.verification_passed=true for the
specified direct DNS condition. No CNAME traversal in that verification.
The existing Pi-hole status check is service state only, not a DNS test.
Never infer a unique cause just from differing results. Active NSS and
DNS queries can generate ordinary logs/cache effects; use approved
names and servers only. No automatic fallback or retries added.

A loopback stub such as 127.0.0.53 is not by itself a misconfiguration.
On systemd-resolved, upstream servers and routing domains can differ by
interface. That matters for the proposed redundant SASD infrastructure.
Use the runtime observation where available, not only resolv.conf.
See root docs/PIHOLE.md for the separate AP/Pi-hole design; none of those
example addresses is an automatic test destination.

References:
https://manpages.debian.org/bookworm/systemd-resolved/systemd-resolved.8.en.html
https://manpages.debian.org/bookworm/systemd-resolved/resolvectl.1.en.html
https://manpages.debian.org/bookworm/libnss-resolve/nss-resolve.8.en.html

### Proposed acceptance (not executed)

| Scenario | Expected evidence |
| --- | --- |
| Regular resolv.conf and no systemd-resolved | File/path observed; optional provider unavailable, not DNS failure |
| Stub symlink with per-link DNS | Path target and runtime link settings visible; compare independently |
| NSS files before DNS or NSS action rule | Matching hosts policy visible; no automatic effective-order inference |
| Absent hosts line or unavailable NSS file | Partial evidence, no implicit defaults inferred |
| Broken resolver symlink or unreadable file | Required query failure |
| Approved direct answer differs from expected address | Independent verifyctl mismatch |
| Approved NXDOMAIN vs SERVFAIL vs timeout | Distinct diagnostic outcomes, no automatic repair |
| Missing tool, warnings, excessive output, wrong target | Existing runner gates and incomplete/failed status |

The reviewed hash and output labels change intentionally: old
getent hosts localhost is no longer reported. No catalog-count or
CLI change. Keep resolver/search domains and IP evidence outside Git.
Next: DHCP provider-specific diagnosis, without active solicit/renew.

## 0.32.3 — DHCP configuration and lease evidence

0.32.2 passed all three push workflows. Reuse dhcpctl rather than expose
raw leases through a new playbook. The root sasd_ap.py renderer provides
the exact supported profile: dnsmasq port=0, one interface,
bind-interfaces, dhcp-authoritative, one IPv4 range with 12h leases,
explicit empty router option, empty DNS-server option or one IPv4 DNS
server, and the fixed SASD leasefile. dnsmasq normally supplies default
router/DNS options; explicit empty options suppress those defaults
(see Debian Bookworm dnsmasq(8):
https://manpages.debian.org/bookworm/dnsmasq-base/dnsmasq.8.en.html).
Missing options must therefore not be treated as intentional suppression.

The reader previously ignored every dhcp-option line. Now it requires
the known profile directives and two exact named options; no router
value, tagged options, includes, duplicate or arbitrary options, or
multiple DNS addresses. DNS address must be a usable nonzero host address
inside the configured subnet, not proof of actual AP address. A config
outside this profile fails as unsupported; this is not a generic dnsmasq
syntax checker or an effective configuration audit. An isolated AP with
no DNS or gateway may be entirely intentional. No raw config or client
identifiers in results. File reads remain bounded; compare ctime as well
as mtime and size to detect some concurrent changes. Not atomic, not
a full path/namespace audit. Strict controller evidence validation
rejects duplicate JSON keys and inconsistent option fields.

Existing pool and interfaces commands return additive option evidence:
configured_dhcp_options (router_suppressed, dns_servers, bind_interfaces,
authoritative, lease_seconds), client_options_verified=false. Pool adds
recorded_active_addresses_outside_pool, recorded_duplicate_active_addresses,
recorded_expired_rows and recorded_infinite_rows. Counts are based on
the target clock and observed lease file, not active network clients.
Pool occupancy still counts distinct nonexpired in-range addresses.
Actual available addresses remains null even at 100% recorded occupancy.
Duplicate active records are not proof of a real address collision.
No DHCP client solicit/renew/release, packet capture, scans, edits,
daemon start, auto-install or privilege changes.

For a confirmed disposable target with existing non-root read access:

    dhcpctl status -g lab01
    dhcpctl interfaces -g lab01 --format json
    dhcpctl pool -g lab01 --format json
    dhcpctl conflicts -g lab01
    dhcpctl errors -g lab01
    playbookctl run diagnose/network/listeners lab01 -g --source-root . --confirm-diagnostic --format json

Compare configured interface and address to existing interfaces/routes
diagnostics and local UDP 67 socket evidence. A listener does not prove
that DHCP requests arrive or that the intended daemon responds. Socket
wildcards do not by themselves prove incorrect interface filtering.
Do not infer client options from disk config alone. Use a separately
authorized isolated test-client experiment for actual DHCP exchange
during lab acceptance, not automated by the toolbox. No gateway or DNS
option can be the expected SASD AP behavior; verify client expectations
independently. No change to root AP or Pi-hole configuration.

| Proposed lab case (not run) | Evidence expected |
| --- | --- |
| Isolated rendered profile | Empty configured DNS list, router suppressed |
| Pi-hole rendered profile | One configured DNS address; compare to actual AP |
| Missing/extra/duplicate option or unsupported provider | Reject; no configuration fix |
| 100% recorded occupancy | Actual available addresses remains unknown |
| Duplicate/out-of-range/expired/infinite lease records | Separate counts, no live conflict inference |
| Lease file absent or unreadable | pool fails; interfaces may still report config |
| Service inactive or socket present but no client lease | Separate state/socket/record evidence |
| Wrong target or permissions | Existing executor gates; no escalation |

New tests exercise the fixed reader against disposable temporary files
and validate synthetic result envelopes. No real DHCP traffic or
production/VM acceptance. Existing provider remains SASD AP dnsmasq
IPv4 only; Kea, ISC DHCP and Pi-hole DHCP not implemented here.
Next: time synchronization, distinguishing provider state from offset.

## 0.32.4 — time service status versus clock accuracy

0.32.3 passed all three push workflows. Extend the existing
diagnose/network/time-sync playbook; no new operation or CLI.
Four fixed commands, each with a 20-second timeout:

    date --iso-8601=seconds
    timedatectl status
    timedatectl timesync-status
    chronyc -n tracking

Only date is required. The first two commands are unchanged. The new
timesync-status query provides provider-specific runtime evidence for
systemd-timesyncd, including reported server, stratum, offset, delay
and poll state when available. It is a single status observation, not
--monitor. Chrony tracking retains the existing command with -n to
avoid reverse DNS lookups; it queries the local daemon (Unix command
socket or local loopback monitoring protocol), not an explicitly
selected upstream NTP server. It can report reference time, system
time correction, last/RMS offset, stratum, root delay/dispersion and
leap status. Exact fields depend on installed versions and runtime
state. No configured upstream address or name is inferred from absence.

The provider probes are intentionally optional. On a normal system
with only one provider, another provider may be missing or inactive,
causing the existing runner to return partial evidence (or timeout
where applicable). This is not a time-synchronization failure verdict.
A successful provider command can also report unsynchronized state.
Do not install a second time daemon to make the result complete.
Use existing sasd-netctl time-sync for the generic systemd indicators
and svcctl status for explicitly known service units. Keep observations
independent; no auto-detection/decision engine or new runtime dependency.

| Observation | Interpretation boundary |
| --- | --- |
| Local time and UTC offset | Target's own wall clock/time zone, not UTC accuracy |
| NTP enabled / service active | Service/configuration state, not synchronization accuracy |
| System clock synchronized | Reported indicator, not independently measured error |
| Timesyncd offset and delay | Provider's estimate from its time exchange |
| Chrony tracking correction/offset | Provider-estimated difference; not an external UTC measurement |
| Chrony reference time, leap state or root dispersion | Evidence for assessing freshness, synchronization and uncertainty |
| Provider absent/inaccessible | Missing evidence; no health conclusion |

For a confirmed disposable target with existing non-root read access,
matching installed version/checkout and verified SSH identity:

    playbookctl run diagnose/network/time-sync lab01 -g --source-root . --confirm-diagnostic --format json
    sasd-netctl time-sync -g lab01 --format json

No fixed NTP server, external time service, date setting, hwclock write,
set-ntp, makestep, restart or package installation. Queries themselves
request existing status; ordinary daemon synchronization and background
network activity can continue. Sequential samples do not form an atomic
snapshot. A simple subtraction of controller and remote wall-clock
timestamps includes transport/scheduling uncertainty; it does not
establish an accurate offset. Independent clock accuracy verification
with an authorized trusted reference and explicit tolerance remains open.
No automatic threshold, correction or clock-health verdict.

References for Bookworm command semantics:
https://manpages.debian.org/bookworm/systemd/timedatectl.1.en.html
https://manpages.debian.org/bookworm/chrony/chronyc.1.en.html
https://manpages.debian.org/bookworm/systemd-timesyncd/systemd-timesyncd.8.en.html

Local development container: date returned 0; both timedatectl queries
returned 1 (no successful runtime observation); chronyc returned 127
(unavailable). No live provider/Ansible/SSH acceptance. Regression tests
pin the exact four native commands, required/optional flags and runner
contract. The reviewed playbook hash and Chrony probe label change;
use a matching installed runner and source. Four bounded commands can
approach the 90-second total deadline. Controller output bounds retained;
target-side resource and privacy acceptance remains open. Keep time
source addresses and operational reports outside Git.

### Proposed acceptance (not executed)

| Case | Expected observation |
| --- | --- |
| Bookworm with timesyncd | Native provider evidence matches console; absent Chrony is partial evidence |
| Bookworm with Chrony | Tracking evidence matches console; absent timesyncd is partial evidence |
| Provider active but no valid synchronization | No inferred healthy clock |
| Stale reference, no server or elevated uncertainty | Interpret provider evidence; no automatic correction |
| Different time zones with same instant | No clock error inferred from display offset |
| Missing tool, denied access, warnings or timeout | Incomplete/failed evidence according to existing runner |
| Independently established inaccurate clock | Do not accept service state as proof of clock accuracy |
| Before/after configuration | No intentional time or provider change |

Next: Pi/WLAN diagnostics, reuse existing hardware/network tools and
root AP design without changing the infrastructure configuration.

## 0.32.5 — SASD AP unavailable: one independent diagnostic playbook

0.32.4 passed all three push workflows. Scope review: Phase B had
primarily refined existing commands/playbooks. This increment returns
to the original individually callable incident playbooks and scripts
rather than adding a new CLI or generic execution layer. The AP-specific
diagnosis is separate from the generic interfaces/routes playbooks and
from root sasd_ap.py deployment/status and sasd_health.py site checks.
No dependency on the separate SCR project.

New ID: diagnose/network/sasd-ap-status. From the trusted toolbox
checkout, on a confirmed disposable target with existing non-root read
access and verified SSH identity:

    playbookctl run diagnose/network/sasd-ap-status lab01 -g --source-root . --confirm-diagnostic --format json

The four required observations are fixed; no arbitrary interface,
path, command or systemd unit is supplied by the caller:

    iw dev
    iw list
    rfkill list wlan
    systemctl --no-pager --all show --property=Id,LoadState,ActiveState,SubState,Result,UnitFileState,Requires,BindsTo,After -- sasd-ap-firewall.service sasd-wlan-address.service sasd-hostapd.service sasd-dhcp.service sasd-sshd.service

The five exact unit names are from the existing root sasd_ap.py renderer.
The AP status command reads selected state and dependency properties,
not ExecStart, Environment, credentials or entire unit files. No
hostapd.conf, WPA PSK, passphrase, client list or lease file read.
iw dev may disclose existing SSID, MAC, channel and interface details;
iw list may return large PHY capability reports. Treat all output as
private; no commit of captured evidence. rfkill list wlan uses the
documented legacy human-readable format, not parsed into a machine
decision; the newer fixed-column output can be considered separately
if structured radio-block results are needed.

| Observation | Interpretation |
| --- | --- |
| iw dev has no interface | No interface observed, not proof hardware is absent |
| iw list reports AP mode | Driver advertises capability, not proof of usable AP/channel |
| Soft/hard block | Radio-block evidence, not permission to unblock |
| sasd-wlan-address/hostapd unit inactive or failed | Unit state and dependency evidence, not a unique cause |
| All five active | Service state only, not client association, DHCP or firewall verification |

All four commands are required for a completed diagnostic collection on
the intended SASD AP target. Missing tools, unit query failure, permissions,
timeout and warnings follow existing runner failure/partial rules. A
nonzero native status may suppress that probe's stdout in the runner;
use independent svcctl status for each unit if detailed evidence is needed.
Empty successful output is not interpreted as healthy. No automatic
fault classification or provider selection. No new runtime requirement
for the rest of the toolbox: iw and rfkill are prerequisites only for
this AP playbook (already listed in root AP installation instructions).
20-second timeouts per probe, existing controller report limits and
single-host guard; actual target-side output bounds remain a release
gate. An oversized PHY report may fail rather than be truncated as
complete. Bookworm-first; real Pi hardware and other platforms unverified.

Re-use separately when needed: hwctl info/firmware/throttling and
diagnose/hardware/kernel-errors for model, firmware, power and driver
evidence; diagnose/network/interfaces/routes/listeners and dhcpctl for
IP and socket/lease context; svcctl status/dependencies and logctl unit
for explicitly authorized service observations. A separate approved
client-side test is needed to demonstrate association, DHCP assignment,
SSH and DNS where intended. Never use a real WLAN outage to test
automatic recovery. No scanning, radio unblock, AP reconfiguration,
firmware load, service restart or network/firewall change; existing
console-only deployment/rollback rules stay binding.

References:
https://wireless.docs.kernel.org/en/latest/en/users/documentation/iw.html
https://manpages.debian.org/bookworm/rfkill/rfkill.8.en.html

### Proposed acceptance, not executed

| Case | Expected |
| --- | --- |
| Disposable supported Pi with configured AP | Four observations compare with independent console |
| Radio blocked / wrong mode | Visible state, no unblock or interface change |
| Missing wireless device / unsupported AP | Evidence only, no false health assertion |
| Missing or failed AP units | State or failed query; separate unit observations |
| Missing tool, denied permission, timeout, large report | Existing runner incomplete/failed |
| Active units but client cannot connect | No inferred AP success; separate client-side verification |
| Before/after configuration | No intentional changes |

The new exact-command/hash/catalog regression test and existing runner
tests exercise the contract, not actual Wi-Fi. Development container
does not provide iw, rfkill or Ansible, and PID 1 is not systemd; no
native AP query or SSH/hardware acceptance was run. No production changes.
Keep the next increments similarly narrow: a specific redundant-path
incident with independent observations, then explicit verification,
without creating a failover framework or additional CLI family.

## 0.32.6 — suspected failure of one redundant network path

0.32.5 passed all three push workflows. New standalone playbook:
diagnose/network/redundant-paths. Reuse fixed native read-only commands
from the interfaces/routes diagnoses and add optional kernel nexthop
objects in one incident-specific collection. No additional CLI, helper,
generic workflow or SCR dependency. The intended target is one
explicitly authorized host, not a simultaneous multi-host topology
measurement.

    playbookctl run diagnose/network/redundant-paths lab01 -g --source-root . --confirm-diagnostic --format json

    ip -details -statistics link show
    ip -4 route show table all
    ip -6 route show table all
    ip nexthop show

The first three are required, nexthop objects optional for older
kernels/iproute2. Each has the existing 20-second timeout; no implicit
become. The fourth can show separately managed nexthop IDs and groups,
including entries referenced by nhid routes. It is not a complete list
of every inline route nexthop, and a successful empty table is valid.
All four returned zero locally, with no stderr. The local nexthop table
was empty. No actual redundant-path hardware, bond or multipath failure
was exercised. No Ansible or SSH target execution.

For the proposed independent Main Bus A/B architecture, compare the
operator's expected distinct interface identities and subnets with the
separate interfaces and routes playbooks. Use their IP address and
IPv4/IPv6 policy-rule observations as needed: this incident collection
does not repeat every probe. For bonding, detailed link output may
show bond mode, member relationships, active member and monitor state,
depending on the kernel/driver. For ECMP, route and nexthop evidence may
show alternative candidates, not an actual flow's route or availability.
Do not conflate active-backup bonding (one logical interface) and two
independent routed subnets. No hardcoded real interface names, addresses,
gateways, topology or minimum number of links. No automatic interpretation.

| Observation | Interpretation boundary |
| --- | --- |
| One carrier absent | Link-level hint, not proof of which switch/cable failed |
| Two links up | Not proof of independent switches, paths or endpoint reachability |
| Bond with active member | Not proof a standby can take over |
| Multiple routes/nexthops | Configured path candidates, not current per-flow success |
| Empty nexthop object table | Inline routes may still exist |
| Counters changed | Compare the same interface over a known interval; no automatic loss estimate |
| Missing tool or provider evidence | Existing failure/partial/timeout result; no fallback mutation |

Source: Debian Bookworm ip-route(8), ip-nexthop(8) and Linux bonding
documentation:
https://manpages.debian.org/bookworm/iproute2/ip-route.8.en.html
https://manpages.debian.org/bookworm/iproute2/ip-nexthop.8.en.html
https://docs.kernel.org/networking/bonding.html

### Independent acceptance, not executed

| Case | Expected |
| --- | --- |
| Disposable host, two independently configured NICs | Compare local link/address/route and policy evidence with console |
| Disposable redundant link or lab bond, one link intentionally disconnected by operator | Observe remaining link/member and route state; no repair by playbook |
| Lab ECMP/nexthop group | Compare visible IDs, member candidates and route references with native console |
| No bond, empty nexthop table | No inferred redundancy or failure |
| Missing optional nexthop command, IPv6 failure or timeout | Existing incomplete/failure semantics |
| Controller loses management path | No report is not evidence that target is down |
| Before/after configuration | No intentional changes |

Use isolated test networks and console access; do not disconnect a real
administrative path. Test each independently authorized endpoint/path
from the intended vantage point. Existing verifyctl TCP/HTTP checks use
the controller's routing; they do not bind to a specified source
interface or demonstrate a particular backup path. A path-specific
measurement and explicit expected condition remain the next gap.
No route get, route changes, neighbor refresh, active scan, link-down,
bond-member change, failover or repair. The playbook observes only the
current namespace, sequentially, not atomically. No physical topology
or availability verdict; target-side resource/privacy acceptance remains
open. Protect IP/MAC addresses and topology evidence outside Git.

## 0.32.7 — independent TCP endpoint checks on selected controller devices

0.32.6 and subsequent translation-only commits passed CI. Keep the
redundant-paths diagnostic playbook unchanged. Add one narrowly scoped
Python probe to the existing verifyctl tcp command rather than a new
CLI, generic workflow or new playbook requiring arbitrary extra-vars.
The two optional parameters must be used together. See
[VERIFYCTL.md](VERIFYCTL.md) for precise requirements, result semantics,
and [German version](VERIFYCTL.de.md). No root privilege request.

Main Bus A/B example (illustrative reserved addresses, not SASD site
settings): configure two private active inventory aliases pointing to
the same intended remote service's separately authorized addresses,
one per bus. From a controller already configured for both subnets:

    verifyctl tcp -g lab-bus-a --port 22 --source-address 192.0.2.20 --interface enp1s0 --format json
    verifyctl tcp -g lab-bus-b --port 22 --source-address 198.51.100.20 --interface enp2s0 --format json

The operations run individually. They measure two socket conditions,
not automatic failover or simultaneous availability. The bound mode
requires literal same-family addresses and conventional interface names;
uses the kernel socket option and source bind without modifying host
configuration. A path binding cannot attest physical topology, source
address assignment, actual egress or return path on all routed/virtual
configurations, service identity or availability over time. Do not infer
that a bond member or a particular ECMP next hop carried a flow from a
successful bond/VRF/logical-device-bound connection. No route changes,
interface changes, packet capture, forced failover, arbitrary commands,
application payload or additional privileges. The ordinary unbound
verifyctl tcp operation is unchanged. For remote target-side vantage
points use an authorized controller on that network; this does not bind
the SSH connection used by other playbooks.

Local probe experiment: the isolated helper completed TCP connections
to a disposable loopback listener on lo as root and as nobody, with
observed peer address 127.0.0.1. A nonexistent device returned 5 with no
output, and the listener accepted no subsequent connection. This is
not a real redundant link, bond, physical failure or actual remote
acceptance. No Ansible or real SSH execution. Added tests cover native
loopback (conditional on existing binding permission), invalid preview
inputs, exact child dispatch, no fallback on binding failure, strict
result evidence including duplicate JSON keys, and no success on errors.
CI and hardware acceptance remain separate.

### Proposed lab acceptance (not executed)

| Case | Expected condition |
| --- | --- |
| Two isolated physical networks and two authorized endpoint addresses | Separate successful bound observations; verify topology separately |
| Operator disconnects one disposable lab link with console available | Test both independently; failed connection gives unknown verification, surviving path may still succeed |
| Restore lab link by operator | Re-run both separately; no automated action or retry |
| Two NICs on same switch or a virtual/bond device | No inferred physical independence from two successes |
| Wrong source or missing/denied device | Fail binding, never fall back to ordinary TCP |
| DNS alias, mismatched family, incomplete argument pair | Reject before connection |
| Refused or timed-out TCP | No successful verification, no physical fault attribution |
| Socket bound but service returns wrong application response | Separate application verification; TCP alone is insufficient |
| Loss of controller management path | No report is not evidence that target is down |
| Before/after network configuration | No intentional changes |

Use existing interfaces/routes/redundant-paths playbooks when investigating
a failed observation. For real physical path independence, compare
approved topology, switch ports and link evidence and run controlled
fault-injection only on a disposable lab, with an independent console.
No new runner or SCR integration. Next: consolidate Phase B scope,
documentation and acceptance gaps before merge; no production release.

## 0.32.8 — development integration review

See [Phase B integration review](PHASE-B-INTEGRATION-REVIEW.md) and [German version](PHASE-B-INTEGRATION-REVIEW.de.md) for the concrete incident matrix, exact CI baseline, local IPv4/IPv6 probe results and remaining lab gates. The 0.32.6 statement about unbound verification is historical: 0.32.7 introduced optional source/device binding for TCP only. No operational acceptance; review CI and exact PR diff before explicit development merge.
