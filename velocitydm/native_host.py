"""Native Messaging host for the VelocityDM browser extension.

Browsers launch this process and speak the Chrome Native Messaging protocol
on stdin/stdout: each message is a 4-byte little-endian length prefix
followed by that many bytes of UTF-8 JSON.

The host forwards requests to the desktop app's loopback API and only
acknowledges after the app has accepted, so the extension never cancels a
browser download that VelocityDM did not take over.

Messages from the extension:
    {"type": "download", "url": ..., "referer": ..., "filename": ...,
     "cookies": "name=value; ..."}        (cookies optional, opt-in)
    {"type": "ping"}
    {"type": "status"}

Replies:
    {"ok": true|false, ...}  -- for status, app fields are merged in.

Run as:  python -m velocitydm.native_host
"""
from __future__ import annotations

import json
import struct
import sys
import urllib.error
import urllib.request
from pathlib import Path

API_BASE = "http://127.0.0.1:17999"
TOKEN_FILE = Path.home() / ".velocitydm" / "browser_token"
MAX_MESSAGE = 1024 * 1024  # Chrome caps host->extension at 1 MB; mirror it.


def _token() -> str:
    try:
        return TOKEN_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _api(method: str, path: str, payload: dict | None = None) -> tuple[bool, dict]:
    headers = {"Content-Type": "application/json"}
    token = _token()
    if token:
        headers["X-Velocity-Token"] = token
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(API_BASE + path, data=data, headers=headers,
                                 method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            body = resp.read().decode("utf-8", "replace")
            try:
                parsed = json.loads(body) if body else {}
            except ValueError:
                parsed = {}
            return 200 <= resp.status < 300, parsed if isinstance(parsed, dict) else {}
    except urllib.error.HTTPError as e:
        return False, {"error": f"app returned HTTP {e.code}"}
    except (urllib.error.URLError, OSError, TimeoutError):
        return False, {"error": "VelocityDM is not running"}


def handle(message: dict) -> dict:
    if not isinstance(message, dict):
        return {"ok": False, "error": "malformed message"}
    kind = message.get("type")
    if kind == "ping":
        ok, _ = _api("GET", "/ping")
        return {"ok": ok, "type": "ping"}
    if kind == "status":
        ok, data = _api("GET", "/status")
        reply = {"ok": ok, "type": "status"}
        if ok:
            reply.update(data)
        else:
            reply["error"] = data.get("error", "status unavailable")
        return reply
    if kind == "download":
        url = str(message.get("url", "")).strip()
        if not url.startswith(("http://", "https://", "ftp://")):
            return {"ok": False, "error": "invalid url"}
        payload = {
            "url": url,
            "referer": str(message.get("referer", "")),
            "filename": str(message.get("filename", "")),
            "request_id": str(message.get("request_id", ""))[:64],
        }
        cookies = message.get("cookies")
        if isinstance(cookies, str) and cookies:
            payload["cookies"] = cookies
        ok, data = _api("POST", "/download", payload)
        reply = {"ok": ok}
        if not ok:
            reply["error"] = data.get("error", "app rejected the download")
        return reply
    return {"ok": False, "error": f"unknown message type: {kind!r}"}


def read_message(stream) -> dict | None:
    header = stream.read(4)
    if len(header) < 4:
        return None
    (length,) = struct.unpack("<I", header)
    if length > MAX_MESSAGE:
        return None
    body = stream.read(length)
    if len(body) < length:
        return None
    try:
        message = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return {"type": "__invalid__"}
    return message if isinstance(message, dict) else {"type": "__invalid__"}


def write_message(stream, message: dict) -> None:
    body = json.dumps(message).encode("utf-8")
    stream.write(struct.pack("<I", len(body)) + body)
    stream.flush()


def main() -> int:
    stdin = sys.stdin.buffer
    stdout = sys.stdout.buffer
    while True:
        message = read_message(stdin)
        if message is None:
            return 0
        try:
            reply = handle(message)
        except Exception as exc:  # never crash the bridge on one bad request
            reply = {"ok": False, "error": str(exc)}
        write_message(stdout, reply)


if __name__ == "__main__":
    raise SystemExit(main())
