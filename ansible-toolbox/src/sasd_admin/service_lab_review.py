"""Internal exact lab fixture comparison; not a dependency or apply approval.

No install, no systemctl dispatch, no caller-selected path. Expected bytes
are fixed in the reviewed module, not taken from a target-side manifest.
"""
import hashlib
from . import apt_target as trust

UNIT_PATH = "/etc/systemd/system/sasd-recovery-lab.service"
PROGRAM_PATH = "/usr/local/libexec/sasd/recovery-lab.py"
UNIT_BYTES = "[Unit]\nDescription=SASD disposable H14 recovery lab\nAfter=network.target\n\n[Service]\nType=simple\nDynamicUser=yes\nExecStart=/usr/bin/python3 -IS /usr/local/libexec/sasd/recovery-lab.py\nRestart=no\nNoNewPrivileges=yes\nProtectSystem=strict\nProtectHome=yes\nPrivateTmp=yes\nPrivateDevices=yes\nRestrictAddressFamilies=AF_INET AF_UNIX\nUMask=0077\n\n[Install]\nWantedBy=multi-user.target\n".encode("ascii")
PROGRAM_BYTES = "#!/usr/bin/python3 -IS\n\"\"\"Disposable loopback fixture; no production data, no administrative API.\"\"\"\nfrom http.server import BaseHTTPRequestHandler, HTTPServer\nfrom pathlib import Path\nimport time\n\nMODE = Path(\"/run/sasd-recovery-lab/mode\")\n\n\nclass Handler(BaseHTTPRequestHandler):\n    def do_GET(self):\n        status = (503 if self.server.mode == \"http503\" else 200) if self.path == \"/healthz\" else 404\n        self.send_response(status)\n        self.send_header(\"Content-Length\", \"0\")\n        self.end_headers()\n\n    def log_message(self, fmt, *args):\n        pass\n\n\ndef main():\n    try:\n        mode = MODE.read_text(encoding=\"ascii\").strip()\n    except (OSError, UnicodeError):\n        return 1\n    if mode not in {\"ok\", \"http503\", \"delayed-exit\"}:\n        return 1\n    with HTTPServer((\"127.0.0.1\", 18080), Handler) as server:\n        server.mode = mode\n        server.timeout = 0.25\n        deadline = time.monotonic() + 8 if mode == \"delayed-exit\" else None\n        while deadline is None or time.monotonic() < deadline:\n            server.handle_request()\n    return 1\n\n\nif __name__ == \"__main__\":\n    raise SystemExit(main())\n".encode("ascii")


def check_files():
    actual_unit = trust.read_trusted(UNIT_PATH,16384,0o644)
    actual_program = trust.read_trusted(PROGRAM_PATH,16384,0o644)
    trust.require(actual_unit == UNIT_BYTES and actual_program == PROGRAM_BYTES,
                  "lab_fixture_bytes_changed")
    return {"configuration_files_match":True,
            "unit_sha256":hashlib.sha256(actual_unit).hexdigest(),
            "program_sha256":hashlib.sha256(actual_program).hexdigest(),
            "manager_configuration_verified":False,"dependencies_verified":False,
            "apply_enabled":False,"approval_granted":False}
