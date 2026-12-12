# containerctl 0.17.0 – Docker and Podman via Ansible ad-hoc

One explicit active inventory host; no alternate remote framework. Only the
target needs an installed engine CLI and existing access. No Docker SDK,
Podman SDK, Galaxy collection or additional Python package.

    containerctl provider -g lab01
    containerctl list -g lab01 --engine docker
    containerctl -g images lab01 --engine podman
    containerctl status lab01 -g --engine docker --container FULL-ID

Replace FULL-ID with a complete 64-character lowercase ID from list.
Commands: provider, list, status, health, resources, images, storage,
volumes, networks, restart-count. All except provider require explicit
--engine docker|podman (no auto fallback); status, health, resources and
restart-count additionally require --container FULL-ID. Names, shortened
IDs and arbitrary engine options are not accepted. Provider only detects
client executables; installed does not imply accessible daemon.

Docker is restricted to the target's standard local Unix socket.
Podman uses --remote=false and the current SSH account's local store
(typically rootless). No arbitrary URI, remote context, alternate user,
automatic elevation, package installation or daemon changes. The helper
does not inherit DOCKER_HOST/DOCKER_CONTEXT/CONTAINER_HOST. Trusted target
CLI, PATH, home and engine configuration are required. Podman may perform
ordinary local initialization/locking; read-only here means no intentional
container lifecycle/configuration changes, not zero side effects.
Docker socket access can confer root-equivalent rights; NEVER add the
diagnostic account to docker or grant broad socket access just for this
tool. Use an existing appropriately restricted access arrangement or
accept a failed probe. Rootless Podman observations cover only that account.

Fixed commands: ps, container inspect with selected field templates, stats
--no-stream, images, system df, volume ls, network ls. No full inspect,
environment, command arguments, labels, healthcheck logs, mounts, volume
contents, image pulls, healthcheck execution, exec, prune, restart or
container creation. Go templates are constructed on the target to avoid
Ansible/Jinja interpretation. Native stderr is suppressed deliberately;
failure codes remain visible. Names and image references can still reveal
operational information; keep reports private. Storage summary may incur
significant I/O and uses native human units. Stats are one native sample,
not normalized rates; missing markers become null, no zero substitution.
Health status is observed only; an unhealthy container can return exit 0.
Absent health status is not_supported. Native compatibility can vary by
engine version, particularly Podman health templates and cgroups.

20-second remote deadline, internal engine timeout 15 seconds, default
controller 30 seconds; common scope and JSON options. 128 KiB captured
output limit after execution, 512 rows; temporary file size itself is not
hard-capped. Malformed or oversized output fails. No retry or orchestration.
Exit 5 missing client or unusable observation, 6 timeout, 7 query failure;
existing connection/inventory codes unchanged.

Tests use synthetic records and fake CLI executables plus a native local
Ansible provider-discovery call. No live engine or production SSH access.
Real Docker/Podman compatibility and permissions, including Bookworm's
Podman version and Rocky/openSUSE, remain lab acceptance tasks.

References:
- https://docs.docker.com/reference/cli/docker/container/stats/
- https://manpages.debian.org/bookworm/podman/podman-container-inspect.1.en.html
- https://docs.podman.io/en/v4.3/markdown/podman-stats.1.html
