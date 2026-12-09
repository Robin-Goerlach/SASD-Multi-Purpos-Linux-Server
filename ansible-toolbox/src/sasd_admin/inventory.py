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
import sys
import tempfile

import yaml

from . import __version__

MARKER = "# Managed by SASD inventory v1\n"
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

def parse(raw):
    try:
        text = raw.decode("utf-8")
        for token in yaml.scan(text, Loader=UniqueLoader):
            require(not isinstance(token, (yaml.tokens.AnchorToken,
                        yaml.tokens.AliasToken, yaml.tokens.TagToken)),
                    "YAML anchors, aliases and explicit tags are not supported.")
        data = yaml.load(text, Loader=UniqueLoader)
    except (UnicodeError, yaml.YAMLError, RecursionError) as exc:
        raise InventoryError("Invalid or unsupported YAML.") from exc
    return validate(data)

def serialize(root):
    validate({"all": root})
    raw = (MARKER + yaml.safe_dump({"all": root}, sort_keys=True,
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

    @contextlib.contextmanager
    def lock(self):
        lock_path = self.path.with_name("." + self.path.name + ".lock")
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW |
                     os.O_NONBLOCK, 0o600)
        try:
            require(stat.S_ISREG(os.fstat(fd).st_mode), "Invalid lock file.")
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield
        except BlockingIOError as exc:
            raise InventoryError("Inventory is busy; retry later.") from exc
        finally:
            os.close(fd)

    def read(self):
        raw, _ = read_regular(self.path)
        return parse(raw)

    def init(self):
        self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        with self.lock():
            require(not os.path.lexists(self.path), "Inventory already exists.")
            atomic_write(self.path, serialize({"hosts": {}, "children": {}}))

    def change(self, operation):
        with self.lock():
            raw, info = read_regular(self.path)
            require(raw.startswith(MARKER.encode()), "Refusing to edit unmanaged inventory.")
            require(info.st_uid == os.geteuid(),
                    "Only the inventory owner may edit in this version.")
            root = parse(raw)
            operation(root)
            updated = serialize(root)
            if raw != updated:
                atomic_write(self.backup_path, raw)
                atomic_write(self.path, updated, stat.S_IMODE(info.st_mode),
                             (info.st_uid, info.st_gid))
            return raw != updated

    def capabilities(self):
        return {"static_yaml": True, "dynamic": False, "remote": False,
                "managed_write": True, "flat_groups": True}

def resolve_path(options):
    scope = options.scope or "home"
    if scope == "global":
        return Path("/etc/sasd-ansible/inventory/hosts.yml")
    if scope == "local":
        return Path.cwd() / "inventory" / "hosts.yml"
    if scope == "explicit":
        path = Path(options.inventory).expanduser().absolute()
        return path if path.suffix in {".yml", ".yaml"} else path / "hosts.yml"
    home = Path.home()
    xdg = Path(os.environ.get("XDG_CONFIG_HOME", str(home / ".config")))
    if not xdg.is_absolute():
        xdg = home / ".config"
    return xdg / "sasd-ansible/inventory/hosts.yml"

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
    for name in ("init", "list", "validate", "path", "summary", "capabilities"):
        commands.add_parser(name, allow_abbrev=False)
    for name in ("show", "search", "remove"):
        sub = commands.add_parser(name, allow_abbrev=False)
        sub.add_argument("name")
        if name == "remove":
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
    if command in {"add", "edit", "remove"}:
        name = valid_name(args.name)
        def operation(root):
            hosts = root["hosts"]
            if command == "add":
                require(name not in hosts and name not in root["children"],
                        f"Name already exists: {name}")
                hosts[name] = {}
            else:
                require(name in hosts, f"Unknown host: {name}")
            if command == "remove":
                require(args.apply, "Removal requires --apply.")
                del hosts[name]
                for group in root["children"].values():
                    group["hosts"].pop(name, None)
            else:
                for attr, key in [("address", "ansible_host"),
                                  ("user", "ansible_user"), ("port", "ansible_port")]:
                    value = getattr(args, attr)
                    if value is not None:
                        hosts[name][key] = value
        return {"changed": provider.change(operation), "host": name}
    if command == "group" and args.group_command in {"add", "remove", "assign", "unassign"}:
        action = args.group_command
        name = valid_name(args.name, group=True)
        def operation(root):
            groups = root["children"]
            if action == "add":
                require(name not in groups and name not in root["hosts"],
                        f"Name already exists: {name}")
                groups[name] = {"hosts": {}}
            else:
                require(name in groups, f"Unknown group: {name}")
                if action == "remove":
                    require(args.apply, "Group removal requires --apply.")
                    del groups[name]
                else:
                    require(args.host in root["hosts"], f"Unknown host: {args.host}")
                    members = groups[name]["hosts"]
                    if action == "assign":
                        members[args.host] = None
                    else:
                        members.pop(args.host, None)
        return {"changed": provider.change(operation), "group": name}
    root = provider.read()
    hosts, groups = root["hosts"], root["children"]
    if command == "list":
        return {"hosts": sorted(hosts)}
    if command == "show":
        require(args.name in hosts, f"Unknown host: {args.name}")
        return {"host": args.name, "variables": hosts[args.name],
                "groups": group_names(root, args.name)}
    if command == "search":
        needle = args.name.casefold()
        return {"hosts": sorted(n for n, v in hosts.items()
                                if needle in n.casefold() or
                                needle in v.get("ansible_host", "").casefold())}
    if command == "validate":
        return {"valid": True, "hosts": len(hosts), "groups": len(groups)}
    if command == "summary":
        return {"hosts": len(hosts), "groups": len(groups),
                "ungrouped": sum(not group_names(root, h) for h in hosts)}
    if command == "group":
        if args.group_command == "list":
            return {"groups": sorted(groups)}
        require(args.name in groups, f"Unknown group: {args.name}")
        return {"group": args.name, "hosts": sorted(groups[args.name]["hosts"])}
    raise InventoryError("Unsupported operation.")

def main(argv=None):
    common = options_parser()
    options, rest = common.parse_known_args(argv)
    if options.inventory is not None:
        options.scope = "explicit"
    args = command_parser(common).parse_args(rest)
    try:
        provider = AnsibleProvider(resolve_path(options))
        result = execute(args, provider)
    except (InventoryError, OSError) as exc:
        if options.format == "json":
            print(json.dumps({"schema_version": 1, "status": "error",
                              "error": str(exc)}, ensure_ascii=False))
        else:
            print(f"inventory: {exc}", file=sys.stderr)
        return 3
    if options.format == "json":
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
    return 0

if __name__ == "__main__":
    sys.exit(main())

