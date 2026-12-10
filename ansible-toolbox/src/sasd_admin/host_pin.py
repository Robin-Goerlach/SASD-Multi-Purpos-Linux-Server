"""Exact Ed25519 host public-key pin for maintenance transport.

The policy administrator must obtain the public key independently at the
target console. No network discovery, trust-on-first-use or key rotation.
"""
import base64
import binascii
import hashlib
import os
import re
from .inventory import require

ALIAS = "sasd-maintenance-target"
WIRE_PREFIX = b"\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20"

def decode(value):
    """Accept exactly the canonical base64 SSH Ed25519 public key blob."""
    require(isinstance(value,str) and re.fullmatch(r"[A-Za-z0-9+/]{68}",value),
            "Expected canonical Ed25519 SSH host public key blob.")
    try:
        raw=base64.b64decode(value,validate=True)
    except (ValueError,binascii.Error) as exc:
        from .inventory import InventoryError
        raise InventoryError("Invalid host public key encoding.") from exc
    require(len(raw)==51 and raw.startswith(WIRE_PREFIX)
            and base64.b64encode(raw).decode("ascii")==value
            and any(raw[len(WIRE_PREFIX):]),"Invalid Ed25519 SSH host public key blob.")
    return raw

def fingerprint(value):
    return "SHA256:"+base64.b64encode(hashlib.sha256(decode(value)).digest()).decode("ascii").rstrip("=")

def options(directory,value):
    """Create exactly one private trust record for the isolated SSH invocation."""
    decode(value)
    path=directory/"maintenance_known_hosts"
    # ssh_config token expansion and Ansible's argument parsing must not
    # reinterpret the generated filename. Pinned workspaces use /tmp.
    require(re.fullmatch(r"/[A-Za-z0-9_./-]+",str(path)),
            "Unsupported pinned SSH workspace path.")
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"w",encoding="ascii") as stream:
        stream.write(ALIAS+" ssh-ed25519 "+value+"\n")
    return ("-o","HostKeyAlias="+ALIAS,"-o","HostKeyAlgorithms=ssh-ed25519",
            "-o","UserKnownHostsFile="+str(path),"-o","GlobalKnownHostsFile=/dev/null",
            "-o","VerifyHostKeyDNS=no","-o","CheckHostIP=no",
            "-o","KnownHostsCommand=none","-o","CanonicalizeHostname=no",
            "-o","ProxyCommand=none","-o","ProxyJump=none")
