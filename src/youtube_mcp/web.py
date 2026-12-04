"""Serve the local browser interface and dispatch its tool requests."""

import json
import secrets
from collections.abc import Callable
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path
from threading import Lock

from .schemas import ToolError

ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}
DEFAULT_PORT = 8765
TOKEN_HEADER = "X-Session-Token"


class BrowserHandler(BaseHTTPRequestHandler):
    timeout = 10

    def __init__(self, *args, dispatch, tool_lock, settings, token):
        self.dispatch = dispatch
        self.tool_lock = tool_lock
        self.settings = settings
        self.token = token
        super().__init__(*args)

    @property
    def host(self):
        return f"127.0.0.1:{self.server.server_port}"

    def _send(self, body, mime, status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'self'; style-src 'self'; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        )
        self.end_headers()
        self.wfile.write(body)

    def _json(self, result, status=200):
        self._send(json.dumps(result).encode(), "application/json; charset=utf-8", status)

    def _authorized(self) -> bool:
        """Require the per-session token that only the launching terminal printed (SRS 3.4)."""
        supplied = self.headers.get(TOKEN_HEADER, "")
        return secrets.compare_digest(supplied.encode(), self.token.encode())

    def _unauthorized(self):
        self._json({"summary": "Open the UI from the link printed in the terminal."}, 401)

    def do_GET(self):
        if self.headers.get("Host") != self.host:
            self._json({"summary": "Open the UI at its loopback address."}, 403)
        elif self.path == "/api/settings":
            if self._authorized():
                self._json(self.settings)
            else:
                self._unauthorized()
        elif self.path in ASSETS:
            filename, mime = ASSETS[self.path]
            self._send(files("youtube_mcp").joinpath("ui", filename).read_bytes(), mime)
        else:
            self._json({"summary": "Page not found."}, 404)

    def do_POST(self):
        # Require requests from the actual local page, including for read tools that consume quota.
        if self.headers.get("Host") != self.host or self.headers.get("Origin") != f"http://{self.host}":
            self._json({"summary": "Use the local UI to run tools."}, 403)
            return
        if not self._authorized():
            self._unauthorized()
            return
        if self.path != "/api/tool":
            self._json({"summary": "Page not found."}, 404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if self.headers.get_content_type() != "application/json" or not 0 < length <= 16384:
                raise ValueError
            request = json.loads(self.rfile.read(length))
            name, arguments = request["tool"], request["arguments"]
            if not isinstance(name, str) or not isinstance(arguments, dict):
                raise ValueError
        except (KeyError, TypeError, ValueError, RecursionError, TimeoutError):
            self._json({"summary": "Invalid tool request."}, 400)
            return
        with self.tool_lock:
            result = self.dispatch(name, arguments)
        self._json(result, 422 if "error" in result else 200)


class BrowserServer(ThreadingHTTPServer):
    # Let in-flight playlist writes finish before the CLI closes its provider.
    daemon_threads = False


def web_server(
    dispatch: Callable[[str, dict], dict], db_path: Path, port: int, *,
    demo: bool = False, token: str | None = None,
):
    token = token or secrets.token_urlsafe(32)
    handler = partial(
        BrowserHandler, dispatch=dispatch, tool_lock=Lock(), token=token,
        settings={"demo": demo, "database": str(db_path.resolve())},
    )
    server = BrowserServer(("127.0.0.1", port), handler)
    server.token = token
    return server


def launch_url(server: BrowserServer) -> str:
    # The fragment is never sent to the server or in a Referer header; the page moves it to sessionStorage.
    return f"http://127.0.0.1:{server.server_port}/#token={server.token}"


def serve_web(dispatch: Callable[[str, dict], dict], db_path: Path, port: int, *, demo: bool = False):
    try:
        server = web_server(dispatch, db_path, port, demo=demo)
    except OSError as error:
        raise ToolError(
            "WEB_START_FAILED", "The local browser interface could not start.", "Try another --port.",
        ) from error
    with server:
        print(f"Open {launch_url(server)} in your browser. Press Ctrl+C to stop.", flush=True)
        server.serve_forever()
