"""Local-only invocation validation. Never call probe functions or executables.

The CLI parser establishes the registered command and required arguments.
Use the existing pure operation-spec validators where possible. Dynamic
provider selection and all target observations remain deliberately unknown.
"""
from . import remote
from .inventory import require

BASE = {"command", "host", "timeout", "dry_run", "scope", "inventory", "profile",
        "provider", "format"}

def validate(namespace, command, target, args):
    """Validate static parameters; return only a descriptive preview."""
    params = {key: value for key, value in vars(args).items() if key not in BASE}
    def take(name, default=None):
        return params.pop(name, default)
    def spec(operation, **kwargs):
        remote.operation_spec(operation, **kwargs)
    operation = namespace + "." + command
    perspective = "target"
    if namespace == "host":
        if command in {"dns", "tcp", "reachability", "ssh-check"}:
            perspective = "controller"
        else:
            spec(command)
    elif namespace == "disk":
        spec(operation, device=take("device"))
    elif namespace == "service":
        spec(operation, unit=take("unit"))
    elif namespace == "network":
        spec(operation, query_name=take("name"))
    elif namespace == "log":
        spec(operation, unit=take("unit"), boot_index=take("boot_index"))
    elif namespace == "package":
        # Provider is only determined on a real target. APT architecture
        # suffixes are checked against the selected provider at execution.
        package = take("package")
        if package is not None:
            require(remote.PACKAGE_NAME.fullmatch(package), "Exact package name required.")
        spec("package.manager")
    elif namespace == "certificate":
        from .certctl import endpoint_identity, expected_fingerprint
        if command == "tls":
            port = take("port")
            require(type(port) is int and 1 <= port <= 65535, "Invalid TLS port.")
            name = take("name")
            endpoint_identity(name if name is not None else target["address"])
            expected = take("expect_sha256")
            if expected is not None:
                expected_fingerprint(expected)
            perspective = "controller"
        else:
            spec("certificate.inspect", certificate_path=take("file"))
            minimum = take("minimum_days")
            require(minimum is None or 0 <= minimum <= 3650, "Minimum days must be 0..3650.")
            perspective = "target-file/controller-clock"
    elif namespace == "backup":
        from .backup_evidence import token
        job, hours = take("job"), take("max_hours")
        require(job is None or token(job), "Invalid backup job ID.")
        require(hours is None or 1 <= hours <= 87600, "Maximum hours must be 1..87600.")
        spec("backup.evidence")
    elif namespace == "vm":
        spec(operation, vm_name=take("vm"))
    elif namespace == "container":
        spec(operation, engine=take("engine"), container_id=take("container"))
    elif namespace == "dns":
        name, server, kind = take("name"), take("server"), take("kind")
        if command == "lookup":
            spec("network.dns", query_name=name)
        elif command == "pihole-status":
            spec("service.status", unit="pihole-FTL.service")
        else:
            spec(operation, query_name=name, dns_server=server, record_type=kind)
    elif namespace == "dhcp":
        if command == "status":
            spec("service.status", unit="sasd-dhcp.service")
        else:
            spec(operation)
    elif namespace == "web":
        unit, binary = take("unit"), take("binary")
        if command in {"status", "php-status", "errors"}:
            require(isinstance(unit, str) and remote.WEB_UNIT.fullmatch(unit),
                    "Exact supported web/PHP service unit required.")
            if command == "status":
                require(unit in {"apache2.service", "httpd.service", "nginx.service"}, "Select a web server unit.")
            if command == "php-status":
                require(unit.startswith("php"), "Select a PHP-FPM service unit.")
            spec("web.errors" if command == "errors" else "service.status", unit=unit)
        else:
            spec("web.version" if command == "php-version" else operation, web_binary=binary)
    elif namespace == "db":
        unit, engine, port = take("unit"), take("engine"), take("port")
        if command in {"status", "errors"}:
            require(isinstance(unit, str) and remote.DB_UNIT.fullmatch(unit),
                    "Exact supported database unit required.")
            spec("db.errors" if command == "errors" else "service.status", unit=unit)
        else:
            spec(operation, db_engine=engine, db_port=port)
    elif namespace == "raid":
        from .raidctl import ARRAY_NAME
        array = take("array")
        require(array is None or isinstance(array, str) and ARRAY_NAME.fullmatch(array),
                "Select an exact MD kernel name.")
        spec("raid.observe")
    elif namespace == "lvm":
        from .lvmctl import BACKENDS
        spec("lvm." + BACKENDS[command])
    elif namespace == "cgroup":
        spec(operation, cgroup=take("group"))
    elif namespace == "verify":
        from . import verifyctl, certctl
        if command in {"tcp", "http", "https"}:
            verifyctl.port_number(take("port"))
            if command == "tcp":
                verifyctl.tcp_path_parameters(target, take("source_address"), take("interface"))
            else:
                require(verifyctl.exact_path(take("path")), "Use a simple absolute path.")
                expected = take("expect_status")
                require(type(expected) is int and 200 <= expected <= 599, "Expected HTTP status must be 200..599.")
                name = take("name")
                certctl.endpoint_identity(name if name is not None else target["address"])
            perspective = "controller"
        elif command == "dns":
            name, server, kind = take("name"), take("server"), take("kind")
            verifyctl.dns_expectation(kind, take("expect_address"))
            spec("dns.records", query_name=name, dns_server=server, record_type=kind)
        elif command == "service":
            spec("service.verify", unit=take("unit"))
        elif command == "database":
            spec("db.ping", db_engine=take("engine"), db_port=take("port"))
        elif command == "filesystem":
            require(verifyctl.exact_path(take("mount")), "Use exact simple absolute local mount path.")
            minimum = take("min_available_bytes")
            require(type(minimum) is int and 0 <= minimum < 1<<64, "Invalid minimum available bytes.")
            spec("disk.usage")
        elif command == "certificate":
            minimum = take("minimum_days")
            require(type(minimum) is int and 0 <= minimum <= 3650, "Minimum days must be 0..3650.")
            spec("certificate.inspect", certificate_path=take("file"))
            perspective = "target-file/controller-clock"
        else:
            raise remote.RemoteError("No preview validator for verification operation.")
    elif namespace in {"cpu", "memory", "process"}:
        spec(operation)
    elif namespace in {"security", "hardware"}:
        # These existing CLI families have no operation-specific arguments.
        # Some reuse other diagnostic backends; do not perform discovery.
        pass
    else:
        raise remote.RemoteError("No local preview validator for this tool.")
    # Fail closed if a future CLI introduces a parameter not yet validated.
    if params:
        raise remote.RemoteError("Preview does not cover all declared operation parameters.")
    return {"status": "planned", "exit_code": 0, "perspective": perspective,
            "data": {"local_validation_passed": True, "verification_passed": None,
                     "target_readiness": "not_checked", "timeout_seconds": args.timeout},
            "note": "Local preview only: no executable, network request, target probe or remote change."}
