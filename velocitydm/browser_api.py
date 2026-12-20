"""Local HTTP API for browser-extension download interception.

The bundled MV3 extension POSTs {"url": ..., "referer": ..., "filename": ...}
to http://127.0.0.1:<port>/download . Binds to loopback only.
"""
from __future__ import annotations

import hmac
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable


class BrowserAPI:
    def __init__(self, port: int, on_download: Callable[[dict], None], token: str = "",
                 status_provider: Callable[[], dict] | None = None):
        self.port = port
        self.on_download = on_download
        self.token = token  # requests must send X-Velocity-Token when set
        self.status_provider = status_provider
        self._server: ThreadingHTTPServer | None = None

    def start(self) -> bool:
        handler = self._make_handler()
        try:
            self._server = ThreadingHTTPServer(("127.0.0.1", self.port), handler)
        except OSError:
            return False
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return True

    def stop(self) -> None:
        if self._server:
            self._server.shutdown()
            self._server = None

    def _make_handler(self):
        api = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _reply(self, code: int, payload: dict):
                body = json.dumps(payload).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                origin = self.headers.get("Origin", "")
                if origin.startswith(("chrome-extension://", "moz-extension://")):
                    self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_OPTIONS(self):
                self.send_response(204)
                origin = self.headers.get("Origin", "")
                if origin.startswith(("chrome-extension://", "moz-extension://")):
                    self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Velocity-Token")
                self.end_headers()

            def do_GET(self):
                if not api.token or not hmac.compare_digest(self.headers.get("X-Velocity-Token") or "", api.token):
                    self._reply(401, {"error": "invalid or missing token"})
                    return
                if self.path == "/ping":
                    self._reply(200, {"app": "VelocityDM", "ok": True})
                elif self.path == "/status" and api.status_provider:
                    self._reply(200, api.status_provider())
                else:
                    self._reply(404, {"error": "not found"})

            def do_POST(self):
                host = (self.headers.get("Host") or "").split(":")[0]
                if host not in ("127.0.0.1", "localhost"):
                    self._reply(403, {"error": "bad host"})
                    return
                if not api.token or not hmac.compare_digest(self.headers.get("X-Velocity-Token") or "", api.token):
                    self._reply(401, {"error": "invalid or missing token"})
                    return
                if self.path != "/download":
                    self._reply(404, {"error": "not found"})
                    return
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                    if length < 0 or length > 65536:
                        raise ValueError("request too large")
                    data = json.loads(self.rfile.read(length) or b"{}")
                    url = str(data.get("url", "")).strip()
                    if not url.startswith(("http://", "https://", "ftp://")):
                        raise ValueError("invalid url")
                except Exception as exc:
                    self._reply(400, {"error": str(exc)})
                    return
                api.on_download(data)
                self._reply(200, {"ok": True})

        return Handler
