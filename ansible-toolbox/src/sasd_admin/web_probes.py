"""Fixed target queries for installed web binaries and visible processes."""

WEB_BINARIES = ("apache2", "httpd", "nginx", "php", "php-fpm",
                "php-fpm8.2", "php-fpm8.3", "php-fpm8.4", "php-fpm8.5")
WEB_PROBE = r"""
import collections, json, os, re, shutil, subprocess, sys
bins = """ + repr(WEB_BINARIES) + r"""
command, binary = sys.argv[1:]
def emit(**data):
    print(json.dumps(data))
try:
    if command == "provider" and binary == "-":
        emit(installed={name: shutil.which(name) is not None for name in bins})
    elif command == "workers" and binary == "-":
        proc = subprocess.run(["ps", "-e", "-o", "comm="], stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=5)
        if proc.returncode or len(proc.stdout) > 262144:
            raise ValueError()
        counts = collections.Counter()
        for line in proc.stdout.decode("utf-8", errors="replace").splitlines():
            name = line.strip()
            if re.fullmatch(r"apache2|httpd|nginx|php-fpm(?:[0-9]+\.[0-9]+)?", name):
                counts[name] += 1
        emit(counts=dict(counts))
    elif command == "version" and binary in bins:
        executable = shutil.which(binary)
        if not executable:
            emit(unavailable=True)
        else:
            args = ["-n", "-v"] if binary.startswith("php") else ["-v"]
            run = subprocess.run([executable, *args], stdin=subprocess.DEVNULL,
                                 capture_output=True, timeout=5)
            if run.returncode or len(run.stdout) + len(run.stderr) > 8192:
                raise ValueError()
            # nginx -v writes to stderr. Only the matching version token
            # is returned; build options and raw diagnostic text are omitted.
            text = (run.stdout + b"\n" + run.stderr).decode("utf-8", errors="replace")
            pattern = (r"PHP ([0-9][A-Za-z0-9.+~_-]{0,80})" if binary.startswith("php") else
                       r"nginx/([0-9][A-Za-z0-9.+~_-]{0,80})" if binary == "nginx" else
                       r"Apache/([0-9][A-Za-z0-9.+~_-]{0,80})")
            match = re.search(pattern, text)
            if not match:
                raise ValueError()
            emit(version=match[1])
    else:
        raise ValueError()
except (OSError, ValueError, subprocess.SubprocessError):
    raise SystemExit("Web diagnostic unavailable or unsuccessful.")
"""
