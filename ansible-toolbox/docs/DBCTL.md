# dbctl 0.20.0 – database diagnostics via native Ansible ad-hoc

    dbctl provider -g lab01
    dbctl status -g lab01 --unit mariadb.service
    dbctl status -g lab01 --unit postgresql@15-main.service
    dbctl tcp -g lab01 --engine mariadb --port 3306
    dbctl ping -g lab01 --engine postgresql --port 5432
    dbctl errors -g lab01 --unit mariadb.service

Examples only. Confirm actual unit and port. One exact active inventory host,
no additional Python library or database SDK. Provider tests PATH, not
package completeness. Status reuses svcctl; PostgreSQL umbrella service
may be active even if an individual cluster is not. Errors reuses journal
parsing with bounded current-boot warnings/errors. Logs can contain secrets.

TCP and ping use only 127.0.0.1 on the Ansible target, explicit port and
engine. Socket-only installations or other bind addresses are not covered.
TCP establishes a connection, not database protocol identity. Ping uses
pg_isready or mariadb-admin, not a SQL statement or authenticated query.
PostgreSQL exit 0 means accepting connections, 1 rejecting, 2 no response,
3 no attempt. MariaDB ping exit 0 can occur even for access denied: it
means reported liveness, never authentication success. Client settings and
native return codes remain version-dependent. Temporary empty HOME,
allowlisted environment, no client defaults for MariaDB, no stored
PostgreSQL password/service files, no caller password or username; raw
client output suppressed. Ordinary failed connection/authentication
attempts can appear in server logs or counters. No retries. Use sparingly
and only on authorized services. No intentional database writes or login
with a supplied credential. Missing client is not_supported (5); timeout
6, negative/failed readiness 7. A successful native observation is not
proof of application/database health.

Connections, database sizes, locks, replication, actual SQL functionality
and socket-only endpoints require a later explicitly authorized provider
and minimum-privilege credential design. No arbitrary SQL, password in
inventory, automatic grants, package installation or database changes.
Tests use fake native clients, local loopback socket and local Ansible
provider discovery; real MariaDB/PostgreSQL and SSH acceptance outstanding.

References:
https://www.postgresql.org/docs/current/app-pg-isready.html
https://mariadb.com/docs/server/clients-and-utilities/administrative-tools/mariadb-admin
