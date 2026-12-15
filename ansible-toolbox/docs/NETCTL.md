# sasd-netctl 0.9.0 – read-only network diagnostics

The executable is deliberately named sasd-netctl, not netctl (an existing
Linux networking program). Uses the existing single-target Ansible executor,
strict SSH host-key checking, explicit non-root account and common inventory
scope switches. No new Python dependencies. No routing, DHCP, firewall,
interface, time or resolver changes. No scans or automated repairs.

Examples for an explicitly authorized test host already in the inventory:

    sasd-netctl interfaces -g lab01
    sasd-netctl -g routes lab01
    sasd-netctl routes6 lab01 -g --format json
    sasd-netctl dns -g lab01 --name localhost
    sasd-netctl forwarding -g lab01
    sasd-netctl firewall-status -g lab01

| Command | Native query / scope |
| --- | --- |
| interfaces | ip -j link show |
| addresses | ip -j address show |
| routes | ip -j -4 route show table all |
| routes6 | ip -j -6 route show table all |
| listeners | ss -H -lntu |
| connections | ss -H -ntu (non-listening sockets) |
| statistics | ip -j -s link show |
| errors | same statistics, extract RX/TX errors, dropped, packets |
| neighbors | ip -j neigh show, existing cache only |
| dns | getent ahosts, one explicit --name |
| dns-config | /etc/resolv.conf, not full resolver runtime state |
| forwarding | global net.ipv4.ip_forward and net.ipv6.conf.all.forwarding |
| bridges | ip -j link show type bridge |
| time-sync | timedatectl show selected NTP flags |
| firewall-status | nft -j list ruleset |

The DNS command resolves exactly one explicit ASCII DNS name (IDNA form
accepted) through target NSS, including hosts files, caches and search-domain
rules. It is not a direct authoritative DNS query, DNSSEC check or DHCP
test. A negative lookup is not automatically classified as NXDOMAIN. It may
generate an ordinary DNS query through the target's configured resolver.
No automatic external names or endpoints. Use only approved names.

Interface counters are cumulative and may reset. Missing counter values
are null, not zero. Drops/errors do not establish end-to-end packet loss.
IP/neighbor/bridge observations cover the account's current network namespace,
not every namespace or VRF context. Bridge listing is not a complete bridge
port/VLAN audit; routing tables alone do not establish packet reachability.
Global forwarding settings are not a complete per-interface/NAT/firewall
evaluation. Missing IPv6 sysctl is a failed/incomplete query, not "disabled".

Socket output is native numeric TCP/UDP text; no process arguments or
active remote scanning. Time-sync indicators come from systemd, not a
measured clock offset. nftables output can require privileges and is only
the visible nft ruleset, not legacy iptables or effective firewall assurance.
Never grant broad sudo/CAP_NET_ADMIN to make this read-only diagnostic work;
permission denied or missing nft remains an error. Empty/failed output is
not interpreted as an empty ruleset. Protect addresses, MACs, resolver
details, routes and firewall rules as sensitive operational data.

Target needs Python, GNU timeout/env, iproute2 and (as applicable) libc getent,
procps sysctl, systemd timedatectl and optional nftables. No auto-installation.
20-second target command deadlines and default 30-second controller deadline;
--timeout 1–120. Common JSON result/exit contract; native return codes remain
visible. JSON-native IP and nft outputs are validated and decoded. Scope flags
may appear before or after the operation. Exit 0 is probe completion, not a
network security or health verdict.

Existing network incident playbooks remain in place. These primitives can
be reused when consolidating them. DHCP pool, Pi-hole-specific checks, actual
DNS server/DNSSEC verification, per-interface forwarding, route policy,
WLAN, conntrack, bridge ports and end-to-end reachability are follow-up work.
No scheduler or monitoring integration.

CI tests fixed commands, malformed results, missing counters, bad targets
and names, permission errors and timeouts with fixtures. Native read-only
Ansible queries run on a disposable local runner with iproute2, including
only localhost for name resolution. No real SSH or elevated firewall
queries. Time synchronization and forwarding are fixture-tested only here;
Bookworm/Rocky/openSUSE and actual infrastructure acceptance remain open.


## 0.32.0 routing incident playbook

The existing routes playbook now aligns with the all-table route scope of
sasd-netctl routes/routes6 and adds explicit IPv4 and IPv6 rule observations.
See PHASE-B-NETWORK.md; no changes to the CLI or routing state.

## 0.32.1 link incident playbook

The existing interfaces playbook now requests detailed link statistics and
`ip neigh show nud all` (current cache only, including states omitted by the
normal default filter). The ad-hoc neighbors command remains unchanged.
Neither an empty cache nor a stale entry proves a network fault.

## 0.32.4 time incident playbook

The existing time-sync playbook adds `timedatectl timesync-status` and
uses `chronyc -n tracking` for the Chrony report without reverse lookups.
The ad-hoc `sasd-netctl time-sync` remains unchanged. Provider reports
are not independent clock measurements; see PHASE-B-NETWORK.md.
