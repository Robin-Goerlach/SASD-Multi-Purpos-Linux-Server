"""Fixed cgroup v2 and lightweight host sampling code."""
CG_FIELDS = {
    "info": ("cgroup.controllers", "cgroup.subtree_control", "cgroup.type"),
    "cpu": ("cpu.stat", "cpu.max", "cpu.weight"),
    "memory": ("memory.current", "memory.peak", "memory.stat", "memory.swap.current"),
    "io": ("io.stat",),
    "pids": ("pids.current", "pids.max", "pids.events"),
    "limits": ("cpu.max", "cpu.weight", "memory.min", "memory.low", "memory.high",
               "memory.max", "memory.swap.max", "pids.max", "io.max"),
    "pressure": ("cpu.pressure", "memory.pressure", "io.pressure"),
    "events": ("cgroup.events", "memory.events", "memory.events.local", "pids.events"),
    "oom": ("memory.events", "memory.events.local", "memory.oom.group"),
}
CG_COMMANDS = ("list", "tree", *CG_FIELDS)
CG_PROBE = r"""
import json, os, re, stat, sys
from pathlib import Path
ROOT = Path("/sys/fs/cgroup")
MOUNTINFO = Path("/proc/self/mountinfo")
FIELDS = """ + repr(CG_FIELDS) + r"""
command, group = sys.argv[1:]
def valid(path):
    return path == "/" or (len(path) <= 512 and path.startswith("/") and
        all(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.@:-]{0,127}", part)
            for part in path[1:].split("/")))
def read(path, limit=16384):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError()
            raw = stream.read(limit+1)
        if len(raw) > limit:
            raise ValueError()
        return raw.decode("ascii").strip()
    except FileNotFoundError:
        return None
def emit(**data):
    print(json.dumps(data))
try:
    if command not in ("list", "tree", *FIELDS) or not valid(group):
        raise ValueError()
    mounts = read(MOUNTINFO, 524288)
    if mounts is None or not any(
        len(left.split()) >= 5 and left.split()[4] == str(ROOT) and
        right.split()[0:1] == ["cgroup2"]
        for left, sep, right in (line.partition(" - ") for line in mounts.splitlines()) if sep):
        emit(state="unsupported")
    else:
        directory = ROOT
        for part in group[1:].split("/") if group != "/" else []:
            directory = directory / part
            if not stat.S_ISDIR(directory.lstat().st_mode):
                raise ValueError()
        if command in ("list", "tree"):
            pending = [(directory, group, 0)]
            rows = []
            truncated = False
            while pending:
                node, name, depth = pending.pop()
                rows.append(name)
                if len(rows) >= 256:
                    truncated = True
                    break
                with os.scandir(node) as entries:
                    for entry in entries:
                        if not entry.is_dir(follow_symlinks=False):
                            continue
                        child = name.rstrip("/") + "/" + entry.name
                        if depth >= 8 or not valid(child) or len(pending)+len(rows) >= 256:
                            truncated = True
                            continue
                        pending.append((Path(entry.path), child, depth+1))
            emit(state="ok", paths=sorted(rows), truncated=truncated)
        else:
            emit(state="ok", fields={key: read(directory/key) for key in FIELDS[command]})
except (OSError, ValueError, UnicodeError):
    emit(state="failed")
"""
HOST_SAMPLE = r"""
import json, time
from pathlib import Path
def read(name):
    with Path("/proc", name).open("rb") as stream:
        raw = stream.read(524289)
    if len(raw) > 524288:
        raise ValueError()
    return raw.decode("ascii")
def sample():
    stats = read("stat").splitlines()
    cpu = next(line.split()[1:9] for line in stats if line.startswith("cpu "))
    values = {"cpu_ticks": [int(v) for v in cpu]}
    for line in stats:
        parts = line.split()
        if parts and parts[0] in ("ctxt","intr","processes","procs_running","procs_blocked"):
            values[parts[0]] = int(parts[1])
    for line in read("vmstat").splitlines():
        key, value = line.split()
        if key in ("pswpin","pswpout","pgmajfault"):
            values[key] = int(value)
    return values
try:
    start = time.monotonic_ns()
    first = sample()
    time.sleep(1)
    second = sample()
    elapsed = time.monotonic_ns()-start
    print(json.dumps({"elapsed_ns":elapsed,"first":first,"second":second}))
except (OSError, ValueError, StopIteration, IndexError):
    raise SystemExit("Host sample unavailable.")
"""
