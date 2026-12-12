"""Strict local reader of the existing repository playbook catalog.

A trusted reviewed checkout is required. Hashes identify observed bytes,
not a signature, authorization or review of arbitrary YAML.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import stat

from .inventory import load_yaml, require, unique_json
from .playbook_review import REVIEWED

MAX_BYTES = 1024 * 1024
ID = re.compile(r"(diagnose|maintain)/[a-z0-9][a-z0-9-]{0,63}/[a-z0-9][a-z0-9-]{0,63}\Z")
OPT_IN = re.compile(r"sasd_allow_[a-z0-9_]{1,80}\Z")

def trusted(info):
    return info.st_uid in {0, os.geteuid()} and not (info.st_mode & 0o022)

def directory(path):
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and trusted(info),
            "Catalog directories must be trusted, not symlinks or group/world writable.")

def read_file(root, relative):
    """Fixed validated relative path, no final symlink or special file."""
    path = root
    parts = relative.split("/")
    require(all(part not in {"", ".", ".."} for part in parts), "Invalid catalog path.")
    for part in parts[:-1]:
        path = path / part
        directory(path)
    path = path / parts[-1]
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode) and trusted(before) and before.st_nlink == 1,
                "Catalog files must be trusted regular files.")
        raw = stream.read(MAX_BYTES + 1)
        after = os.fstat(stream.fileno())
    require(len(raw) <= MAX_BYTES and before.st_size == after.st_size
            and before.st_mtime_ns == after.st_mtime_ns,
            "Catalog file too large or changed during read.")
    return raw

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def validate_structure(raw):
    document = load_yaml(raw)
    require(isinstance(document, list) and len(document) == 1
            and isinstance(document[0], dict), "Expected exactly one play.")
    play = document[0]
    require(play.get("hosts") == "sasd_targets"
            and isinstance(play.get("tasks"), list) and bool(play["tasks"]),
            "Expected one play targeting sasd_targets with explicit tasks.")
    # Structural gate only, not a semantic safety review.
    require(not any(key in play for key in ("import_playbook", "roles", "collections")),
            "External playbook or role declarations are not supported.")

def load(root):
    root = Path(os.path.abspath(root))
    directory(root)
    raw = read_file(root, "catalog.json")
    try:
        document = json.loads(raw, object_pairs_hook=unique_json)
    except (ValueError, RecursionError) as exc:
        from .inventory import InventoryError
        raise InventoryError("Invalid catalog JSON.") from exc
    require(isinstance(document, dict) and set(document) == {"schema_version", "playbooks"}
            and type(document["schema_version"]) is int and document["schema_version"] == 1,
            "Unsupported playbook catalog schema.")
    rows = document["playbooks"]
    require(isinstance(rows, list) and 0 < len(rows) <= 1024, "Invalid catalog length.")
    records = {}
    blobs = {}
    for row in rows:
        require(isinstance(row, dict), "Invalid playbook record.")
        identity = row.get("id")
        require(isinstance(identity, str) and ID.fullmatch(identity) and identity not in records,
                "Invalid or duplicate playbook ID.")
        kind = identity.split("/")[0]
        keys = {"id", "path", "description", "kind", "status"}
        if kind == "maintain":
            keys.add("opt_in")
        require(set(row) == keys and row["kind"] == kind
                and row["path"] == "playbooks/" + identity + ".yml"
                and row["status"] in ({"implemented-unverified"} if kind == "diagnose"
                                       else {"planned", "implemented-unverified"})
                and isinstance(row["description"], str) and 0 < len(row["description"]) <= 512
                and all(c.isprintable() for c in row["description"]),
                "Unsupported or inconsistent playbook metadata.")
        if kind == "maintain":
            require(isinstance(row["opt_in"], str) and OPT_IN.fullmatch(row["opt_in"]),
                    "Invalid maintenance opt-in metadata.")
        blob = read_file(root, row["path"])
        validate_structure(blob)
        records[identity] = {**row, "sha256": digest(blob), "bytes": len(blob),
                             "may_change_managed_state": kind == "maintain",
                             "execution_enabled": kind == "diagnose" and REVIEWED.get(identity) == digest(blob),
                             "target_group": "sasd_targets",
                             "target_readiness": "not_checked", "parameters": []}
        blobs[identity] = blob
    return {"schema_version": 1, "catalog_sha256": digest(raw),
            "playbooks": [records[key] for key in sorted(records)],
            "execution_enabled": any(row["execution_enabled"] for row in records.values())}, blobs

def exact(catalog, identity):
    rows = [row for row in catalog["playbooks"] if row["id"] == identity]
    require(len(rows) == 1, "Unknown exact registered playbook ID.")
    return rows[0]
