# dnsctl and dhcpctl 0.18.0 – Ansible ad-hoc diagnostics

Controller-side wrappers, no DNS/DHCP configuration change, lease release,
renewal, cache clearing, Pi-hole API credentials or automated repair.

    dnsctl lookup -g lab01 --name lab.example
    dnsctl records -g lab01 --name lab.example --server 192.0.2.53 --type AAAA
    dnsctl reverse -g lab01 --address 192.0.2.10 --server 192.0.2.53
    dnsctl dnssec -g lab01 --name lab.example --server 192.0.2.53
    dnsctl pihole-status -g lab01

All examples are placeholders. lookup reuses target-side NSS/getent; it
may use hosts files or cache. server, records, reverse, dnssec and latency
use fixed dig options with one explicit literal server IP, absolute query
name, allowlisted type (default A; reverse fixed PTR), -r to ignore ~/.digrc,
no search suffix, 3-second query timeout and one configured try. No
AXFR/IXFR, arbitrary options, discovery or public default resolver. DNS
traffic originates on the selected Ansible host and can generate ordinary
resolver logs/cache changes. Use only authorized names and DNS servers.
dig is optional (Debian bind9-dnsutils/dnsutils), no automatic installation.
NXDOMAIN, SERVFAIL or REFUSED can be completed observations (exit 0);
inspect rcode and answers. Truncated/malformed replies are errors. DNSSEC
requests DNSSEC records; AD is a server assertion, not independent
validation. Latency is one native sample. pihole-status reuses svcctl for
pihole-FTL.service, no functional/configuration verdict. Cross-server
comparison and independent validation deferred.

    dhcpctl status -g lab01
    dhcpctl pool -g lab01 --format json
    dhcpctl leases -g lab01
    dhcpctl conflicts -g lab01

First DHCP provider is the existing SASD AP dnsmasq IPv4 configuration,
not generic Kea/ISC DHCP/Pi-hole DHCP. status reuses svcctl for
sasd-dhcp.service; errors uses bounded current-boot journal warning/error
messages for that unit. Other queries use /etc/sasd-ap/dnsmasq.conf and
/var/lib/sasd-ap/dnsmasq.leases as applicable. No arbitrary paths. Regular
files, no final symlink, bounded reads, detect some concurrent changes.
Not a transactional snapshot or full ancestry audit. Existing read access
required; do not broaden permissions. Missing file is an error.

Pool reader accepts the known single IPv4 12h SASD rendered range,
interface, lease path and explicit isolated-AP router/DNS options. It
rejects missing required directives, unknown or duplicate options, includes,
extra ranges and unsupported profiles rather than assuming defaults.
It estimates unique active recorded addresses in the configured range;
0 expiry means infinite, others use epoch seconds and target clock.
Addresses without an active record are NOT necessarily available. On-disk
configuration is not effective daemon state. No DHCP packet exchange, ARP
probe or scanning. conflicts reports duplicate active records, not live IP
conflicts. expired only shows records still present. interfaces shows
configured interface, not socket binding. File probe omits MAC addresses,
client IDs and hostnames; journal messages may still contain these and
other sensitive information. Protect output.

Common scope switches, one active target, non-root SSH, native Ansible,
controller deadline default 30 s, remote 20 s, JSON results and common
exit codes. No new Python dependencies. Tests: synthetic dig responses,
temporary DHCP files, native local Ansible NSS for localhost only. Real
DNS/DHCP/Pi-hole integration, actual read permissions and distribution
acceptance remain open.
References: https://bind9.readthedocs.io/en/stable/manpages.html and
../../docs/PIHOLE.md.

## 0.32.2 DNS incident sequence

Use the existing dns-local playbook for local configuration and resolver
runtime evidence, then dnsctl lookup for one approved NSS name, dnsctl
records for one explicit server, and verifyctl dns for an expected exact
address set. These are separate observations, not an automatic decision
or repair chain. See PHASE-B-NETWORK.md for examples and limitations.

## 0.32.3 DHCP configuration and lease evidence

pool/interfaces now include configured_dhcp_options: explicit suppression
of router option, zero or one configured DNS server, bind-interfaces,
authoritative mode and 43200-second lease duration. Only the exact SASD
rendered profile family is supported; missing DNS suppression/address,
nonempty router option, tagged/unknown options and extra DNS servers
reject. An explicit DNS address must be a nonzero usable host address
inside the pool subnet; the parser cannot prove that it is the actual
AP address. client_options_verified is always false. No live packet
observation or effective daemon configuration claim. pool additionally
reports the number of distinct active recorded addresses outside the pool,
distinct duplicate active addresses (including outside the pool), expired
rows and infinite rows. Existing occupancy remains unique in-range active
addresses, not actual availability. These are additive public JSON fields;
unsupported configurations previously tolerated may now reject. Raw lease
identifiers remain omitted. See PHASE-B-NETWORK.md.
