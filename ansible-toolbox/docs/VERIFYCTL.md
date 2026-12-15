# verifyctl 0.24.0 – explicit verification conditions

One selected inventory host, one probe, no mutation or repair, no retries,
scheduler or policy engine. Use after a separately approved maintenance
operation. The caller defines the expectation.

    verifyctl tcp -g lab01 --port 22
    verifyctl http -g lab01 --port 80 --path /health --expect-status 200
    verifyctl https -g lab01 --port 443 --name lab.example --path /health --expect-status 200
    verifyctl dns -g lab01 --server 192.0.2.53 --name lab.example --type A --expect-address 192.0.2.10
    verifyctl service -g lab01 --unit apache2.service
    verifyctl database -g lab01 --engine postgresql --port 5432
    verifyctl filesystem -g lab01 --mount / --min-available-bytes 1073741824
    verifyctl certificate -g lab01 --file /etc/ssl/certs/example.pem --minimum-days 30

All example endpoints/units are placeholders. TCP/HTTP/HTTPS observe the
controller's network perspective; no Ansible for these local network checks.
Connection address comes from selected inventory, port explicit. Optional
name controls Host/SNI and identity, never destination. DNS names in
inventory use controller resolution; no IP pinning beyond that. HTTP GET
only to explicit simple path, no query strings, credentials, cookies,
redirect following, proxy environment or arbitrary headers. A GET can
generate application logs or other site-specific side effects; use only
an authorized read-only endpoint. Expected status is explicit 200..599.
Only status is checked, not body, response headers, authentication or
application transaction. HTTPS validates chain and name on the same
connection using controller system trust, no insecure mode. Revocation
not checked. One bounded child process, controller deadline; no output
of headers or body. Connection timeouts 5 s; controller timeout 1..120 s.

DNS uses existing target-side dnsctl direct dig query. Explicit server IP,
A or AAAA and one to 32 expected addresses (repeat --expect-address).
NOERROR and exact set at requested owner required; extra same-owner
addresses fail. No CNAME traversal, search suffix, DNSSEC validation or
proof of resolver trust. Other RCODE is mismatch, truncated/unavailable
reply is failure. Query may generate normal network logs/cache effects.

Service reuses svcctl verify (loaded/active, not application health).
Database reuses dbctl ping (target loopback native readiness/liveness;
no authenticated SQL; MariaDB ping may succeed despite access denied).
Filesystem uses existing GNU df --local -P -B1 and an exact reported
mount. Requires one unambiguous row, simple supported paths and numeric
capacity. Unsupported/ambiguous formatting fails; no inference from
nearest parent mount, no remote filesystem check, no inode threshold.
Available bytes reflect df for the remote account. Certificate reuses
certctl verify-expiry on a supported public certificate path and
controller clock; does not establish trust or live deployment.

data.verification_passed true = specified condition observed; false =
observed mismatch; null = observation not established. A failure before
a report is built (inventory/arguments/parser/deadline) can omit the
field entirely; callers must require both exit 0 and explicit true.
Exit 7 for mismatch, existing transport/prerequisite/timeout codes
preserved. Distinguish perspective and condition; no universal health
verdict. No automatic retries, mutation, credential handling or policy.
Local tests use disposable HTTP/TLS loopback servers and synthetic
remote reports. No live production endpoint, actual SSH or end-to-end
recovery acceptance. Existing certctl/dnsctl/dbctl/svcctl/diskctl
remain the diagnostic sources.

## 0.31.3 state versus protocol verification

A successful service state check must not override a failing HTTP/TLS/DNS
or other independently requested condition. The tests now combine a synthetic
active service state with a real disposable loopback HTTP mismatch and cover
inactive, failed and unavailable service observations. See
[Phase A service evidence](PHASE-A-SERVICE-VERIFICATION.md). No aggregation,
retry or automatic recovery is introduced.

## 0.32.7 — explicitly bound TCP verification

Existing verifyctl tcp accepts optional --source-address and --interface
together. No new CLI, command ID or mandatory package. The selected
inventory address must be a literal IPv4/IPv6 address of the same family
as the explicit source; no DNS names, scope IDs, link-local, multicast,
unspecified, IPv4-mapped IPv6 or all-ones IPv4 broadcast addresses. Exact
conventional Linux interface names (1–15 ASCII characters) only.

    verifyctl tcp -g lab-bus-a --port 22 --source-address 192.0.2.20 --interface enp1s0 --format json
    verifyctl tcp -g lab-bus-b --port 22 --source-address 198.51.100.20 --interface enp2s0 --format json

Documentation addresses and interface names only; inventory entries
must designate explicitly authorized endpoint IPs on the intended paths.
The execution perspective is the controller's current network namespace.
The child uses Linux SO_BINDTODEVICE and reads it back before connect,
binds the source IP, attempts one TCP connection, then verifies the
socket's actual local/peer addresses, destination port and device
binding again. No unbound fallback, DNS lookup, shell, SSH, payload,
protocol authentication or application verification. Normal TCP traffic
and server logs are possible. Existing permission is required; do not
grant root, sudo or CAP_NET_RAW just to pass the check. Unsupported or
denied source/device binding returns 5; failed connection 4; timeout 6;
malformed/inconsistent evidence 7. The existing bounded controller runner
and a 5-second socket timeout apply. A failed connection is not proof
the physical path is down; verification_passed is null on unavailable
evidence (or omitted on pre-report errors). Require process and result
exit 0, status ok, exact endpoint/condition and data.verification_passed
true. No change to unbound TCP behavior. --dry-run validates the argument
pair and addresses locally but never opens sockets or checks actual
device existence/permissions. No claim that a source belongs to a
specific NIC, that physical switches/cables are independent, that both
directions take a particular path or that an IP endpoint identifies the
same service/host. A local, virtual, tunneled or routed path can satisfy
the socket condition. No simultaneous multi-host check, failover or
routing change. See PHASE-B-NETWORK.md for lab acceptance.

Linux socket documentation:
https://man7.org/linux/man-pages/man7/socket.7.html
