"""Single-target, read-only remote execution shared by SASD CLI tools."""
import ipaddress
import json
import os
from pathlib import Path
import re
import selectors
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time

from .inventory import (InventoryError, parse_document, read_regular, require,
                        valid_name, valid_address, USER_RE)

MAX_RESULT = 1024 * 1024
SSH_OPTIONS = ("-F", "/dev/null", "-o", "BatchMode=yes", "-o",
               "StrictHostKeyChecking=yes", "-o", "ForwardAgent=no", "-o",
               "ClearAllForwardings=yes", "-o", "ControlMaster=no", "-o",
               "ControlPath=none", "-o", "PasswordAuthentication=no", "-o",
               "KbdInteractiveAuthentication=no", "-o", "PreferredAuthentications=publickey", "-o", "IdentitiesOnly=no",
               "-o", "ConnectTimeout=5", "-o", "UpdateHostKeys=no",
               "-o", "ConnectionAttempts=1", "-o", "RequestTTY=no",
               "-o", "ForwardX11=no")

class RemoteError(Exception):
    """Controller or transport failure with a stable CLI exit code."""
    def __init__(self, message, code=7):
        super().__init__(message)
        self.code = code

def select_target(path, name, *, required_group=None):
    """Resolve exactly one active host, never an Ansible pattern or plugin."""
    valid_name(name)
    raw, info = read_regular(path)
    parent = path.parent.lstat()
    require(stat.S_ISDIR(parent.st_mode) and not (parent.st_mode & 0o022)
            and not (info.st_mode & 0o022)
            and parent.st_uid in {0, os.geteuid()} and info.st_uid in {0, os.geteuid()},
            "Inventory file and parent must be trusted, not group/world writable.")
    root, inactive = parse_document(raw)
    require(name not in inactive, "Host is disabled.")
    require(name in root["hosts"], "Host not present in the selected inventory.")
    if required_group is not None:
        require(name in root["children"].get(required_group, {}).get("hosts", {}),
                "Host is not a member of the required inventory group.")
    variables = root["hosts"][name]
    address = variables.get("ansible_host", name)
    require(valid_address(address), "Invalid target address.")
    user = variables.get("ansible_user")
    require(isinstance(user, str) and USER_RE.fullmatch(user) and user != "root",
            "An explicit non-root ansible_user is required for remote tools.")
    return {"name": name, "address": address, "user": user,
            "port": variables.get("ansible_port", 22)}

def clean_env():
    """Do not inherit ANSIBLE_*, Python injection or arbitrary SSH options."""
    names = ("PATH", "HOME", "USER", "LOGNAME", "SSH_AUTH_SOCK", "LANG",
             "LC_ALL", "LC_CTYPE")
    return {key: os.environ[key] for key in names if key in os.environ}

def executable(name):
    value = shutil.which(name)
    if not value:
        raise RemoteError(f"Missing controller executable: {name}", 5)
    return str(Path(value).absolute())

def run_process(argv, timeout, cwd=None, env=None):
    """Stream bounded controller output under one monotonic deadline.

    Linux/POSIX only. No shell, no unbounded output spool. On failure kill
    the local process group, not arbitrary remote processes.
    """
    started = time.monotonic()
    deadline = started + timeout
    process = subprocess.Popen(argv, cwd=cwd, env=clean_env() if env is None else env,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, start_new_session=True)
    buffers = {"stdout": bytearray(), "stderr": bytearray()}

    def remaining():
        seconds = deadline - time.monotonic()
        if seconds <= 0:
            raise RemoteError("Controller deadline exceeded; remote termination is not guaranteed.", 6)
        return seconds

    try:
        with selectors.DefaultSelector() as selector:
            for name in buffers:
                stream = getattr(process, name)
                os.set_blocking(stream.fileno(), False)
                selector.register(stream, selectors.EVENT_READ, name)
            while selector.get_map():
                events = selector.select(remaining())
                for key, _ in events:
                    remaining()
                    buffer = buffers[key.data]
                    try:
                        chunk = os.read(key.fd, min(65536, MAX_RESULT - len(buffer) + 1))
                    except BlockingIOError:
                        continue
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    if len(chunk) > MAX_RESULT - len(buffer):
                        raise RemoteError("Controller output exceeded the result limit; partial output withheld.", 7)
                    buffer.extend(chunk)
        try:
            process.wait(timeout=remaining())
        except subprocess.TimeoutExpired as exc:
            raise RemoteError("Controller deadline exceeded; remote termination is not guaranteed.", 6) from exc
    except BaseException:
        # Descendants may still hold pipes after the process leader exited.
        # Kill the original local process group even if poll() is non-None.
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        try:
            process.wait(timeout=0.5)
        except subprocess.TimeoutExpired:
            # An uninterruptible kernel wait cannot be bounded by SIGKILL.
            # Do not block the caller indefinitely waiting for it.
            pass
        raise
    finally:
        process.stdout.close()
        process.stderr.close()
    return {"rc": process.returncode,
            "stdout": buffers["stdout"].decode("utf-8", errors="replace"),
            "stderr": buffers["stderr"].decode("utf-8", errors="replace"),
            "duration_ms": round((time.monotonic() - started) * 1000)}


def prepare_ansible(directory, target, *, host_key=None):
    """Generate an isolated inventory snapshot; never load site plugins/vars."""
    inventory = directory / "hosts.json"
    inventory.write_text(json.dumps({"all": {"hosts": {"sasd_target": {
        "ansible_host": target["address"], "ansible_user": target["user"],
        "ansible_port": target["port"]}}}}), encoding="utf-8")
    inventory.chmod(0o600)
    ssh_options = SSH_OPTIONS
    if host_key is not None:
        from .host_pin import options
        ssh_options += options(directory,host_key)
    config = directory / "ansible.cfg"
    callback = Path(__file__).with_name("callbacks")
    # Path supplied by installed toolbox, not by an inventory or CLI argument.
    config.write_text("[defaults]\n"
                      "host_key_checking = True\n"
                      "bin_ansible_callbacks = True\n"
                      "stdout_callback = sasd_result\n"
                      f"callback_plugins = {callback}\n"
                      "retry_files_enabled = False\n"
                      "interpreter_python = auto_silent\n"
                      "[ssh_connection]\n"
                      f"ssh_args = {' '.join(ssh_options)}\n",
                      encoding="utf-8")
    config.chmod(0o600)
    env = clean_env()
    env.update({"ANSIBLE_CONFIG": str(config),
                "ANSIBLE_LOCAL_TEMP": str(directory / "ansible-local"), "ANSIBLE_NOCOLOR": "1",
                "ANSIBLE_HOST_KEY_CHECKING": "True",
                "ANSIBLE_LOAD_CALLBACK_PLUGINS": "1",
                "SASD_RESULT_FILE": str(directory / "result.json")})
    return inventory, env

FACT_FILTER = ["ansible_distribution", "ansible_distribution_version",
               "ansible_os_family", "ansible_kernel", "ansible_architecture",
               "ansible_python_version", "ansible_processor_vcpus",
               "ansible_memtotal_mb", "ansible_virtualization_type",
               "ansible_virtualization_role"]
# Fixed registry; callers cannot supply shell code, arbitrary modules or argv.
OPERATIONS = {
    "ping": ("ansible.builtin.ping", {}),
    "facts": ("ansible.builtin.setup", {
        "gather_subset": ["!all", "!min", "distribution", "platform", "python",
                          "hardware", "virtual"],
        "filter": FACT_FILTER}),
    "uptime": ("ansible.builtin.command", {
        "argv": ["/usr/bin/timeout", "--kill-after=2s", "10s", "uptime"]}),
    "kernel": ("ansible.builtin.command", {
        "argv": ["/usr/bin/timeout", "--kill-after=2s", "10s", "uname", "-r"]}),
}

def bounded_command(*argv, seconds=20):
    """Build a fixed read-only command spec with a remote time limit."""
    return ("ansible.builtin.command", {
        "argv": ["/usr/bin/timeout", "--kill-after=2s", f"{seconds}s",
                 "/usr/bin/env", "LC_ALL=C", *argv]})


DISK_OPERATIONS = {
    "disk.usage": bounded_command("df", "--local", "-P", "-B1"),
    "disk.inodes": bounded_command("df", "--local", "-Pi"),
    "disk.devices": bounded_command("lsblk", "--json", "--list", "--bytes",
                                    "--output", "NAME,TYPE,SIZE,FSTYPE,MOUNTPOINT,RO"),
    "disk.mounts": bounded_command("findmnt", "--json", "--list",
                                   "--output", "TARGET,FSTYPE,VFS-OPTIONS"),
    "disk.top": bounded_command("du", "-x", "-B1", "-d1", "--", "/"),
    "disk.tmp-usage": bounded_command("df", "-P", "-B1", "--", "/", "/tmp", "/var/tmp"),
    "disk.open-deleted": bounded_command("lsof", "-nP", "+L1"),
}
# Read-only mounts use the same underlying probe and a local result filter.
DISK_OPERATIONS["disk.readonly"] = DISK_OPERATIONS["disk.mounts"]


SYSTEM_OPERATIONS = {
    "cpu.info": bounded_command("lscpu", "--json"),
    "cpu.load": bounded_command("cat", "/proc/loadavg"),
    "cpu.usage": bounded_command("vmstat", "1", "2"),
    "cpu.pressure": bounded_command("cat", "/proc/pressure/cpu"),
    "cpu.io-pressure": bounded_command("cat", "/proc/pressure/io"),
    "cpu.io-statistics": bounded_command("iostat", "-xz", "-y", "1", "1"),
    "cpu.top": bounded_command("ps", "-eo", "pid,ppid,stat,pcpu,comm", "--sort=-pcpu"),
    "memory.usage": bounded_command("free", "-b"),
    "memory.info": bounded_command("cat", "/proc/meminfo"),
    "memory.swap": bounded_command("swapon", "--show", "--bytes"),
    "memory.top": bounded_command("ps", "-eo", "pid,stat,rss,pmem,comm", "--sort=-rss"),
    "memory.pressure": bounded_command("cat", "/proc/pressure/memory"),
    "memory.oom": bounded_command("journalctl", "--no-pager", "-k", "-b",
                                  "-n", "100", "--grep=Out of memory|oom-kill|Killed process"),
    "process.list": bounded_command("ps", "-eo", "pid,ppid,user,stat,pcpu,pmem,rss,comm"),
    "process.count": bounded_command("ps", "-e", "-o", "pid="),
    "process.zombies": bounded_command("ps", "-eo", "pid=,ppid=,stat=,comm="),
    "process.threads": bounded_command("ps", "-eo", "pid,nlwp,comm", "--sort=-nlwp"),
    "process.limits": bounded_command("sysctl", "kernel.pid_max", "kernel.threads-max",
                                      "fs.file-max", "fs.file-nr"),
}

# A device is an explicitly selected conventional Linux device node, not an
# arbitrary path, shell argument, partition, mapping or remote command.
SMART_DEVICE = re.compile(r"/dev/(?:sd[a-z]{1,6}|nvme[0-9]{1,5}(?:n[0-9]{1,5})?)\Z")
NVME_DEVICE = re.compile(r"/dev/nvme[0-9]{1,5}(?:n[0-9]{1,5})?\Z")


# Fixed, read-only systemd operations. No arbitrary property names or unit patterns.
SERVICE_OPERATIONS = {
    "service.list": bounded_command("systemctl", "--no-pager", "--full", "--plain",
                                    "list-units", "--type=service", "--all"),
    "service.failed": bounded_command("systemctl", "--no-pager", "--full", "--plain",
                                      "list-units", "--state=failed"),
    "service.enabled": bounded_command("systemctl", "--no-pager", "--full",
                                       "list-unit-files", "--type=service",
                                       "--state=enabled,enabled-runtime"),
    "service.timers": bounded_command("systemctl", "--no-pager", "--full", "list-timers", "--all"),
    "service.sockets": bounded_command("systemctl", "--no-pager", "--full", "list-sockets", "--all"),
}
SERVICE_STATE_PROPERTIES = ("Id", "LoadState", "ActiveState", "SubState")
SERVICE_PROPERTIES = {
    "service.status": (*SERVICE_STATE_PROPERTIES, "UnitFileState", "Result",
                       "MainPID", "ExecMainCode", "ExecMainStatus"),
    "service.verify": SERVICE_STATE_PROPERTIES,
    "service.resources": (*SERVICE_STATE_PROPERTIES, "MemoryAccounting",
                          "MemoryCurrent", "MemoryPeak", "CPUAccounting", "CPUUsageNSec",
                          "TasksAccounting", "TasksCurrent", "TasksMax",
                          "IOAccounting", "IOReadBytes", "IOWriteBytes"),
    "service.restart-count": (*SERVICE_STATE_PROPERTIES, "NRestarts"),
}
SERVICE_UNIT_OPERATIONS = frozenset((*SERVICE_PROPERTIES, "service.dependencies"))
SERVICE_UNIT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*(?:@[A-Za-z0-9][A-Za-z0-9_.:-]*)?\.service\Z")


def service_operation_spec(operation, unit):
    require(isinstance(unit, str) and len(unit) <= 255 and SERVICE_UNIT.fullmatch(unit),
            "An exact .service unit name is required; no paths, patterns or options.")
    if operation == "service.dependencies":
        return bounded_command("systemctl", "--no-pager", "--plain",
                               "list-dependencies", "--all", "--", unit)
    properties = SERVICE_PROPERTIES[operation]
    return bounded_command("systemctl", "--no-pager", "--all",
                           "show", "--property=" + ",".join(properties), "--", unit)


# Fixed network queries in the target's current network namespace.
NETWORK_OPERATIONS = {
    "network.interfaces": bounded_command("ip", "-j", "link", "show"),
    "network.addresses": bounded_command("ip", "-j", "address", "show"),
    "network.routes": bounded_command("ip", "-j", "-4", "route", "show", "table", "all"),
    "network.routes6": bounded_command("ip", "-j", "-6", "route", "show", "table", "all"),
    "network.listeners": bounded_command("ss", "-H", "-lntu"),
    "network.connections": bounded_command("ss", "-H", "-ntu"),
    "network.statistics": bounded_command("ip", "-j", "-s", "link", "show"),
    "network.neighbors": bounded_command("ip", "-j", "neigh", "show"),
    "network.dns-config": bounded_command("cat", "/etc/resolv.conf"),
    "network.forwarding": bounded_command("sysctl", "net.ipv4.ip_forward",
                                            "net.ipv6.conf.all.forwarding"),
    "network.bridges": bounded_command("ip", "-j", "link", "show", "type", "bridge"),
    "network.time-sync": bounded_command("timedatectl", "show",
                                          "--property=CanNTP,NTP,NTPSynchronized"),
    "network.firewall-status": bounded_command("nft", "-j", "list", "ruleset"),
}
NETWORK_OPERATIONS["network.errors"] = NETWORK_OPERATIONS["network.statistics"]
DNS_LABEL = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\Z")


def network_name_spec(query_name):
    """Only one literal DNS name; no shell, arbitrary arguments or DNS scanning."""
    require(isinstance(query_name, str) and 1 <= len(query_name) <= 254,
            "An explicit DNS name is required.")
    name = query_name[:-1] if query_name.endswith(".") else query_name
    require(len(name) <= 253 and all(DNS_LABEL.fullmatch(label) for label in name.split(".")),
            "Invalid DNS name; use ASCII DNS labels or IDNA form.")
    return bounded_command("getent", "ahosts", "--", query_name)


# Bounded journal queries: no follow, arbitrary file, filter or command options.
JOURNAL_FIELDS = "MESSAGE,PRIORITY,_SYSTEMD_UNIT,SYSLOG_IDENTIFIER,_TRANSPORT"
JOURNAL_LIMIT = 100


def journal_messages(*filters):
    return bounded_command("journalctl", "--no-pager", "--output=json",
                           "--output-fields=" + JOURNAL_FIELDS,
                           "--lines=" + str(JOURNAL_LIMIT), *filters)


LOG_OPERATIONS = {
    "log.usage": bounded_command("du", "-x", "-B1", "-d1", "--", "/var/log"),
    "log.journal-usage": bounded_command("journalctl", "--no-pager", "--disk-usage"),
    "log.errors": journal_messages("--boot=0", "--priority=0..3"),
    "log.warnings": journal_messages("--boot=0", "--priority=4..4"),
    "log.kernel": journal_messages("--boot=0", "--dmesg"),
    "log.boots": bounded_command("journalctl", "--no-pager", "--list-boots"),
    "log.rotation-status": bounded_command("systemctl", "--no-pager", "--full",
                                           "list-timers", "--all", "--", "logrotate.timer"),
    "log.journal-status": bounded_command("systemctl", "--no-pager", "--all", "show",
                                          "--property=Id,LoadState,ActiveState,SubState",
                                          "--", "systemd-journald.service"),
    "log.forwarding-status": bounded_command("systemctl", "--no-pager", "--plain",
                    "--full", "list-units", "--type=service", "--all", "--",
                    "rsyslog.service", "syslog-ng.service", "systemd-journal-upload.service",
                    "systemd-journal-remote.service"),
    "log.integrity": bounded_command("journalctl", "--no-pager", "--verify"),
}


def log_operation_spec(operation, unit=None, boot_index=None):
    if operation == "log.unit":
        require(boot_index is None, "Boot selection is not supported for unit query.")
        require(isinstance(unit, str) and len(unit) <= 255 and SERVICE_UNIT.fullmatch(unit),
                "An exact .service unit name is required.")
        return journal_messages("--boot=0", "--unit=" + unit)
    require(unit is None, "Unit argument not supported for this log operation.")
    if operation == "log.boot":
        require(type(boot_index) is int and -20 <= boot_index <= 0,
                "Boot index must be an integer from -20 to 0.")
        return journal_messages("--boot=" + str(boot_index))
    require(boot_index is None, "Boot index not supported for this log operation.")
    return LOG_OPERATIONS[operation]


# Package provider registry. Values are fixed commands, never caller argv.
PACKAGE_MANAGER_IDS = {"debian": "apt", "ubuntu": "apt", "rocky": "dnf",
                       "opensuse-leap": "zypper", "opensuse-tumbleweed": "zypper",
                       "opensuse": "zypper"}
PACKAGE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9+_.-]{0,199}(?::[a-z0-9][a-z0-9-]{0,31})?\Z")
DPKG_FORMAT = r"${Package}\t${Architecture}\t${Version}\t${db:Status-Status}\n"
RPM_FORMAT = r"%{NAME}\t%{ARCH}\t%{EPOCHNUM}:%{VERSION}-%{RELEASE}\n"


def package_command(*argv):
    module, arguments = bounded_command(*argv)
    # Dpkg format includes literal dollar expressions; never expand them.
    arguments["expand_argument_vars"] = False
    return module, arguments


PACKAGE_LIST = {
    "apt": package_command("dpkg-query", "-W", "-f=" + DPKG_FORMAT),
    "dnf": package_command("rpm", "-qa", "--qf", RPM_FORMAT),
    "zypper": package_command("rpm", "-qa", "--qf", RPM_FORMAT),
}
PACKAGE_QUERIES = {
    "apt": {
        "updates": package_command("apt-get", "--simulate", "--no-download", "upgrade"),
        "cache-size": package_command("du", "-sx", "-B1", "--", "/var/cache/apt/archives"),
        "broken": package_command("dpkg", "--audit"),
    },
    "dnf": {
        "updates": package_command("dnf", "--cacheonly", "--noplugins", "check-update"),
        "security-updates": package_command("dnf", "--cacheonly", "--noplugins",
                                             "updateinfo", "--list", "--available", "security"),
        "cache-size": package_command("du", "-sx", "-B1", "--", "/var/cache/dnf"),
        "broken": package_command("dnf", "--cacheonly", "--noplugins", "check"),
        "repositories": package_command("dnf", "--cacheonly", "--noplugins", "repolist", "--all"),
    },
    "zypper": {
        "updates": package_command("zypper", "--non-interactive", "--no-refresh",
                                    "--no-cd", "list-updates"),
        "security-updates": package_command("zypper", "--non-interactive", "--no-refresh",
                                             "--no-cd", "list-patches", "--category", "security"),
        "cache-size": package_command("du", "-sx", "-B1", "--", "/var/cache/zypp/packages"),
        "repositories": package_command("zypper", "--non-interactive", "--no-refresh", "repos"),
    },
}


def package_operation_spec(operation, manager=None, package_name=None):
    if operation == "package.manager":
        require(manager is None and package_name is None, "Manager detection takes no arguments.")
        return package_command("cat", "/etc/os-release")
    require(manager in PACKAGE_LIST, "Unsupported package provider.")
    command = operation.split(".", 1)[1]
    if command in {"info", "installed", "verify"}:
        require(isinstance(package_name, str) and PACKAGE_NAME.fullmatch(package_name),
                "Exact package name required; no paths, patterns, versions or options.")
        require(manager == "apt" or ":" not in package_name, "Architecture suffix is APT-only.")
    else:
        require(package_name is None, "Package name is not supported for this operation.")
    if command in {"list", "info", "installed"}:
        return PACKAGE_LIST[manager]
    if command == "verify":
        if manager == "apt":
            return package_command("dpkg", "--verify", "--", package_name)
        return package_command("rpm", "-V", "--noscripts", "--", package_name)
    require(command in PACKAGE_QUERIES[manager], "Operation not supported by this package provider.")
    return PACKAGE_QUERIES[manager][command]


# Explicit certificate-only locations; never arbitrary input files or URLs.
CERT_FILE = re.compile(
    r"(?:/etc/(?:ssl/certs|pki/tls/certs)/[A-Za-z0-9][A-Za-z0-9_.-]{0,199}\.(?:pem|crt)"
    r"|/etc/letsencrypt/live/[A-Za-z0-9][A-Za-z0-9_.-]{0,199}/cert\.pem)\Z")


def certificate_operation_spec(operation, certificate_path):
    require(operation == "certificate.inspect", "Unknown certificate query.")
    require(isinstance(certificate_path, str) and CERT_FILE.fullmatch(certificate_path)
            and ".." not in certificate_path and not certificate_path.endswith("/privkey.pem"),
            "Select a certificate in a supported certificate directory, not a key or arbitrary path.")
    return bounded_command("openssl", "x509", "-in", certificate_path, "-noout",
                           "-dates", "-subject", "-issuer", "-nameopt", "RFC2253",
                           "-fingerprint", "-sha256")


# Fixed, bounded read of the deliberately separate, sanitized evidence file.
# No caller paths, backup configuration, password files or provider access.
BACKUP_EVIDENCE_READER = """
import os, stat, sys
from pathlib import Path
path = Path("/var/lib/sasd-backup-evidence/status.json")
limit = 262144
try:
    parent = path.parent.lstat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != 0 or parent.st_mode & 0o022:
        raise ValueError()
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or
                info.st_mode & 0o027 or info.st_nlink != 1):
            raise ValueError()
        data = stream.read(limit + 1)
        if not data or len(data) > limit:
            raise ValueError()
    sys.stdout.buffer.write(data)
except (OSError, ValueError):
    print("Backup evidence absent, inaccessible or unsafe.", file=sys.stderr)
    sys.exit(1)
"""
BACKUP_OPERATIONS = {
    "backup.evidence": bounded_command("python3", "-I", "-c", BACKUP_EVIDENCE_READER),
}


from .security_probes import ACCOUNT_PROBE, SSH_CONFIG_PROBE, SSH_KEYS_PROBE, HARDENING_KEYS

SECURITY_OPERATIONS = {
    "security.accounts": bounded_command("python3", "-I", "-c", ACCOUNT_PROBE),
    "security.ssh-status": bounded_command("python3", "-I", "-c", SSH_CONFIG_PROBE),
    "security.ssh-keys": bounded_command("python3", "-I", "-c", SSH_KEYS_PROBE),
    "security.login-history": bounded_command("last", "-w", "-n", "50"),
    "security.failed-logins": journal_messages(
        "--boot=0", "--unit=ssh.service", "--unit=sshd.service",
        "--unit=sasd-sshd.service",
        "--grep=Failed password|Failed publickey|Invalid user|authentication failure"),
    "security.integrity": bounded_command("systemctl", "--no-pager", "--full",
        "list-timers", "--all", "--", "sasd-integrity.timer", "aidecheck.timer", "aide.timer"),
    "security.security-services": bounded_command("systemctl", "--no-pager", "--plain",
        "--full", "list-units", "--type=service", "--all", "--",
        "apparmor.service", "auditd.service", "fail2ban.service", "nftables.service",
        "firewalld.service", "sasd-integrity.service", "sasd-health.service"),
    "security.hardening": bounded_command("sysctl", *HARDENING_KEYS),
}


from .hardware_probes import HARDWARE_COMMANDS, HARDWARE_PROBE

HARDWARE_OPERATIONS = {
    "hardware." + command: bounded_command("python3", "-I", "-c", HARDWARE_PROBE, command)
    for command in HARDWARE_COMMANDS
}
# Reuse the existing filtered Ansible fact collection.
HARDWARE_OPERATIONS["hardware.virtualization"] = OPERATIONS["facts"]


# Local libvirt connection on the selected Ansible target only.
VM_URI = "qemu:///system"
VM_QUERIES = {
    "list": ("list", "--all", "--name"),
    "provider": ("version",),
    "networks": ("net-list", "--all"),
    "pools": ("pool-list", "--all"),
}
VM_DOMAIN_QUERIES = {
    "status": ("domstate", "--reason"),
    "resources": ("dominfo",),
    "cpu": ("domstats", "--raw", "--cpu-total", "--vcpu"),
    "memory": ("dommemstat",),
    "storage": ("domblklist", "--details"),
    "snapshots": ("snapshot-list", "--name"),
}
VM_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")


def vm_operation_spec(operation, vm_name=None):
    command = operation.removeprefix("vm.")
    if command in VM_DOMAIN_QUERIES:
        require(isinstance(vm_name, str) and VM_NAME.fullmatch(vm_name)
                and not vm_name.isdecimal(),
                "Exact VM name or UUID required; numeric runtime IDs and patterns are unsupported.")
        arguments = (*VM_DOMAIN_QUERIES[command], vm_name)
    else:
        require(command in VM_QUERIES and vm_name is None, "Invalid VM operation or unrelated VM name.")
        arguments = VM_QUERIES[command]
    return bounded_command("virsh", "--readonly", "--connect", VM_URI, *arguments)


from .container_probes import CONTAINER_PROBE, ENGINES, DETAILS, COMMANDS


def container_operation_spec(operation, engine=None, container_id=None):
    command = operation.removeprefix("container.")
    require(command in COMMANDS, "Unknown container operation.")
    if command == "provider":
        require(engine is None and container_id is None, "Provider discovery takes no engine or ID.")
    else:
        require(engine in ENGINES, "Explicit docker or podman engine required.")
        if command in DETAILS:
            require(isinstance(container_id, str) and re.fullmatch(r"[a-f0-9]{64}", container_id),
                    "Select a full 64-character lowercase container ID.")
        else:
            require(container_id is None, "Container ID not supported for this operation.")
    return bounded_command("python3", "-I", "-c", CONTAINER_PROBE, engine or "none",
                           command, container_id or "-")


from .dhcp_probes import DHCP_PROBE

DNS_TYPES = ("A", "AAAA", "PTR", "CNAME", "MX", "NS", "SOA", "TXT", "SRV", "CAA", "DS", "DNSKEY")
DNS_DIRECT = ("server", "records", "reverse", "dnssec", "latency")
DHCP_FILE_COMMANDS = ("leases", "pool", "expired", "conflicts", "interfaces")


def dns_operation_spec(operation, query_name, dns_server, record_type):
    command = operation.removeprefix("dns.")
    require(command in DNS_DIRECT, "Unknown direct DNS query.")
    require(isinstance(dns_server, str) and "%" not in dns_server, "Explicit DNS server IP required.")
    try:
        server = str(ipaddress.ip_address(dns_server))
    except ValueError as exc:
        raise InventoryError("DNS server must be a literal IPv4 or IPv6 address.") from exc
    if command == "reverse":
        require(isinstance(query_name, str) and "%" not in query_name, "Reverse lookup requires a literal IP.")
        try:
            name = ipaddress.ip_address(query_name).reverse_pointer + "."
        except ValueError as exc:
            raise InventoryError("Reverse lookup requires a literal IP.") from exc
        require(record_type is None, "Reverse lookup has fixed PTR type.")
        kind = "PTR"
    else:
        network_name_spec(query_name)
        name = query_name.rstrip(".") + "."
        kind = record_type if record_type is not None else "A"
        require(kind in DNS_TYPES, "Unsupported DNS record type.")
    flags = ["+noall", "+comments", "+answer", "+stats", "+nosearch",
             "+nomultiline", "+time=3", "+tries=1"]
    if command == "dnssec":
        flags.append("+dnssec")
    return bounded_command("dig", "-r", "@" + server, "-q", name, "-t", kind, *flags)


DHCP_OPERATIONS = {
    "dhcp." + command: bounded_command("python3", "-I", "-c", DHCP_PROBE, command)
    for command in DHCP_FILE_COMMANDS
}
DHCP_OPERATIONS["dhcp.errors"] = journal_messages("--boot=0", "--unit=sasd-dhcp.service",
                                                  "--priority=0..4")


from .web_probes import WEB_BINARIES, WEB_PROBE

WEB_UNIT = re.compile(r"(?:apache2|httpd|nginx|php(?:[0-9]{1,2}\.[0-9]{1,2})?-fpm)\.service\Z")


def web_operation_spec(operation, binary=None, unit=None):
    command = operation.removeprefix("web.")
    if command == "errors":
        require(binary is None and isinstance(unit, str) and WEB_UNIT.fullmatch(unit),
                "Exact supported web/PHP service unit required.")
        return journal_messages("--boot=0", "--unit=" + unit, "--priority=0..4")
    require(unit is None, "Unit not supported for this web operation.")
    if command == "version":
        require(binary in WEB_BINARIES, "Explicit supported web/PHP executable required.")
    else:
        require(command in {"provider", "workers"} and binary is None,
                "Invalid web operation or binary argument.")
    return bounded_command("python3", "-I", "-c", WEB_PROBE, command, binary or "-")


from .db_probes import DB_ENGINES, DB_PROBE

DB_UNIT = re.compile(r"(?:mariadb|mysql|postgresql(?:-[0-9]{1,2}|@[0-9]{1,2}-[A-Za-z0-9_.-]{1,64})?)\.service\Z")


def db_operation_spec(operation, engine=None, port=None, unit=None):
    command = operation.removeprefix("db.")
    if command == "errors":
        require(engine is None and port is None and isinstance(unit, str) and DB_UNIT.fullmatch(unit),
                "Exact supported database unit required.")
        return journal_messages("--boot=0", "--unit=" + unit, "--priority=0..4")
    require(unit is None, "Unit not supported for this database operation.")
    if command == "provider":
        require(engine is None and port is None, "Provider takes no engine or port.")
    else:
        require(command in {"tcp", "ping"} and engine in DB_ENGINES
                and type(port) is int and 1 <= port <= 65535,
                "Explicit database engine and valid local port required.")
    return bounded_command("python3", "-I", "-c", DB_PROBE, command,
                           engine or "-", str(port) if port is not None else "-")


from .raid_probes import RAID_PROBE

RAID_OPERATIONS = {"raid.observe": bounded_command("python3", "-I", "-c", RAID_PROBE)}


# Fixed LVM report commands. Metadata-only queries avoid device-mapper
# communication. The separate live report uses normal lvs.
LVM_FIELDS = {
    "pv": ("pv_name", "vg_name", "pv_size", "pv_free", "pv_attr"),
    "vg": ("vg_name", "vg_size", "vg_free", "pv_count", "lv_count", "vg_attr"),
    "lv": ("vg_name", "lv_name", "lv_size", "lv_attr", "origin", "pool_lv"),
}
LVM_FIELDS["usage"] = LVM_FIELDS["lv"] + ("data_percent", "metadata_percent")
LVM_OPERATIONS = {
    "lvm." + kind: bounded_command(
        {"pv": "pvs", "vg": "vgs", "lv": "lvs", "usage": "lvs"}[kind],
        *(("--readonly",) if kind != "usage" else ()),
        "--reportformat", "json", "--units", "b", "--nosuffix",
        "--options", ",".join(fields))
    for kind, fields in LVM_FIELDS.items()
}


from .cgroup_probes import CG_COMMANDS, CG_PROBE, HOST_SAMPLE


def valid_cgroup(path):
    return isinstance(path, str) and (path == "/" or (
        len(path) <= 512 and path.startswith("/") and all(
            re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.@:-]{0,127}", part)
            for part in path[1:].split("/"))))


def cgroup_operation_spec(operation, group):
    command = operation.removeprefix("cgroup.")
    require(command in CG_COMMANDS and valid_cgroup(group),
            "Exact cgroup path required, relative to the visible cgroup v2 root.")
    return bounded_command("python3", "-I", "-c", CG_PROBE, command, group)


SYSTEM_OPERATIONS["cpu.sample"] = bounded_command("python3", "-I", "-c", HOST_SAMPLE)


def operation_spec(operation, device=None, *, unit=None, query_name=None, boot_index=None,
                   manager=None, package_name=None, certificate_path=None, vm_name=None,
                   engine=None, container_id=None, dns_server=None, record_type=None, web_binary=None,
                   db_engine=None, db_port=None, cgroup=None):
    if operation.startswith("cgroup."):
        require(all(value is None for value in (device, unit, query_name, boot_index,
                manager, package_name, certificate_path, vm_name, engine, container_id,
                dns_server, record_type, web_binary, db_engine, db_port)), "Unrelated cgroup arguments.")
        return cgroup_operation_spec(operation, cgroup)
    require(cgroup is None, "Cgroup argument not supported.")
    if operation.startswith("db."):
        require(all(value is None for value in (device, query_name, boot_index, manager,
                package_name, certificate_path, vm_name, engine, container_id, dns_server,
                record_type, web_binary)), "Unrelated database arguments.")
        return db_operation_spec(operation, db_engine, db_port, unit)
    require(db_engine is None and db_port is None, "Database arguments not supported.")
    if operation.startswith("web."):
        require(all(value is None for value in (device, query_name, boot_index, manager,
                package_name, certificate_path, vm_name, engine, container_id, dns_server,
                record_type)), "Unrelated web arguments.")
        return web_operation_spec(operation, web_binary, unit)
    require(web_binary is None, "Web binary argument not supported.")
    if operation.startswith("dns."):
        require(all(value is None for value in (device, unit, boot_index, manager,
                package_name, certificate_path, vm_name, engine, container_id)), "Unrelated DNS arguments.")
        return dns_operation_spec(operation, query_name, dns_server, record_type)
    require(dns_server is None and record_type is None, "Direct DNS arguments not supported.")
    if operation.startswith("container."):
        require(all(value is None for value in (device, unit, query_name, boot_index,
                manager, package_name, certificate_path, vm_name)), "Unrelated container arguments.")
        return container_operation_spec(operation, engine, container_id)
    require(engine is None and container_id is None, "Container arguments not supported.")
    if operation.startswith("vm."):
        require(all(value is None for value in (device, unit, query_name, boot_index,
                manager, package_name, certificate_path)), "Unrelated VM query arguments.")
        return vm_operation_spec(operation, vm_name)
    require(vm_name is None, "VM name not supported for this operation.")
    if operation.startswith("certificate."):
        require(all(value is None for value in (device, unit, query_name, boot_index,
                                                manager, package_name)), "Unrelated certificate arguments.")
        return certificate_operation_spec(operation, certificate_path)
    require(certificate_path is None, "Certificate path not supported by this operation.")
    if operation.startswith("package."):
        require(device is None and unit is None and query_name is None and boot_index is None,
                "Unrelated arguments not allowed for package query.")
        return package_operation_spec(operation, manager, package_name)
    require(manager is None and package_name is None, "Package arguments not supported.")
    if operation.startswith("log."):
        require(device is None and query_name is None, "Device/name not allowed for log query.")
        return log_operation_spec(operation, unit, boot_index)
    require(boot_index is None, "Boot index not supported for this operation.")
    if operation == "network.dns":
        require(device is None and unit is None, "Device/unit not allowed for DNS.")
        return network_name_spec(query_name)
    require(query_name is None, "DNS name is not supported for this operation.")
    if operation == "maintenance.service-activation-observe":
        require(device is None,"Device argument not supported for activation observation.")
        from .service_activation import observation_spec
        return observation_spec(unit)
    if operation == "maintenance.service-recovery-observe":
        require(device is None, "Device argument is not supported for recovery observation.")
        from .service_recovery import observation_spec
        return observation_spec(unit)
    if operation in SERVICE_UNIT_OPERATIONS:
        require(device is None, "Device argument is not supported for service operations.")
        return service_operation_spec(operation, unit)
    require(unit is None, "Unit argument is not supported for this operation.")
    if operation in {"disk.health", "disk.nvme"}:
        pattern = NVME_DEVICE if operation == "disk.nvme" else SMART_DEVICE
        require(isinstance(device, str) and pattern.fullmatch(device),
                "Explicit whole-disk or NVMe device required; unsupported device path.")
        if operation == "disk.health":
            return bounded_command("smartctl", "-j", "-H", device)
        return bounded_command("nvme", "smart-log", device, "--output-format=json")
    require(device is None, "Device argument is not supported for this operation.")
    if operation == "maintenance.service-activation-privileged-check":
        return bounded_command("/usr/bin/sudo","-n","--",
                               "/usr/local/libexec/sasd/service-activation-check","--check-delegated",seconds=20)
    if operation in {"maintenance.dnf-lock-check","maintenance.zypper-lock-check"}:
        from . import rpm_cache_privileged
        return rpm_cache_privileged.operation_spec(operation)
    if operation in {"maintenance.dnf-cache-observe","maintenance.zypper-cache-observe"}:
        from . import rpm_cache_preflight
        return rpm_cache_preflight.operation_spec(operation)
    if operation == "maintenance.deleted-open-log-privileged-check":
        return bounded_command("/usr/bin/sudo","-n","--",
                               "/usr/local/libexec/sasd/log-reopen-check","--check-delegated",seconds=25)
    if operation == "maintenance.deleted-open-log-observe":
        from . import log_reopen
        return log_reopen.operation_spec()
    if operation in {"maintenance.service-stability-observe","maintenance.service-lab-http"}:
        from . import service_postcheck
        return service_postcheck.state_spec() if operation == service_postcheck.STATE_OPERATION else service_postcheck.functional_spec()
    if operation == "maintenance.service-privileged-check":
        return bounded_command("/usr/bin/sudo", "-n", "--",
                               "/usr/local/libexec/sasd/service-recovery-check", "--check-delegated", seconds=25)
    if operation == "maintenance.scratch-privileged-check":
        return bounded_command("/usr/bin/sudo","-n","--",
                               "/usr/local/libexec/sasd/scratch-check","--check-delegated",seconds=40)
    if operation == "maintenance.apt-postcheck":
        return bounded_command("/usr/bin/df","--local","-P","-B1","--","/")
    if operation == "maintenance.apt-privileged-check":
        return bounded_command("/usr/bin/sudo", "-n", "--",
                               "/usr/local/libexec/sasd/apt-cache-check", "--check-delegated", seconds=25)
    if operation == "maintenance.apt-preflight":
        from .apt_preflight import TARGET
        return bounded_command("/usr/bin/python3", "-I", "-c", TARGET)
    return {**OPERATIONS, **DISK_OPERATIONS, **SYSTEM_OPERATIONS,
            **SERVICE_OPERATIONS, **NETWORK_OPERATIONS, **BACKUP_OPERATIONS,
            **SECURITY_OPERATIONS, **HARDWARE_OPERATIONS, **DHCP_OPERATIONS, **RAID_OPERATIONS, **LVM_OPERATIONS}[operation]


def ansible_probe(target, operation, timeout, device=None, *, unit=None, query_name=None,
                  boot_index=None, manager=None, package_name=None, certificate_path=None, vm_name=None,
                  engine=None, container_id=None, dns_server=None, record_type=None, web_binary=None,
                  db_engine=None, db_port=None, cgroup=None, host_key=None):
    if operation in {"maintenance.apt-preflight","maintenance.apt-privileged-check","maintenance.apt-postcheck","maintenance.scratch-privileged-check","maintenance.service-recovery-observe","maintenance.service-privileged-check","maintenance.service-stability-observe","maintenance.service-lab-http","maintenance.deleted-open-log-observe","maintenance.deleted-open-log-privileged-check","maintenance.dnf-cache-observe","maintenance.zypper-cache-observe","maintenance.dnf-lock-check","maintenance.zypper-lock-check","maintenance.service-activation-observe","maintenance.service-activation-privileged-check"}:
        from .host_pin import decode
        decode(host_key)
    else:
        require(host_key is None, "Pinned SSH is reserved for maintenance probes.")
    module, arguments = operation_spec(operation, device, unit=unit, query_name=query_name,
                                       boot_index=boot_index, manager=manager, package_name=package_name,
                                       certificate_path=certificate_path, vm_name=vm_name,
                                       engine=engine, container_id=container_id,
                                       dns_server=dns_server, record_type=record_type, web_binary=web_binary,
                                       db_engine=db_engine, db_port=db_port, cgroup=cgroup)
    ansible = executable("ansible")
    executable("ssh")
    with tempfile.TemporaryDirectory(prefix="sasd-ad-hoc-", dir="/tmp" if host_key is not None else None) as work:
        directory = Path(work)
        inventory, env = (prepare_ansible(directory, target, host_key=host_key)
                          if host_key is not None else prepare_ansible(directory, target))
        # SSH only, explicit one-host alias, no become, no dynamic inventory.
        outcome = run_process([ansible, "sasd_target", "-i", str(inventory),
                               "-c", "ssh", "-f", "1", "-T", "5",
                               "-m", module, "-a", json.dumps(arguments)],
                              timeout, cwd=directory, env=env)
        result_path = directory / "result.json"
        if not result_path.exists():
            raise RemoteError("Ansible returned no structured host result; "
                              f"controller rc={outcome['rc']}.")
        try:
            raw, _ = read_regular(result_path)
            result = json.loads(raw)
        except (ValueError, InventoryError, OSError, RecursionError) as exc:
            raise RemoteError("Invalid structured Ansible result.") from exc
        if not isinstance(result, dict) or set(result) != {"host", "status", "data"} or result.get("host") != "sasd_target":
            raise RemoteError("Unexpected Ansible result target.")
        status = result.get("status")
        data = result.get("data")
        if status not in {"ok", "failed", "unreachable", "skipped"} or not isinstance(data, dict):
            raise RemoteError("Unexpected Ansible result format.")
        code = 4 if status == "unreachable" else 7
        if status == "ok" and outcome["rc"] == 0:
            if module == "ansible.builtin.command" and (type(data.get("rc")) is not int or data["rc"] != 0):
                raise RemoteError("Successful command result lacks a consistent native exit code.")
            if module == "ansible.builtin.ping" and data.get("ping") != "pong":
                raise RemoteError("Successful ping result lacks pong evidence.")
            if module == "ansible.builtin.setup" and not isinstance(data.get("ansible_facts"), dict):
                raise RemoteError("Successful facts result lacks structured evidence.")
            if any(data.get(flag) for flag in ("failed", "unreachable", "skipped")):
                raise RemoteError("Contradictory successful Ansible result.")
            code = 0
        # The command module reports changed=True by default; these are fixed
        # read-only probes, not configuration changes.
        return {"status": "ok" if code == 0 else status if status != "ok" else "failed",
                "exit_code": code, "backend_rc": outcome["rc"],
                "duration_ms": outcome["duration_ms"], "data": data}

# Fixed child program isolates DNS resolution in a bounded local subprocess.
NETWORK_PROBE = """
import json, socket, sys
mode, address, port = sys.argv[1:]
port = int(port)
if mode == "dns":
    records = socket.getaddrinfo(address, port, type=socket.SOCK_STREAM)
    print(json.dumps({"addresses": sorted({r[4][0] for r in records})}))
else:
    with socket.create_connection((address, port), timeout=4) as connection:
        print(json.dumps({"peer": connection.getpeername()[0], "port": port}))
"""

def local_probe(target, operation, timeout):
    if operation in {"dns", "tcp", "reachability"}:
        mode = "dns" if operation == "dns" else "tcp"
        outcome = run_process([sys.executable, "-I", "-c", NETWORK_PROBE,
                               mode, target["address"], str(target["port"])], timeout)
        if outcome["rc"] != 0:
            return {"status": "failed", "exit_code": 4, "backend_rc": outcome["rc"],
                    "duration_ms": outcome["duration_ms"],
                    "data": {"message": "DNS or TCP probe failed."}}
        try:
            data = json.loads(outcome["stdout"])
        except ValueError as exc:
            raise RemoteError("Invalid network probe output.") from exc
    elif operation == "ssh-check":
        outcome = run_process([executable("ssh"), *SSH_OPTIONS, "-p",
                               str(target["port"]), "-l", target["user"], "--",
                               target["address"], "true"], timeout)
        if outcome["rc"] != 0:
            return {"status": "failed", "exit_code": 4, "backend_rc": outcome["rc"],
                    "duration_ms": outcome["duration_ms"],
                    "data": {"message": "SSH authentication, host trust or remote true command failed."}}
        data = {"ssh_command_completed": True}
    else:
        raise RemoteError("Unknown local operation.")
    return {"status": "ok", "exit_code": 0, "backend_rc": outcome["rc"],
            "duration_ms": outcome["duration_ms"], "data": data}
