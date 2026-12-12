"""Fixed local database probes; no SQL, credentials or arbitrary endpoints."""
DB_ENGINES = ("mariadb", "postgresql")
DB_BINARIES = ("mariadb", "mariadb-admin", "mariadbd", "psql", "pg_isready", "postgres")
DB_PROBE = r"""
import json, os, shutil, socket, subprocess, sys
command, engine, port = sys.argv[1:]
def emit(**data):
    print(json.dumps(data))
try:
    if command == "provider" and engine == "-" and port == "-":
        emit(installed={name: shutil.which(name) is not None for name in
             ("mariadb", "mariadb-admin", "mariadbd", "psql", "pg_isready", "postgres")})
    elif command in ("tcp", "ping") and engine in ("mariadb", "postgresql"):
        port = int(port)
        if not 1 <= port <= 65535:
            raise ValueError()
        if command == "tcp":
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=3):
                    emit(state="connected")
            except TimeoutError:
                emit(state="timeout")
            except OSError:
                emit(state="not_connected")
        else:
            binary = "pg_isready" if engine == "postgresql" else "mariadb-admin"
            executable = shutil.which(binary)
            if not executable:
                emit(state="unavailable")
            else:
                # A temporary empty HOME and an allowlisted environment
                # avoid reading normal client passwords and service settings.
                import tempfile
                with tempfile.TemporaryDirectory() as home:
                    env = {"PATH": os.defpath, "LC_ALL": "C", "HOME": home,
                           "PGPASSFILE": "/dev/null", "PGSERVICEFILE": "/dev/null",
                           "PGSYSCONFDIR": home, "PGGSSENCMODE": "disable"}
                    if engine == "postgresql":
                        args = ["-q", "-h", "127.0.0.1", "-p", str(port), "-t", "3"]
                    else:
                        args = ["--no-defaults", "--protocol=tcp", "--host=127.0.0.1",
                                "--port="+str(port), "--connect-timeout=3", "--skip-password",
                                "ping"]
                    try:
                        run = subprocess.run([executable, *args], env=env, cwd=home,
                                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                             stderr=subprocess.DEVNULL, timeout=5)
                        emit(state="observed", native_rc=run.returncode)
                    except subprocess.TimeoutExpired:
                        emit(state="timeout")
    else:
        raise ValueError()
except (OSError, ValueError):
    raise SystemExit("Local database query unavailable.")
"""
