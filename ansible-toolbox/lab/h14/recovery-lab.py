#!/usr/bin/python3 -IS
"""Disposable loopback fixture; no production data, no administrative API."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import time

MODE = Path("/run/sasd-recovery-lab/mode")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        status = (503 if self.server.mode == "http503" else 200) if self.path == "/healthz" else 404
        self.send_response(status)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, fmt, *args):
        pass


def main():
    try:
        mode = MODE.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return 1
    if mode not in {"ok", "http503", "delayed-exit"}:
        return 1
    with HTTPServer(("127.0.0.1", 18080), Handler) as server:
        server.mode = mode
        server.timeout = 0.25
        deadline = time.monotonic() + 8 if mode == "delayed-exit" else None
        while deadline is None or time.monotonic() < deadline:
            server.handle_request()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
