"""Local, deny-by-default maintenance eligibility checks.

No authorization token, remote dispatch, privileged operation or policy writer.
The OS privilege boundary on each target is a separate future requirement.
"""
from datetime import datetime, timedelta, timezone
import hashlib
import ipaddress
import json
import os
import re
import stat

from . import inventory, host_pin, service_recovery, log_reopen, service_activation

POLICY_PATH = "/etc/sasd-ansible/maintenance-policy.json"
MAX_BYTES = 256 * 1024
MAX_GRANTS = 256
MAX_VALIDITY = timedelta(days=30)
SUPPORTED = {
    "maintain/filesystem/apt-cache-cleanup": "apt-download-cache",
    "maintain/filesystem/tmp-scratch-cleanup": "dedicated-sasd-scratch",
    service_recovery.ID: "failed-service-start",
    service_activation.ID: "inactive-service-activation-review",
    log_reopen.ID: "deleted-open-log",
    "maintain/filesystem/dnf-cache-cleanup": "dnf-download-cache",
    "maintain/filesystem/zypper-cache-cleanup": "zypper-download-cache",
}
REFERENCE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}\Z")
SHA256 = re.compile(r"[a-f0-9]{64}\Z")
UTC = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z\Z")


def require(condition, message):
    inventory.require(condition, message)


def trusted_directory(info):
    return stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022


def trusted_file(info):
    return (stat.S_ISREG(info.st_mode) and info.st_uid == 0
            and info.st_nlink == 1 and stat.S_IMODE(info.st_mode) in {0o600, 0o640, 0o644})


def read_policy():
    """Open fixed root-owned path component by component using dirfds.

    No caller-controlled paths, symlink traversal, home or environment override.
    Root-controlled mount/ACL/filesystem and installed code remain trusted.
    """
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    directory = os.open("/", flags)
    try:
        require(trusted_directory(os.fstat(directory)), "Untrusted policy directory.")
        parts = POLICY_PATH.split("/")[1:]
        for component in parts[:-1]:
            child = os.open(component, flags, dir_fd=directory)
            os.close(directory)
            directory = child
            require(trusted_directory(os.fstat(directory)), "Untrusted policy directory.")
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                     dir_fd=directory)
        with os.fdopen(fd, "rb") as stream:
            before = os.fstat(stream.fileno())
            require(trusted_file(before), "Policy must be a root-owned regular file with mode 0600, 0640 or 0644.")
            raw = stream.read(MAX_BYTES + 1)
            after = os.fstat(stream.fileno())
        require(len(raw) <= MAX_BYTES and before.st_size == len(raw)
                and (before.st_size, before.st_mtime_ns, before.st_ctime_ns, before.st_mode,
                     before.st_uid, before.st_nlink) ==
                    (after.st_size, after.st_mtime_ns, after.st_ctime_ns, after.st_mode,
                     after.st_uid, after.st_nlink) and trusted_file(after),
                "Policy is oversized or changed while being read.")
        return raw
    finally:
        os.close(directory)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate maintenance policy key.")
        result[key] = value
    return result


def timestamp(value):
    require(isinstance(value, str) and UTC.fullmatch(value),
            "Use exact UTC timestamps YYYY-MM-DDTHH:MM:SSZ.")
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise inventory.InventoryError("Invalid maintenance policy timestamp.") from exc


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def parse(raw, catalog):
    """Validate every grant against the registered maintenance file snapshot."""
    require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_BYTES, "Invalid policy size.")
    try:
        document = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise inventory.InventoryError("Invalid maintenance policy JSON.") from exc
    require(isinstance(document, dict) and set(document) == {"schema_version", "grants"}
            and type(document["schema_version"]) is int and document["schema_version"] == 2,
            "Unsupported maintenance policy schema.")
    grants = document["grants"]
    require(isinstance(grants, list) and len(grants) <= MAX_GRANTS, "Invalid maintenance grant count.")
    rows = {row["id"]: row for row in catalog["playbooks"]}
    seen = set()
    references = set()
    for grant in grants:
        require(isinstance(grant, dict) and set(grant) == {
            "host", "address", "ssh_user", "ssh_port", "controller_uid",
            "playbook_id", "playbook_sha256", "approval_ref", "not_before_utc",
            "expires_at_utc", "constraints", "ssh_host_ed25519"},
            "Invalid maintenance grant fields.")
        host = grant["host"]
        inventory.valid_name(host)
        address = grant["address"]
        require(isinstance(address, str) and "%" not in address,
                "Maintenance requires a literal unscoped IP address.")
        try:
            ip = ipaddress.ip_address(address)
        except ValueError as exc:
            raise inventory.InventoryError("Maintenance requires a literal IP address.") from exc
        require(str(ip) == address and not (ip.is_unspecified or ip.is_multicast or ip.is_loopback
                or ip.is_link_local or (ip.version == 4 and address == "255.255.255.255")),
                "Use a canonical unicast target IP, not a local or special address.")
        user = grant["ssh_user"]
        require(isinstance(user, str) and inventory.USER_RE.fullmatch(user) and user != "root",
                "Maintenance requires an explicit non-root SSH account.")
        require(integer(grant["ssh_port"], 1, 65535)
                and integer(grant["controller_uid"], 1, 2**32-2),
                "Invalid port or non-root controller UID.")
        identity = grant["playbook_id"]
        digest = grant["playbook_sha256"]
        require(isinstance(identity, str) and identity in SUPPORTED
                and identity in rows and rows[identity]["kind"] == "maintain",
                "Unregistered or unsupported maintenance operation.")
        require(isinstance(digest, str) and SHA256.fullmatch(digest)
                and digest == rows[identity]["sha256"], "Stale or invalid maintenance playbook digest.")
        host_pin.decode(grant["ssh_host_ed25519"])
        ref = grant["approval_ref"]
        require(isinstance(ref, str) and REFERENCE.fullmatch(ref) and ref not in references,
                "Approval references must be exact and unique.")
        references.add(ref)
        key = (host, identity, grant["controller_uid"])
        require(key not in seen, "Duplicate host/operation/controller grant.")
        seen.add(key)
        start, end = timestamp(grant["not_before_utc"]), timestamp(grant["expires_at_utc"])
        require(timedelta(0) < end-start <= MAX_VALIDITY,
                "Grant validity must be positive and no longer than 30 days.")
        constraints = grant["constraints"]
        if identity == log_reopen.ID:
            log_reopen.validate_constraints(constraints)
            continue
        if identity == service_activation.ID:
            service_activation.validate_constraints(constraints)
            continue
        if identity == service_recovery.ID:
            service_recovery.validate_constraints(constraints)
            continue
        require(isinstance(constraints, dict) and set(constraints) == {
            "mount", "trigger_max_available_bytes", "required_min_available_bytes"}
            and constraints["mount"] == "/",
            "Initial maintenance grants require the root filesystem and explicit byte thresholds.")
        trigger, minimum = constraints["trigger_max_available_bytes"], constraints["required_min_available_bytes"]
        require(integer(trigger,0,2**64-1) and integer(minimum,1,2**64-1)
                and trigger < minimum, "Invalid or non-increasing maintenance thresholds.")
    return grants


def active(grant, now):
    return timestamp(grant["not_before_utc"]) <= now < timestamp(grant["expires_at_utc"])


def load(catalog):
    raw = read_policy()
    return parse(raw, catalog), hashlib.sha256(raw).hexdigest()


def summarize(grants, digest, now):
    return {"policy_sha256":digest,"grant_count":len(grants),
            "active_grant_count":sum(active(grant,now) for grant in grants),
            "policy_valid":True,"execution_enabled":False,"target_readiness":"not_checked"}


def evaluate(grants, digest, target, row, uid, now):
    """Only policy eligibility; never a proof of privileges or permission to apply."""
    base = {"policy_sha256":digest,"policy_valid":True,"policy_matched":False,
            "approval_granted":False,"execution_enabled":False,
            "privileges_verified":False,"preconditions_verified":False,
            "target_readiness":"not_checked","verification_passed":None,
            "host_key_verified":False}
    if row["kind"] != "maintain" or row["id"] not in SUPPORTED:
        return {**base,"reason":"unsupported_operation"}
    if uid == 0:
        return {**base,"reason":"root_controller_not_supported"}
    candidates = [g for g in grants if g["host"] == target["name"]
                  and g["playbook_id"] == row["id"] and g["controller_uid"] == uid]
    if len(candidates) != 1:
        return {**base,"reason":"no_matching_grant"}
    grant = candidates[0]
    if (grant["address"], grant["ssh_user"], grant["ssh_port"], grant["playbook_sha256"]) != (
            target["address"],target["user"],target["port"],row["sha256"]):
        return {**base,"reason":"target_or_version_mismatch"}
    if not active(grant,now):
        return {**base,"reason":"outside_validity_window"}
    return {**base,"policy_matched":True,"reason":"local_eligibility_only",
            "approval_ref":grant["approval_ref"],"expires_at_utc":grant["expires_at_utc"],
            "constraints":dict(grant["constraints"]),
            "host_key_fingerprint":host_pin.fingerprint(grant["ssh_host_ed25519"]),
            "_host_key":grant["ssh_host_ed25519"]}
