"""Fixed target-side probes. No caller-supplied code, paths or options."""

ACCOUNT_PROBE = """
import json
from pathlib import Path
def lines(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(262145)
    if len(raw) > 262144:
        raise ValueError()
    return raw.decode("utf-8").splitlines()
try:
    accounts = []
    groups = []
    for line in lines("/etc/passwd"):
        if not line or line.startswith("#"):
            continue
        name, _, uid, gid, _, _, shell = line.split(":")
        if not uid.isdecimal() or not gid.isdecimal():
            raise ValueError()
        accounts.append({"name": name, "uid": int(uid), "gid": int(gid),
                         "shell": shell})
    for line in lines("/etc/group"):
        if not line or line.startswith("#"):
            continue
        name, _, gid, members = line.split(":")
        if not gid.isdecimal():
            raise ValueError()
        if name in {"sudo", "wheel"}:
            groups.append({"name": name, "gid": int(gid),
                           "members": [m for m in members.split(",") if m]})
    if not accounts:
        raise ValueError()
    print(json.dumps({"accounts": accounts, "admin_groups": groups}))
except (OSError, ValueError):
    raise SystemExit("Local account metadata unavailable.")
"""

# Never emit complete sshd -T output: it can contain external command paths
# and site-specific arguments. The ordinary default configuration is queried,
# without inventing a connection context or using a caller-supplied -f file.
SSH_SETTINGS = ("permitrootlogin", "passwordauthentication",
                "kbdinteractiveauthentication", "pubkeyauthentication",
                "authenticationmethods", "permitemptypasswords",
                "allowtcpforwarding", "allowagentforwarding", "x11forwarding",
                "permittunnel", "gatewayports", "strictmodes", "usepam",
                "maxauthtries", "logingracetime")

SSH_CONFIG_PROBE = """
import json, subprocess
keys = """ + repr(SSH_SETTINGS) + """
try:
    result = subprocess.run(["/usr/sbin/sshd", "-T"], stdin=subprocess.DEVNULL,
                            capture_output=True, text=True, timeout=10)
    if result.returncode or len(result.stdout) > 262144:
        raise ValueError()
    settings = {}
    for line in result.stdout.splitlines():
        key, sep, value = line.partition(" ")
        if key in keys:
            if not sep or not value.strip() or key in settings:
                raise ValueError()
            settings[key] = value.strip()
    if not all(key in settings for key in ("permitrootlogin", "passwordauthentication",
                                           "pubkeyauthentication", "strictmodes")):
        raise ValueError()
    print(json.dumps(settings))
except (OSError, ValueError, subprocess.SubprocessError):
    raise SystemExit("Default sshd configuration query unavailable; check existing permissions.")
"""

# Metadata of the current account's default authorized_keys only.
# No private keys, comments or authorized_keys options are emitted.
SSH_KEYS_PROBE = r"""
import base64, hashlib, json, os, pwd, re, shlex, stat
from pathlib import Path
def read_keys(home, uid):
    directory = home / ".ssh"
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if info.st_uid != uid or info.st_mode & 0o022:
            raise ValueError()
        keyfd = os.open("authorized_keys", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                        dir_fd=fd)
        with os.fdopen(keyfd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != uid or
                    info.st_mode & 0o022 or info.st_nlink != 1):
                raise ValueError()
            raw = stream.read(131073)
            if len(raw) > 131072:
                raise ValueError()
        records, unsupported = [], 0
        for line in raw.decode("utf-8").splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            try:
                # Read only option/key/blob tokens; ignore the comment entirely.
                lexer = shlex.shlex(line, posix=True)
                lexer.whitespace_split = True
                lexer.commenters = ""
                first = next(lexer)
                pattern = r"(?:ssh-(?:rsa|ed25519|dss)|ecdsa-sha2-nistp(?:256|384|521)|sk-ssh-ed25519@openssh\.com|sk-ecdsa-sha2-nistp256@openssh\.com)"
                kind = first if re.fullmatch(pattern, first) else next(lexer)
                if not re.fullmatch(pattern, kind):
                    raise ValueError()
                blob = base64.b64decode(next(lexer), validate=True)
                length = int.from_bytes(blob[:4], "big")
                if len(blob) < 4 + length or blob[4:4+length] != kind.encode("ascii"):
                    raise ValueError()
                if len(blob) <= 4 + length:
                    raise ValueError()
                digest = base64.b64encode(hashlib.sha256(blob).digest()).decode().rstrip("=")
                records.append({"type": kind, "fingerprint": "SHA256:" + digest,
                                "options_present": kind != first})
            except (ValueError, StopIteration):
                unsupported += 1
            if len(records) + unsupported > 512:
                raise ValueError()
        return {"records": records, "unsupported_lines": unsupported,
                "mode": stat.S_IMODE(info.st_mode)}
    finally:
        os.close(fd)
try:
    uid = os.geteuid()
    account = pwd.getpwuid(uid)
    result = read_keys(Path(account.pw_dir), uid)
    result["account"] = account.pw_name
    print(json.dumps(result))
except (OSError, ValueError, KeyError):
    raise SystemExit("Default authorized_keys absent, unsafe or inaccessible.")
"""

HARDENING_KEYS = (
    "kernel.randomize_va_space", "kernel.kptr_restrict", "kernel.dmesg_restrict",
    "fs.protected_hardlinks", "fs.protected_symlinks",
    "net.ipv4.conf.all.accept_redirects", "net.ipv4.conf.all.send_redirects",
    "net.ipv6.conf.all.accept_redirects",
)


# Fixed process-link observation for the self-contained diagnostic playbook.
# No executable path, command line or environment is emitted.
PROCESS_EXE_PROBE = """import json, os
from pathlib import Path
try:
    seen = 0
    readable = 0
    unavailable = 0
    deleted = []
    with os.scandir('/proc') as entries:
        for entry in entries:
            if not entry.name.isascii() or not entry.name.isdecimal():
                continue
            seen += 1
            if seen > 4096:
                raise ValueError()
            try:
                target = os.readlink(Path(entry.path) / 'exe')
            except OSError:
                unavailable += 1
                continue
            readable += 1
            if target.endswith(' (deleted)'):
                deleted.append(int(entry.name))
                if len(deleted) > 512:
                    raise ValueError()
    if not seen:
        raise ValueError()
    print(json.dumps(dict(visible_pid_entries=seen, readable_exe_links=readable,
                          unavailable_exe_links=unavailable, deleted_suffix_pids=sorted(deleted))))
except (OSError, ValueError):
    raise SystemExit('Bounded executable-link observation unavailable.')
"""
