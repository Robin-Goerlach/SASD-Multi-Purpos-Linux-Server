# certctl 0.33.6 – certificate diagnostics

Separate read-only tool. No certificate issuance, renewal, key generation,
deployment, service reload or automatic trust changes. The root repository's
sasd_certificate.py remains responsible for controlled Pi-hole deployment.

    certctl inspect -g lab01 --file /etc/ssl/certs/lab.pem
    certctl expiry -g lab01 --file /etc/letsencrypt/live/lab.example/cert.pem
    certctl verify-expiry -g lab01 --file /etc/ssl/certs/lab.pem --minimum-days 30
    certctl tls -g lab01 --port 8443 --name lab.example --format json

The first three commands use fixed OpenSSL x509 metadata queries via Ansible.
Only explicit conventional certificate names in /etc/ssl/certs,
 /etc/pki/tls/certs and /etc/letsencrypt/live/NAME/cert.pem are accepted.
No traversal, arbitrary URLs, arbitrary flags, key output or PEM dump.
Trusted target filesystem/configuration required: this is lexical validation,
not a symlink-resolution sandbox. Use dedicated certificate-only files,
not combined private-key bundles. A symlink in a supported directory can
resolve elsewhere; administrator controls its target. OpenSSL reads the
first X.509 certificate, not the complete chain. No secret/key comparison.
The remote account must already have permission to read the selected file.
No sudo or automatic permission grants. Missing OpenSSL is an error.

inspect and expiry report metadata, SHA-256 fingerprint, UTC dates and
remaining seconds, using the controller clock. A completed query can
observe an expired or not-yet-valid certificate (exit 0). verify-expiry
asserts current date validity plus at least the requested remaining days
(default 30, range 0..3650; exit 7 if not met). No trust or name check in
file mode; trust_verified=false means not established by this query.

tls uses the controller Python standard library and its default CA store;
it connects to the selected inventory address only, at explicit --port
(default 443), with --name as expected TLS identity (default target address).
An explicit name does not override the connection destination. Chain and
identity validation are mandatory; no insecure fallback, no automatic CA
import, no client key, HTTP request or protocol-specific STARTTLS.
TLS failure, including expired/untrusted/mismatched peer certificates, is
reported without treating an unverified certificate as trusted. No
revocation/OCSP guarantee, cipher audit, or application-health verdict.
Private CAs must already be trusted by the controller. No arbitrary CA path
in this increment. TLS probe does not use SSH/Ansible or require remote Python,
but uses the same active inventory selection and non-root account contract.
It is a controller-perspective connection, not a target-perspective check.

Common scope flags before/after command, JSON output, exit codes and deadlines
apply. File queries have 20-second remote timeouts. TLS has a controller
deadline plus socket timeout. No automatic retries. Fingerprints, names and
errors can contain operational information; keep reports private.

Tests include malformed output, explicit path/identity checks, mocked CLI
and native OpenSSL metadata plus a loopback TLS handshake using disposable
certificates (including identity mismatch). No real remote cert files or
live SASD endpoints tested. Debian/Rocky/openSUSE SSH acceptance outstanding.

References:
- https://docs.openssl.org/3.0/man1/openssl-x509/
- https://docs.python.org/3.11/library/ssl.html


## 0.33.6 — expected deployed leaf certificate

Inspect the independently approved certificate-only file first and
compare its reported certificate.sha256 with the leaf actually served:

    certctl inspect -g lab01 --file /etc/ssl/certs/lab.pem --format json
    certctl tls -g lab01 --port 8443 --name lab.example --expect-sha256 <approved-64-hex-digits> --format json

Replace the entire placeholder (including angle brackets) with the
approved SHA-256 digest of the DER leaf certificate: exactly 64 hex
digits, upper/lowercase accepted, no separators or whitespace. Do not
derive trust solely from an unverified endpoint or an unapproved target
file. This is an explicit additional expected condition; no automatic
selection or retrieval of a file and no change to default trust.
The original file metadata and live TLS operations remain independent.
No connection on dry-run or invalid fingerprint. A successful trusted
handshake with a different leaf or a no-longer-current validity interval
returns exit 7 and verification_passed=false. A failed handshake gives
no fingerprint comparison (null), never an unverified fallback.
Successful exit 0 with this option requires trust/name validation,
the observed fingerprint matching and current validity on the controller
clock. Require explicit verification_passed=true as well as exit 0.
Pre-report errors may omit comparison fields. No fingerprint condition
is asserted when the option is omitted. Matching does not prove private
key storage, all load-balanced instances, revocation or application health.
Only one connection, no HTTP payload; normal TLS traffic/logs possible.
Private CA must already be in the controller's trust configuration.
