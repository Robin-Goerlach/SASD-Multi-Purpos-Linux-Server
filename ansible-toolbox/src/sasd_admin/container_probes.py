"""Fixed local engine queries executed on the Ansible target."""

ENGINES = ("docker", "podman")
DETAILS = ("status", "health", "resources", "restart-count")
LISTS = ("list", "images", "volumes", "networks")
COMMANDS = ("provider", *DETAILS, *LISTS, "storage")

# Build Go templates on the target, rather than passing Jinja-like delimiters
# through Ansible. Never request full inspect, labels, environment or logs.
CONTAINER_PROBE = r"""
import json, os, re, shutil, subprocess, sys, tempfile

engine, operation, identity = sys.argv[1:]
def emit(state, **data):
    print(json.dumps(dict(state=state, **data), ensure_ascii=True))

def template(expression):
    return chr(123)*2 + expression + chr(125)*2

def row(*fields):
    return "[" + ",".join(template("json ." + field) for field in fields) + "]"

def local_env():
    keys = ("PATH", "HOME", "USER", "LOGNAME", "XDG_RUNTIME_DIR",
            "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME")
    env = {key: os.environ[key] for key in keys if key in os.environ}
    env["LC_ALL"] = "C"
    return env

def query():
    if operation == "provider" and engine == "none" and identity == "-":
        emit("ok", installed={key: shutil.which(key) is not None
                              for key in ("docker", "podman")})
        return
    if engine not in ("docker", "podman"):
        raise ValueError()
    details = ("status", "health", "resources", "restart-count")
    if operation in details:
        if not re.fullmatch(r"[a-f0-9]{64}", identity):
            raise ValueError()
    elif identity != "-":
        raise ValueError()
    binary = shutil.which(engine)
    if not binary:
        emit("unavailable")
        return
    base = [binary, "--host", "unix:///var/run/docker.sock"] if engine == "docker" else [binary, "--remote=false"]
    if operation == "list":
        args = ["ps", "--all", "--no-trunc", "--format", row("ID", "Names")]
    elif operation == "images":
        args = ["images", "--no-trunc", "--format", row("ID", "Repository", "Tag")]
    elif operation == "volumes":
        args = ["volume", "ls", "--format", row("Name", "Driver")]
    elif operation == "networks":
        args = ["network", "ls", "--format", row("Name", "Driver")]
    elif operation == "storage":
        args = ["system", "df"]
    elif operation == "status":
        args = ["container", "inspect", "--format", row("State.Status", "State.Running",
                    "State.ExitCode", "State.OOMKilled"), identity]
    elif operation == "restart-count":
        args = ["container", "inspect", "--format", row("RestartCount"), identity]
    elif operation == "health":
        field = "State.Health" if engine == "docker" else "State.Healthcheck"
        fmt = ("[" + template("if ." + field) + template("json ." + field + ".Status")
               + template("else") + "null" + template("end") + "]")
        args = ["container", "inspect", "--format", fmt, identity]
    elif operation == "resources":
        args = ["stats", "--no-stream", "--format",
                row("CPUPerc", "MemUsage", "MemPerc", "PIDs"), identity]
    else:
        raise ValueError()
    with tempfile.TemporaryFile() as output:
        try:
            run = subprocess.run(base + args, env=local_env(), stdin=subprocess.DEVNULL,
                                 stdout=output, stderr=subprocess.DEVNULL, timeout=15)
        except subprocess.TimeoutExpired:
            emit("timeout")
            return
        if run.returncode:
            emit("failed", native_rc=run.returncode)
            return
        output.seek(0)
        raw = output.read(131073)
    if len(raw) > 131072:
        raise ValueError()
    text = raw.decode("utf-8")
    if operation == "storage":
        emit("ok", summary=text.strip())
        return
    rows = [json.loads(line) for line in text.splitlines() if line.strip()]
    if len(rows) > 512 or (operation in details and len(rows) != 1):
        raise ValueError()
    emit("ok", rows=rows)

try:
    query()
except (OSError, ValueError, RecursionError):
    emit("failed")
"""
