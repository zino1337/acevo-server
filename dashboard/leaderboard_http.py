"""Small independent spectator listener. All reads use immutable in-memory bytes."""

import hmac
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .app import check_basic_auth, _content_type

_DIR = Path(__file__).with_name("leaderboard_static")
_ADMIN = {"/api/admin/login", "/api/admin/remove", "/api/admin/reset", "/api/admin/discord"}


class LeaderboardServer(ThreadingHTTPServer):
    # On Windows SO_REUSEADDR also permits taking over a running dashboard's port.
    allow_reuse_address = sys.platform != "win32"

    def __init__(self, address, board, user, password, admin):
        self.board = board
        self.user, self.password, self.admin = user, password, admin
        self.slots = threading.BoundedSemaphore(32)
        self.assets = {}
        for file in _DIR.rglob("*"):
            if file.is_file():
                route = "/" if file.name == "leaderboard.html" else "/" + file.relative_to(_DIR).as_posix()
                self.assets[route] = (_content_type(file.name), file.read_bytes())
        for name in ("discord-settings.js", "discord-settings.css"):
            self.assets["/static/" + name] = (_content_type(name), (_DIR.parent / "static" / name).read_bytes())
        super().__init__(address, Handler)

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()


class Handler(BaseHTTPRequestHandler):
    timeout = 10

    def handle(self):
        try:
            super().handle()
        except (ConnectionError, TimeoutError):
            pass  # Closing a spectator tab can interrupt a pending read or reply.

    def log_request(self, *args):
        pass  # Spectator polls are normal traffic.

    def reply(self, status, body=b"", content_type=None, **headers):
        self.send_response(status)
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "private, no-cache" if self.command in ("GET", "HEAD") else "no-store")
        for key, value in headers.items():
            self.send_header(key, value)
        if content_type:
            self.send_header("Content-Type", content_type)
        if status not in (204, 304):
            self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body and self.command != "HEAD":
            self.wfile.write(body)

    def handle_route(self):
        srv = self.server
        route = urlsplit(self.path).path
        if not check_basic_auth(self.headers.get("Authorization"), srv.user, srv.password):
            return self.reply(401, **{"WWW-Authenticate": 'Basic realm="Leaderboard", charset="UTF-8"'})
        if route in _ADMIN:
            if self.command != "POST":
                return self.reply(405, Allow="POST")
            return self.moderate(route)
        if route not in srv.assets and route != "/api/leaderboard":
            return self.reply(404)
        if self.command not in ("GET", "HEAD"):
            return self.reply(405, Allow="GET, HEAD")
        if route == "/api/leaderboard":
            etag, body = srv.board.snapshot
            if self.headers.get("If-None-Match") == etag:
                return self.reply(304, ETag=etag)
            return self.reply(200, body, "application/json", ETag=etag)
        mime, body = srv.assets[route]
        self.reply(200, body, mime)

    def moderate(self, route):
        srv = self.server
        # HTTP header bytes are decoded as Latin-1 by BaseHTTPRequestHandler.
        supplied = self.headers.get("X-Leaderboard-Admin", "").encode("latin-1")
        if not srv.admin or not hmac.compare_digest(supplied, srv.admin.encode()):
            return self.reply(403)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 <= length <= 1024:
                return self.reply(413)
            data = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(data, dict):
                return self.reply(400)
            if route == "/api/admin/discord":
                try:
                    settings = srv.board.submit("discord", data, wait=True)
                except ValueError as exc:
                    return self.reply(400, json.dumps({"error": str(exc)}).encode(), "application/json")
                return self.reply(200, json.dumps(settings).encode(), "application/json")
            if route.endswith("/remove"):
                row = data.get("id")
                if type(row) is not int or not 0 < row < 2**63:
                    return self.reply(400)
                srv.board.submit("remove", row, wait=True)
            elif route.endswith("/reset"):
                layout = data.get("track"), data.get("layout")
                if not all(isinstance(s, str) and s for s in layout):
                    return self.reply(400)
                srv.board.submit("reset", layout, wait=True)
        except (ValueError, RecursionError):
            return self.reply(400)
        except Exception:
            return self.reply(503)
        self.reply(204)

    do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = do_TRACE = do_CONNECT = handle_route
