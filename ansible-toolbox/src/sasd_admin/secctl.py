"""Read-only security observations. No remediation or security verdict."""
import json
import re
import sys

from . import logctl, netctl, pkgctl
from .cli_common import run_cli
from .remote import RemoteError, ansible_probe
from .security_probes import HARDENING_KEYS, SSH_SETTINGS

DESCRIPTIONS = {
    "users": "Local account names, numeric IDs and shells (not password data)",
    "privileged-users": "Local UID 0 accounts and sudo/wheel candidates",
    "sudo-status": "Local sudo/wheel group hints, not effective sudo policy",
    "login-history": "Last 50 visible wtmp records",
    "failed-logins": "Recent visible matching SSH authentication journal entries",
    "ssh-status": "Selected default sshd -T settings, if permitted",
    "ssh-keys": "Fingerprints from current account's default authorized_keys",
    "integrity": "Known integrity timer state, not scanner results",
    "firewall": "Reuse visible nftables ruleset probe",
    "security-services": "Known loaded security-related service units",
    "updates": "Reuse cached security update provider query",
    "hardening": "Selected current kernel hardening settings",
}
ACCOUNT_COMMANDS = {"users", "privileged-users", "sudo-status"}
SAFE_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.@$-]{0,127}\Z")
FINGERPRINT = re.compile(r"SHA256:[A-Za-z0-9+/]{43}\Z")
KEY_KIND = re.compile(r"(?:ssh-(?:rsa|ed25519|dss)|ecdsa-sha2-nistp(?:256|384|521)|sk-ssh-ed25519@openssh\.com|sk-ecdsa-sha2-nistp256@openssh\.com)\Z")


def need(condition, message="Malformed security probe output."):
    if not condition:
        raise RemoteError(message)


def name(value):
    return isinstance(value, str) and SAFE_NAME.fullmatch(value) is not None


def number(value):
    return type(value) is int and 0 <= value <= 4294967295


def decode(raw):
    need(isinstance(raw, str), "Missing security metadata.")
    try:
        return json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise RemoteError("Malformed security metadata.") from exc


def accounts_view(raw, command):
    document = decode(raw)
    need(isinstance(document, dict) and set(document) == {"accounts", "admin_groups"})
    accounts, groups = document["accounts"], document["admin_groups"]
    need(isinstance(accounts, list) and 1 <= len(accounts) <= 4096 and
         isinstance(groups, list) and len(groups) <= 2)
    seen = set()
    for account in accounts:
        need(isinstance(account, dict) and set(account) == {"name", "uid", "gid", "shell"})
        need(name(account["name"]) and account["name"] not in seen and number(account["uid"])
             and number(account["gid"]) and isinstance(account["shell"], str)
             and len(account["shell"]) <= 512 and all(c.isprintable() for c in account["shell"]))
        seen.add(account["name"])
    group_names = set()
    for group in groups:
        need(isinstance(group, dict) and set(group) == {"name", "gid", "members"})
        need(isinstance(group["name"], str) and group["name"] in {"sudo", "wheel"}
             and group["name"] not in group_names and number(group["gid"])
             and isinstance(group["members"], list) and len(group["members"]) <= 4096
             and all(name(member) for member in group["members"]))
        group_names.add(group["name"])
    candidates = sorted({member for group in groups for member in group["members"]} |
                        {account["name"] for account in accounts
                         if any(account["gid"] == group["gid"] for group in groups)})
    if command == "users":
        return {"accounts": accounts, "scope": "local_files_only"}
    data = {"admin_groups": groups, "group_candidates": candidates,
            "effective_sudo_policy_verified": False, "scope": "local_files_only"}
    if command == "privileged-users":
        data["uid_zero_accounts"] = [account["name"] for account in accounts if account["uid"] == 0]
    return data


def ssh_keys_view(raw):
    document = decode(raw)
    need(isinstance(document, dict) and set(document) == {
        "account", "records", "unsupported_lines", "mode"})
    need(name(document["account"]) and number(document["unsupported_lines"]) and
         number(document["mode"]) and document["mode"] <= 0o7777 and
         isinstance(document["records"], list) and
         len(document["records"]) + document["unsupported_lines"] <= 512)
    for record in document["records"]:
        need(isinstance(record, dict) and set(record) == {"type", "fingerprint", "options_present"})
        need(isinstance(record["type"], str) and KEY_KIND.fullmatch(record["type"]) and
             isinstance(record["fingerprint"], str) and FINGERPRINT.fullmatch(record["fingerprint"])
             and type(record["options_present"]) is bool)
    return {**document, "effective_authorization_verified": False,
            "scope": "current_account_default_authorized_keys"}


def ssh_config_view(raw):
    settings = decode(raw)
    need(isinstance(settings, dict) and set(settings) <= set(SSH_SETTINGS) and
         {"permitrootlogin", "passwordauthentication", "pubkeyauthentication", "strictmodes"} <= set(settings))
    # Restrict values to native enum/number/authentication-method forms.
    need(all(isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9_,: -]{1,256}", value)
             for value in settings.values()))
    return {"settings": settings, "connection_context_verified": False,
            "running_daemon_verified": False}


def transform(command, result):
    data = result.get("data", {})
    need(isinstance(data, dict))
    if result["exit_code"] != 0:
        if data.get("rc") == 124:
            result.update(status="error", exit_code=6, error="Remote security query timed out.")
        return
    if command in ACCOUNT_COMMANDS:
        result["data"] = accounts_view(data.get("stdout"), command)
        result["note"] = "Local files only; NSS/LDAP, account lock state, sudoers, PAM and effective rights are not verified."
    elif command == "ssh-status":
        result["data"] = ssh_config_view(data.get("stdout"))
        result["note"] = "Default sshd -T only; not custom service config, running state or Match-specific policy."
    elif command == "ssh-keys":
        result["data"] = ssh_keys_view(data.get("stdout"))
        result["note"] = "Recognized public key fingerprints only; not key validity, options evaluation or effective authorization."
    elif command == "hardening":
        stdout = data.get("stdout")
        need(isinstance(stdout, str))
        values = netctl.parse_pairs(stdout, set(HARDENING_KEYS))
        need(all(re.fullmatch(r"[0-9]{1,9}", value) for value in values.values()))
        result["data"] = {"settings": {key: int(value) for key, value in values.items()}}
        result["note"] = "Observed sysctl values only; no policy threshold or effective hardening verdict."
    elif command == "failed-logins":
        logctl.transform("errors", result)
        result["note"] = "Matching visible current-boot SSH journal messages, not a complete login-failure count. " + logctl.NOTE
    elif command == "firewall":
        netctl.transform("firewall-status", result)
    elif command == "updates":
        pkgctl.transform("security-updates", result)
    elif command == "integrity":
        result["note"] = "Known integrity timer listings only; no scanner execution, report, baseline or coverage verification."
    elif command == "security-services":
        result["note"] = "Known loaded unit states only; absent units are not proof that a security tool is absent."
    else:
        result["note"] = "Visible wtmp history, not complete authentication audit; records may be absent or rotated."


def execute(target, command, timeout):
    if command == "updates":
        outcome = pkgctl.execute(target, "security-updates", timeout)
    else:
        operation = ("security.accounts" if command in ACCOUNT_COMMANDS else
                     "network.firewall-status" if command == "firewall" else "security." + command)
        outcome = ansible_probe(target, operation, timeout)
    # Private-source probes never relay raw backend output, even on failure.
    if command in ACCOUNT_COMMANDS | {"ssh-status", "ssh-keys", "hardening"}:
        if outcome["exit_code"] != 0:
            native = outcome.get("data", {})
            outcome["data"] = {"rc": native.get("rc")} if isinstance(native, dict) else {}
            outcome["error"] = "Security metadata unavailable; check prerequisites and existing permissions."
    # Transform before handing the result to the common CLI. If validation
    # fails, the common error handler never receives the raw private data.
    transform(command, outcome)
    return outcome


def main(argv=None, *, describe=False):
    return run_cli("secctl", "security", DESCRIPTIONS, execute, argv, describe=describe)


if __name__ == "__main__":
    sys.exit(main())

