"""Fixed Linux MD observations; never open a block device or write sysfs."""
RAID_PROBE = r"""
import json, re, time
from pathlib import Path
SYS = Path("/sys/block")
MDSTAT = Path("/proc/mdstat")
errors = 0

def read(path, limit=4096):
    global errors
    try:
        with path.open("rb") as stream:
            raw = stream.read(limit+1)
        if len(raw) > limit:
            raise ValueError()
        return raw.decode("utf-8").strip()
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        errors += 1
        return None

def scalar(path):
    global errors
    value = read(path)
    if value is None or value == "":
        return None
    if len(value) > 256 or not all(c.isprintable() for c in value):
        errors += 1
        return None
    return value

def number(path):
    global errors
    value = scalar(path)
    if value is None or value in ("none", "max"):
        return None
    # During reshape some attributes contain new and old values.
    # Do not silently select one of them as the established geometry.
    if not re.fullmatch(r"[0-9]{1,20}", value) or int(value) >= 1<<64:
        errors += 1
        return None
    return int(value)

def names(text):
    if text is None:
        return None
    return sorted(set(re.findall(r"^(md[A-Za-z0-9_.-]{0,63})\s+:", text, re.M)))

def observe():
    global errors
    before = names(read(MDSTAT, 131072))
    rows = []
    total_members = 0
    for block in sorted(SYS.iterdir()):
        if not re.fullmatch(r"md[A-Za-z0-9_.-]{0,63}", block.name):
            continue
        md = block / "md"
        if not md.is_dir():
            continue
        if len(rows) >= 64:
            raise ValueError()
        row = {"array": block.name, "level": scalar(md/"level"),
               "array_state": scalar(md/"array_state"),
               "raid_disks": number(md/"raid_disks"),
               "degraded": number(md/"degraded"),
               "size_sectors_512": number(block/"size"),
               "sync_action": scalar(md/"sync_action"),
               "sync_completed_raw": scalar(md/"sync_completed"),
               "sync_speed_kib_s": number(md/"sync_speed"),
               "mismatch_sectors": number(md/"mismatch_cnt"),
               "members": []}
        for member in sorted(md.iterdir()):
            if not re.fullmatch(r"dev-[A-Za-z0-9_.!:-]{1,127}", member.name):
                continue
            total_members += 1
            if total_members > 256:
                raise ValueError()
            row["members"].append({"device": member.name[4:],
                "state": scalar(member/"state"), "slot": scalar(member/"slot"),
                "read_errors": number(member/"errors")})
        if row["level"] is None or row["array_state"] is None:
            errors += 1
        rows.append(row)
    after = names(read(MDSTAT, 131072))
    return {"arrays": rows, "read_errors": errors,
            "mdstat_visible": before is not None and after is not None,
            "array_names_consistent": (before == after == sorted(row["array"] for row in rows))
                                      if before is not None and after is not None else None,
            "observed_epoch": int(time.time())}
try:
    print(json.dumps(observe(), ensure_ascii=True))
except (OSError, ValueError):
    raise SystemExit("MD RAID observation unavailable or exceeded limits.")
"""
