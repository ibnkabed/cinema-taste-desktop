"""The local server behind the window: the page and its commands, on 127.0.0.1 only.

Every command carries the secret the page was given, so no other page or program on the computer can use the user's data or keys.
"""
from __future__ import annotations

import json
import logging
import secrets
import socketserver
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .errors import UserError
from .paths import STATIC, SYSTEM

log = logging.getLogger("ct.server")
FOLDERS = {"static": STATIC, "fonts": STATIC / "fonts"}
TYPES = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".png": "image/png", ".woff2": "font/woff2"}
BIGGEST_BODY = 64 << 20         # a whole library comes back in one file
POLICY = ("default-src 'self'; img-src 'self' data: https://image.tmdb.org https://m.media-amazon.com https://ia.media-imdb.com; "
          "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = sys.platform != "win32"       # on Windows it would share a port another program already has

    def server_bind(self):
        """Without asking the network for the computer's name, which some Macs wait many seconds for and nobody uses."""
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "127.0.0.1", self.server_address[1]


def build(service, secret: str, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = 60

        def log_message(self, *_):
            pass

        def reply(self, code: int, body: bytes, kind: str) -> None:
            self.send_response(code)
            for name, value in (("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"),
                                ("X-Content-Type-Options", "nosniff"), ("Content-Security-Policy", POLICY), ("Referrer-Policy", "no-referrer")):
                self.send_header(name, value)
            self.end_headers()
            try:
                self.wfile.write(body)
            except OSError:         # the window closed meanwhile
                pass

        def json(self, code: int, data: dict) -> None:
            self.reply(code, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def own_host(self) -> bool:
            return self.headers.get("Host", "").rsplit(":", 1)[0] in ("127.0.0.1", "localhost")

        def do_GET(self):  # noqa: N802
            path = self.path.split("?")[0]
            if not self.own_host():
                return self.json(403, {"error": "forbidden"})
            if path == "/":
                page = (STATIC / "index.html").read_text(encoding="utf-8").replace("{{SECRET}}", secret).replace("{{OS}}", SYSTEM)
                return self.reply(200, page.encode("utf-8"), "text/html; charset=utf-8")
            parts = path.strip("/").split("/")
            if parts[:2] == ["static", "fonts"]:
                parts = parts[1:]
            file = FOLDERS[parts[0]] / Path(parts[1]).name if len(parts) == 2 and parts[0] in FOLDERS else None
            if not file or file.name != parts[1] or file.suffix not in TYPES or not file.is_file():
                return self.json(404, {"error": "unknown"})
            return self.reply(200, file.read_bytes(), TYPES[file.suffix])

        def do_POST(self):  # noqa: N802
            try:
                size = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                size = -1
            allowed = self.own_host() and secrets.compare_digest(self.headers.get("x-ct", "").encode(), secret.encode())
            if not allowed or not 0 <= size <= BIGGEST_BODY:
                self.close_connection = True
                return self.json(403 if not allowed else 413, {"error": "forbidden" if not allowed else "too_large"})
            raw = self.rfile.read(size)
            command = self.path.removeprefix("/api/")
            work = getattr(service, "do_" + command, None) if command.replace("_", "").isalpha() else None
            if work is None:
                return self.json(404, {"error": "unknown"})
            try:
                body = json.loads(raw or b"{}")
                return self.json(200, work(body if isinstance(body, dict) else {}))
            except UserError as error:
                return self.json(400, {"error": error.code, **error.details})
            except Exception:  # noqa: BLE001
                log.exception("command %s", command)
                return self.json(500, {"error": "unexpected"})

    return Server(("127.0.0.1", port), Handler)
