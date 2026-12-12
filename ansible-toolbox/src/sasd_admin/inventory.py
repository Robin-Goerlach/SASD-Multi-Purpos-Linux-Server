"""Local static Ansible inventory provider, deliberately without remote actions."""
import argparse
import contextlib
import fcntl
import ipaddress
import json
import os
from pathlib import Path
import re
import stat
import shutil
import hashlib
import sys
import tempfile

import yaml

from . import __version__

LEGACY_MARKER = "# Managed by SASD inventory v1\n"
MARKER = "# Managed by SASD inventory v2\n"
DISABLED_PREFIX = "# SASD inactive: "
MAX_SIZE = 1024 * 1024
HOST_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,252}\Z")
GROUP_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,127}\Z")
USER_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,127}\Z")
RESERVED = {"all", "ungrouped"}

class InventoryError(Exception):
    """Invalid or unsupported inventory operation."""

class UniqueLoader(yaml.SafeLoader):
    """Reject duplicate mapping keys instead of silently losing data."""

def unique_mapping(loader, node):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        if not isinstance(key, str) or key in result:
            raise InventoryError("Inventory mapping keys must be unique strings.")
        result[key] = loader.construct_object(value_node)
    return result

UniqueLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping
)

def require(condition, message):
    if not condition:
        raise InventoryError(message)

def valid_name(value, group=False):
    pattern = GROUP_RE if group else HOST_RE
    require(isinstance(value, str) and pattern.fullmatch(value)
            and value not in RESERVED, f"Invalid or reserved name: {value!r}")
    return value

def valid_address(value):
    if not isinstance(value, str):
        return False
    try:
        ipaddress.ip_address(value)
        return "%" not in value
    except ValueError:
        return bool(HOST_RE.fullmatch(value)) and ".." not in value

def validate(data):
    """Support a small explicit native YAML subset; never silently drop fields."""
    require(isinstance(data, dict) and set(data) == {"all"},
            "Expected one top-level all group.")
    root = data["all"]
    require(isinstance(root, dict) and set(root) == {"hosts", "children"},
            "Expected all.hosts and all.children; other layouts are not supported.")
    hosts, groups = root["hosts"], root["children"]
    require(isinstance(hosts, dict) and isinstance(groups, dict),
            "Hosts and children must be mappings.")
    for name, variables in hosts.items():
        valid_name(name)
        require(isinstance(variables, dict) and
                set(variables) <= {"ansible_host", "ansible_user", "ansible_port"},
                f"Unsupported host variables for {name}.")
        if "ansible_host" in variables:
            require(valid_address(variables["ansible_host"]), f"Invalid address: {name}")
        if "ansible_user" in variables:
            user = variables["ansible_user"]
            require(isinstance(user, str) and USER_RE.fullmatch(user),
                    f"Invalid SSH user: {name}")
        if "ansible_port" in variables:
            port = variables["ansible_port"]
            require(type(port) is int and 1 <= port <= 65535, f"Invalid port: {name}")
    for name, group in groups.items():
        valid_name(name, group=True)
        require(name not in hosts, f"Host/group name collision: {name}")
        require(isinstance(group, dict) and set(group) == {"hosts"} and
                isinstance(group["hosts"], dict), f"Unsupported group layout: {name}")
        for member, value in group["hosts"].items():
            require(member in hosts and value is None,
                    f"Invalid group membership: {name}/{member}")
    return root

def read_regular(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode), "Inventory must be a regular file.")
        raw = stream.read(MAX_SIZE + 1)
        require(len(raw) <= MAX_SIZE, "Inventory exceeds 1 MiB limit.")
    return raw, info

def load_yaml(raw):
    try:
        text = raw.decode("utf-8")
        for token in yaml.scan(text, Loader=UniqueLoader):
            require(not isinstance(token, (yaml.tokens.AnchorToken,
                        yaml.tokens.AliasToken, yaml.tokens.TagToken)),
                    "YAML anchors, aliases and explicit tags are not supported.")
        data = yaml.load(text, Loader=UniqueLoader)
    except (UnicodeError, yaml.YAMLError, RecursionError) as exc:
        raise InventoryError("Invalid or unsupported YAML.") from exc
    return data

def parse(raw):
    return validate(load_yaml(raw))

def managed(raw):
    return raw.startswith((MARKER.encode(), LEGACY_MARKER.encode()))

def unique_json(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate inactive metadata key.")
        result[key] = value
    return result

def validate_document(root, inactive):
    validate({"all": root})
    require(isinstance(inactive, dict), "Invalid inactive host metadata.")
    combined = {"hosts": dict(root["hosts"]), "children": {
        name: {"hosts": dict(group["hosts"])}
        for name, group in root["children"].items()}}
    for name, record in inactive.items():
        valid_name(name)
        require(name not in combined["hosts"] and name not in combined["children"],
                f"Inactive host name collision: {name}")
        require(isinstance(record, dict) and set(record) == {"variables", "groups"},
                f"Invalid inactive record: {name}")
        groups = record["groups"]
        require(isinstance(groups, list) and all(isinstance(g, str) for g in groups)
                and len(groups) == len(set(groups)), f"Invalid inactive groups: {name}")
        combined["hosts"][name] = record["variables"]
        for group in groups:
            require(group in combined["children"], f"Missing inactive group: {group}")
            combined["children"][group]["hosts"][name] = None
    validate({"all": combined})

def parse_document(raw):
    root = parse(raw)
    inactive = {}
    if raw.startswith(MARKER.encode()):
        lines = raw.decode("utf-8").splitlines()
        require(len(lines) > 1 and lines[1].startswith(DISABLED_PREFIX),
                "Missing inactive metadata; refusing to lose saved hosts.")
        try:
            inactive = json.loads(lines[1][len(DISABLED_PREFIX):],
                                  object_pairs_hook=unique_json)
        except (ValueError, RecursionError) as exc:
            raise InventoryError("Invalid inactive metadata.") from exc
    validate_document(root, inactive)
    return root, inactive

def import_document(raw):
    """Normalize supported flat native inventory; refuse lossy conversions."""
    if managed(raw):
        return parse_document(raw)
    require(not raw.startswith(b"# Managed by SASD inventory"), "Unknown SASD format.")
    source = load_yaml(raw)
    require(isinstance(source, dict) and set(source) == {"all"},
            "Import requires a single top-level all group.")
    top = source["all"]
    require(isinstance(top, dict) and set(top) <= {"hosts", "children"},
            "Import does not support group vars or nested inventory configuration.")
    hosts, children = top.get("hosts", {}), top.get("children", {})
    require(isinstance(hosts, dict) and isinstance(children, dict),
            "Invalid hosts or children mapping.")
    result = {"hosts": {}, "children": {}}
    def merge_host(name, variables):
        valid_name(name)
        variables = {} if variables is None else variables
        require(isinstance(variables, dict), f"Invalid variables for {name}.")
        merged = result["hosts"].setdefault(name, {})
        for key, value in variables.items():
            require(key not in merged or merged[key] == value,
                    f"Conflicting definition of {name}.{key}")
            merged[key] = value
    for name, variables in hosts.items():
        merge_host(name, variables)
    for group, value in children.items():
        valid_name(group, group=True)
        require(isinstance(value, dict) and set(value) == {"hosts"}
                and isinstance(value["hosts"], dict),
                f"Unsupported group definition: {group}")
        members = {}
        for name, variables in value["hosts"].items():
            merge_host(name, variables)
            members[name] = None
        result["children"][group] = {"hosts": members}
    validate_document(result, {})
    return result, {}

def serialize(root, inactive=None):
    if inactive is None:
        inactive = {}
    validate_document(root, inactive)
    metadata = DISABLED_PREFIX + json.dumps(inactive, sort_keys=True,
                                             ensure_ascii=True) + "\n"
    raw = (MARKER + metadata + yaml.safe_dump({"all": root}, sort_keys=True,
                                  allow_unicode=True)).encode("utf-8")
    require(len(raw) <= MAX_SIZE, "Inventory exceeds 1 MiB limit.")
    return raw

def atomic_write(path, raw, mode=0o600, owner=None):
    """Publish a complete file in the same directory; no partial inventory."""
    fd, temporary = tempfile.mkstemp(prefix=".sasd-inventory-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            if owner is not None:
                current = os.fstat(stream.fileno())
                if (current.st_uid, current.st_gid) != owner:
                    os.fchown(stream.fileno(), *owner)
            os.fchmod(stream.fileno(), mode)
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)

class AnsibleProvider:
    """Static managed inventory; no dynamic plugins or external processes."""

    def __init__(self, path):
        self.path = path
        self.backup_path = path.with_name("." + path.name + ".previous")
        self.snapshot_path = path.with_name("." + path.name + ".snapshot")

    @contextlib.contextmanager
    def lock(self):
        parent = self.path.parent.lstat()
        require(stat.S_ISDIR(parent.st_mode) and parent.st_uid == os.geteuid()
                and not (parent.st_mode & 0o022),
                "Mutation requires an owner-controlled inventory directory.")
        lock_path = self.path.with_name("." + self.path.name + ".lock")
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW |
                     os.O_NONBLOCK, 0o600)
        try:
            info = os.fstat(fd)
            require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid()
                    and not (info.st_mode & 0o077) and info.st_nlink == 1,
                    "Invalid or non-private lock file.")
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield
        except BlockingIOError as exc:
            raise InventoryError("Inventory is busy; retry later.") from exc
        finally:
            os.close(fd)

    def read(self):
        raw, _ = read_regular(self.path)
        return parse_document(raw)[0]

    def read_document(self):
        raw, _ = read_regular(self.path)
        return parse_document(raw)

    def init(self):
        self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        with self.lock():
            require(not os.path.lexists(self.path), "Inventory already exists.")
            atomic_write(self.path, serialize({"hosts": {}, "children": {}}))

    def writable(self):
        raw, info = read_regular(self.path)
        require(managed(raw), "Refusing to edit unmanaged inventory.")
        require(info.st_uid == os.geteuid(),
                "Only the inventory owner may edit in this version.")
        require(not (stat.S_IMODE(info.st_mode) & 0o022),
                "Refusing inventory writable by group or others.")
        parse_document(raw)
        return raw, info

    def change(self, operation):
        with self.lock():
            raw, info = self.writable()
            root, inactive = parse_document(raw)
            operation(root, inactive)
            updated = serialize(root, inactive)
            if raw != updated:
                atomic_write(self.backup_path, raw)
                atomic_write(self.path, updated, stat.S_IMODE(info.st_mode),
                             (info.st_uid, info.st_gid))
            return raw != updated

    def backup(self, replace):
        with self.lock():
            raw, _ = self.writable()
            require(replace or not os.path.lexists(self.snapshot_path),
                    "Snapshot exists; use --replace to replace it.")
            atomic_write(self.snapshot_path, raw)
        return {"snapshot": str(self.snapshot_path), "changed": True}

    def restore(self, apply, recover=False):
        """Recover only from an independently validated, private local snapshot."""
        def inspect():
            saved, snapshot_info = read_regular(self.snapshot_path)
            require(snapshot_info.st_uid == os.geteuid()
                    and not (snapshot_info.st_mode & 0o077),
                    "Snapshot must be private and owner-controlled.")
            require(managed(saved), "Snapshot is not a managed inventory.")
            root, inactive = parse_document(saved)
            updated = serialize(root, inactive)
            raw, info = None, None
            damaged = False
            if os.path.lexists(self.path):
                raw, info = read_regular(self.path)
                require(info.st_uid == os.geteuid() and not (info.st_mode & 0o022),
                        "Inventory must be owner-controlled.")
                try:
                    require(managed(raw), "Current file is unmanaged.")
                    parse_document(raw)
                except InventoryError:
                    require(recover, "Current inventory invalid; explicit --recover required.")
                    damaged = True
            else:
                require(recover, "Inventory missing; explicit --recover required.")
            return updated, raw, info, damaged, root, inactive

        def perform():
            updated, raw, info, damaged, root, inactive = inspect()
            changed = raw != updated
            preserved = None
            if apply and changed:
                if raw is not None:
                    if damaged:
                        digest = hashlib.sha256(raw).hexdigest()
                        preserved = self.path.with_name("." + self.path.name + ".damaged-" + digest)
                        if os.path.lexists(preserved):
                            previous, metadata = read_regular(preserved)
                            require(previous == raw and metadata.st_uid == os.geteuid()
                                    and not (metadata.st_mode & 0o077),
                                    "Existing damaged-file archive is not safe.")
                        else:
                            atomic_write(preserved, raw)
                    else:
                        atomic_write(self.backup_path, raw)
                        preserved = self.backup_path
                mode = stat.S_IMODE(info.st_mode) if info is not None else 0o600
                owner = (info.st_uid, info.st_gid) if info is not None else None
                atomic_write(self.path, updated, mode, owner)
            return {"snapshot": str(self.snapshot_path), "applied": apply,
                    "changed": apply and changed, "would_change": changed,
                    "recovery_required": damaged or raw is None,
                    "preserved": str(preserved) if preserved else None,
                    "hosts": len(root["hosts"]), "inactive": len(inactive)}
        if apply:
            with self.lock():
                return perform()
        return perform()

    def permissions(self):
        _, info = read_regular(self.path)
        mode = stat.S_IMODE(info.st_mode)
        parent = self.path.parent.lstat()
        return {"owner_uid": info.st_uid, "group_gid": info.st_gid,
                "mode": oct(mode), "parent_mode": oct(stat.S_IMODE(parent.st_mode)),
                "owner_is_current_user": info.st_uid == os.geteuid(),
                "group_or_world_writable": bool(mode & 0o022),
                "world_readable": bool(mode & 0o004),
                "parent_group_or_world_writable": bool(parent.st_mode & 0o022),
                "parent_owner_is_current_user": parent.st_uid == os.geteuid(),
                "parent_is_directory": stat.S_ISDIR(parent.st_mode),
                "owner_write_supported": (info.st_uid == os.geteuid() and
                    parent.st_uid == os.geteuid() and stat.S_ISDIR(parent.st_mode)
                    and not (mode & 0o022) and not (parent.st_mode & 0o022)),
                "note": "Informational POSIX mode check; not an ACL or path trust audit."}

    def import_file(self, source, apply):
        source = Path(source).expanduser().absolute()
        require(source != self.path, "Source and destination must differ.")
        require(source.suffix in {".yml", ".yaml"}, "Import expects a YAML file.")
        for directory in ("group_vars", "host_vars"):
            require(not os.path.lexists(source.parent / directory),
                    f"Import cannot preserve external {directory}; migrate explicitly.")
        raw, _ = read_regular(source)
        root, inactive = import_document(raw)
        updated = serialize(root, inactive)

        def destination():
            for directory in ("group_vars", "host_vars"):
                require(not os.path.lexists(self.path.parent / directory),
                        f"Destination contains external {directory}.")
            if os.path.lexists(self.path):
                old, info = self.writable()
                existing, disabled = parse_document(old)
                require(not existing["hosts"] and not existing["children"] and not disabled,
                        "Import destination must be new or an empty managed inventory.")
                require(not os.path.samefile(source, self.path), "Same source and destination.")
                return old, info
            return None, None

        if apply:
            self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
            with self.lock():
                old, info = destination()
                if info is not None:
                    atomic_write(self.backup_path, old)
                    atomic_write(self.path, updated, stat.S_IMODE(info.st_mode),
                                 (info.st_uid, info.st_gid))
                else:
                    atomic_write(self.path, updated)
        else:
            destination()
        return {"source": str(source), "destination": str(self.path),
                "hosts": len(root["hosts"]), "inactive": len(inactive),
                "groups": len(root["children"]), "changed": apply, "applied": apply}

    def capabilities(self):
        return {"static_yaml": True, "dynamic": False, "remote": False,
                "managed_write": True, "flat_groups": True,
                "inactive_hosts": True, "snapshot_restore": True,
                "static_import": True, "named_profiles": True, "damaged_recovery": True}

def config_home():
    home = Path.home()
    xdg = Path(os.environ.get("XDG_CONFIG_HOME", str(home / ".config")))
    if not xdg.is_absolute():
        xdg = home / ".config"
    return xdg / "sasd-ansible"

def inventory_path(value):
    path = Path(value).expanduser().absolute()
    return path if path.suffix in {".yml", ".yaml"} else path / "hosts.yml"

def profile_directory(create=False):
    path = config_home() / "profiles"
    if create:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.path.lexists(path):
        info = path.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
                and not (info.st_mode & 0o077), "Profile directory must be private and owner-controlled.")
    return path

def profile_file(name, create=False):
    valid_name(name, group=True)
    return profile_directory(create) / (name + ".json")

def read_profile(name):
    path = profile_file(name)
    raw, info = read_regular(path)
    require(info.st_uid == os.geteuid() and not (info.st_mode & 0o077),
            "Profile file must be private and owner-controlled.")
    try:
        data = json.loads(raw, object_pairs_hook=unique_json)
    except (ValueError, RecursionError) as exc:
        raise InventoryError("Invalid profile JSON.") from exc
    require(isinstance(data, dict) and set(data) == {"inventory"} and
            isinstance(data["inventory"], str) and Path(data["inventory"]).is_absolute(),
            "Profile must contain one absolute inventory path.")
    return inventory_path(data["inventory"])

def execute_profile(args):
    action = args.profile_command
    if action == "list":
        directory = profile_directory()
        names = sorted(p.stem for p in directory.glob("*.json"))
        return {"profiles": [{"name": n, "inventory": str(read_profile(n))} for n in names]}
    if action == "show":
        return {"name": args.name, "inventory": str(read_profile(args.name))}
    path = profile_file(args.name, create=action == "add")
    with AnsibleProvider(path).lock():
        if action == "add":
            value = Path(args.path).expanduser()
            require(value.is_absolute(), "Profile requires an absolute path.")
            require(not os.path.lexists(path), "Profile already exists.")
            target = inventory_path(value)
            atomic_write(path, (json.dumps({"inventory": str(target)}) + "\n").encode())
            return {"name": args.name, "inventory": str(target), "changed": True}
        require(args.apply, "Profile removal requires --apply.")
        read_profile(args.name)
        path.unlink()
        return {"name": args.name, "changed": True}

def doctor(provider):
    """Local observations only; no plugin execution, SSH or target contact."""
    checks = {"python": sys.version.split()[0], "pyyaml": yaml.__version__,
              "ansible": shutil.which("ansible"), "ansible_inventory": shutil.which("ansible-inventory"),
              "ssh": shutil.which("ssh"), "inventory_path": str(provider.path)}
    try:
        root, inactive = provider.read_document()
        permissions = provider.permissions()
        checks["inventory_valid"] = True
        checks["active_hosts"] = len(root["hosts"])
        checks["inactive_hosts"] = len(inactive)
        checks["permissions"] = permissions
        checks["inventory_ready"] = not (permissions["group_or_world_writable"]
                                         or permissions["parent_group_or_world_writable"]
                                         or not permissions["parent_is_directory"])
    except (InventoryError, OSError) as exc:
        checks["inventory_valid"] = False
        checks["inventory_ready"] = False
        checks["inventory_error"] = str(exc)
    checks["remote_tools_present"] = bool(checks["ansible"] and checks["ansible_inventory"] and checks["ssh"])
    checks["note"] = "Local checks only; executable presence is not a version, trust, SSH or remote-readiness test."
    return checks

def resolve_path(options):
    if options.profile is not None:
        return read_profile(options.profile)
    scope = options.scope or "home"
    if scope == "global":
        return Path("/etc/sasd-ansible/inventory/hosts.yml")
    if scope == "local":
        return Path.cwd() / "inventory" / "hosts.yml"
    if scope == "explicit":
        return inventory_path(options.inventory)
    return config_home() / "inventory/hosts.yml"

def options_parser():
    p = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    scope = p.add_mutually_exclusive_group()
    for flag, short, value in [("--global", "-g", "global"),
                               ("--home", "-H", "home"),
                               ("--local", "-l", "local")]:
        scope.add_argument(flag, short, dest="scope", action="store_const",
                           const=value, help=f"Use {value} inventory")
    scope.add_argument("--inventory", "-i", dest="inventory", metavar="PATH",
                       help="Explicit YAML file or directory")
    scope.add_argument("--profile", dest="profile", metavar="NAME", help="Named private inventory profile")
    provider = p.add_mutually_exclusive_group()
    provider.add_argument("--ansible", action="store_const", const="ansible",
                          dest="provider", help="Ansible provider (default)")
    provider.add_argument("--provider", choices=["ansible"], dest="provider")
    p.add_argument("--format", choices=["text", "json"], default="text")
    return p

def command_parser(common):
    parser = argparse.ArgumentParser(prog="inventory", parents=[common],
                                     allow_abbrev=False,
                                     description="SASD static Ansible inventory manager")
    parser.add_argument("-V", "--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "validate", "path", "summary", "capabilities", "permissions", "doctor"):
        commands.add_parser(name, allow_abbrev=False)
    listing = commands.add_parser("list", allow_abbrev=False)
    listing.add_argument("--all", action="store_true", help="Include inactive hosts")
    backup = commands.add_parser("backup", allow_abbrev=False)
    backup.add_argument("--replace", action="store_true")
    restore = commands.add_parser("restore", allow_abbrev=False)
    restore.add_argument("--apply", action="store_true")
    restore.add_argument("--recover", action="store_true", help="Allow recovery of missing or damaged owner-controlled inventory")
    importer = commands.add_parser("import", allow_abbrev=False)
    importer.add_argument("--file", required=True, metavar="PATH")
    importer.add_argument("--apply", action="store_true")
    profile = commands.add_parser("profile", allow_abbrev=False)
    profile_commands = profile.add_subparsers(dest="profile_command", required=True)
    profile_commands.add_parser("list", allow_abbrev=False)
    for action in ("add", "show", "remove"):
        sub = profile_commands.add_parser(action, allow_abbrev=False)
        sub.add_argument("name")
        if action == "add":
            sub.add_argument("--path", required=True)
        if action == "remove":
            sub.add_argument("--apply", action="store_true")
    comparison = commands.add_parser("compare", allow_abbrev=False)
    comparison.add_argument("--against", required=True, metavar="PATH")
    export = commands.add_parser("export", allow_abbrev=False)
    export.add_argument("--type", choices=["yaml", "json"], default="yaml")
    for name in ("show", "search", "remove", "disable", "enable"):
        sub = commands.add_parser(name, allow_abbrev=False)
        sub.add_argument("name")
        if name in {"remove", "disable", "enable"}:
            sub.add_argument("--apply", action="store_true")
    for name in ("add", "edit"):
        sub = commands.add_parser(name, allow_abbrev=False)
        sub.add_argument("name")
        sub.add_argument("--address")
        sub.add_argument("--user")
        sub.add_argument("--port", type=int)
    group = commands.add_parser("group", allow_abbrev=False)
    children = group.add_subparsers(dest="group_command", required=True)
    children.add_parser("list", allow_abbrev=False)
    for name in ("show", "add", "remove", "assign", "unassign"):
        sub = children.add_parser(name, allow_abbrev=False)
        if name in {"assign", "unassign"}:
            sub.add_argument("host")
        sub.add_argument("name")
        if name == "remove":
            sub.add_argument("--apply", action="store_true")
    return parser

def group_names(root, host):
    return sorted(name for name, group in root["children"].items()
                  if host in group["hosts"])

def execute(args, provider):
    command = args.command
    if command == "path":
        return {"path": str(provider.path)}
    if command == "capabilities":
        return provider.capabilities()
    if command == "init":
        provider.init()
        return {"changed": True, "path": str(provider.path)}
    if command == "doctor":
        return doctor(provider)
    if command == "import":
        return provider.import_file(args.file, args.apply)
    if command == "permissions":
        return provider.permissions()
    if command == "backup":
        return provider.backup(args.replace)
    if command == "restore":
        return provider.restore(args.apply, args.recover)
    if command in {"disable", "enable"}:
        name = valid_name(args.name)
        require(args.apply, f"{command} requires --apply.")
        def operation(root, inactive):
            if command == "disable":
                require(name in root["hosts"], f"Unknown active host: {name}")
                groups = group_names(root, name)
                inactive[name] = {"variables": root["hosts"].pop(name), "groups": groups}
                for group in groups:
                    del root["children"][group]["hosts"][name]
            else:
                require(name in inactive, f"Unknown inactive host: {name}")
                record = inactive.pop(name)
                root["hosts"][name] = record["variables"]
                for group in record["groups"]:
                    root["children"][group]["hosts"][name] = None
        return {"changed": provider.change(operation), "host": name, "active": command == "enable"}
    if command in {"add", "edit", "remove"}:
        name = valid_name(args.name)
        def operation(root, inactive):
            hosts = root["hosts"]
            if command == "add":
                require(name not in hosts and name not in root["children"] and name not in inactive,
                        f"Name already exists: {name}")
                hosts[name] = {}
            else:
                require(name in hosts or name in inactive, f"Unknown host: {name}")
            if command == "remove":
                require(args.apply, "Removal requires --apply.")
                if name in inactive:
                    del inactive[name]
                else:
                    del hosts[name]
                for group in root["children"].values():
                    group["hosts"].pop(name, None)
            else:
                for attr, key in [("address", "ansible_host"),
                                  ("user", "ansible_user"), ("port", "ansible_port")]:
                    value = getattr(args, attr)
                    if value is not None:
                        variables = hosts[name] if name in hosts else inactive[name]["variables"]
                        variables[key] = value
        return {"changed": provider.change(operation), "host": name}
    if command == "group" and args.group_command in {"add", "remove", "assign", "unassign"}:
        action = args.group_command
        name = valid_name(args.name, group=True)
        def operation(root, inactive):
            groups = root["children"]
            if action == "add":
                require(name not in groups and name not in root["hosts"] and name not in inactive,
                        f"Name already exists: {name}")
                groups[name] = {"hosts": {}}
            else:
                require(name in groups, f"Unknown group: {name}")
                if action == "remove":
                    require(args.apply, "Group removal requires --apply.")
                    del groups[name]
                    for record in inactive.values():
                        if name in record["groups"]:
                            record["groups"].remove(name)
                else:
                    require(args.host in root["hosts"] or args.host in inactive,
                            f"Unknown host: {args.host}")
                    if args.host in inactive:
                        memberships = inactive[args.host]["groups"]
                        if action == "assign" and name not in memberships:
                            memberships.append(name)
                            memberships.sort()
                        elif action == "unassign" and name in memberships:
                            memberships.remove(name)
                    else:
                        members = groups[name]["hosts"]
                        if action == "assign":
                            members[args.host] = None
                        else:
                            members.pop(args.host, None)
        return {"changed": provider.change(operation), "group": name}
    root, inactive = provider.read_document()
    hosts, groups = root["hosts"], root["children"]
    if command == "list":
        return {"hosts": sorted(set(hosts) | set(inactive) if args.all else hosts),
                "inactive": sorted(inactive) if args.all else []}
    if command == "show":
        require(args.name in hosts or args.name in inactive, f"Unknown host: {args.name}")
        record = inactive.get(args.name)
        return {"host": args.name, "active": record is None,
                "variables": hosts[args.name] if record is None else record["variables"],
                "groups": group_names(root, args.name) if record is None else record["groups"]}
    if command == "export":
        return {"all": root}
    if command == "compare":
        other = Path(args.against).expanduser().absolute()
        if other.is_dir():
            other = other / "hosts.yml"
        other_root, other_inactive = AnsibleProvider(other).read_document()
        def records(r, disabled):
            return {**{name: {"active": True, "variables": variables,
                               "groups": group_names(r, name)}
                       for name, variables in r["hosts"].items()},
                    **{name: {"active": False, **record}
                       for name, record in disabled.items()}}
        left, right = records(root, inactive), records(other_root, other_inactive)
        return {"only_here": sorted(left.keys() - right.keys()),
                "only_there": sorted(right.keys() - left.keys()),
                "different": sorted(n for n in left.keys() & right.keys()
                                    if left[n] != right[n]),
                "groups_only_here": sorted(groups.keys() - other_root["children"].keys()),
                "groups_only_there": sorted(other_root["children"].keys() - groups.keys())}
    if command == "search":
        needle = args.name.casefold()
        all_hosts = {**hosts, **{n: r["variables"] for n, r in inactive.items()}}
        return {"hosts": sorted(n for n, v in all_hosts.items()
                                if needle in n.casefold() or
                                needle in v.get("ansible_host", "").casefold())}
    if command == "validate":
        return {"valid": True, "hosts": len(hosts), "inactive": len(inactive), "groups": len(groups)}
    if command == "summary":
        return {"hosts": len(hosts), "inactive": len(inactive), "groups": len(groups),
                "ungrouped": sum(not group_names(root, h) for h in hosts)}
    if command == "group":
        if args.group_command == "list":
            return {"groups": sorted(groups)}
        require(args.name in groups, f"Unknown group: {args.name}")
        return {"group": args.name, "hosts": sorted(groups[args.name]["hosts"]),
                "inactive": sorted(n for n, r in inactive.items() if args.name in r["groups"])}
    raise InventoryError("Unsupported operation.")

def main(argv=None):
    common = options_parser()
    options, rest = common.parse_known_args(argv)
    if options.inventory is not None:
        options.scope = "explicit"
    args = command_parser(common).parse_args(rest)
    try:
        if args.command == "profile":
            require(options.scope is None and options.profile is None,
                    "Profile management does not take inventory scope options.")
            provider = AnsibleProvider(config_home() / "profiles")
            result = execute_profile(args)
        else:
            provider = AnsibleProvider(resolve_path(options))
            result = execute(args, provider)
    except (InventoryError, OSError) as exc:
        if options.format == "json":
            print(json.dumps({"schema_version": 1, "status": "error",
                              "error": str(exc)}, ensure_ascii=False))
        else:
            print(f"inventory: {exc}", file=sys.stderr)
        return 3
    if args.command == "export":
        if args.type == "json" or options.format == "json":
            print(json.dumps(result, indent=2, ensure_ascii=False))
        else:
            print(yaml.safe_dump(result, sort_keys=True).rstrip())
    elif options.format == "json":
        print(json.dumps({"schema_version": 1, "status": "ok",
                          "provider": "ansible", "path": str(provider.path),
                          "data": result}, ensure_ascii=False))
    elif args.command in {"list", "search"}:
        print("\n".join(result["hosts"])) if result["hosts"] else None
    elif args.command == "group" and args.group_command == "list":
        print("\n".join(result["groups"])) if result["groups"] else None
    elif args.command == "path":
        print(result["path"])
    else:
        print(yaml.safe_dump(result, sort_keys=False).rstrip())
    return 3 if args.command == "doctor" and not result["inventory_ready"] else 0

if __name__ == "__main__":
    sys.exit(main())

