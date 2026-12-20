"""Regression tests for v3 critical fixes."""
import hashlib
import http.server
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from velocitydm.engine import DownloadEngine, _RateLimiter
from velocitydm.models import DownloadItem, Status
from velocitydm.store import DEFAULT_SETTINGS

DATA = os.urandom(2 * 1024 * 1024)


def test_rate_limiter_no_deadlock():
    """Limit far below chunk size must still make progress (was: deadlock)."""
    lim = _RateLimiter()
    lim.rate = 1024  # 1 KB/s, chunk is 256 KB
    stop = threading.Event()
    done = []
    t = threading.Thread(target=lambda: (lim.wait(256 * 1024, stop), done.append(1)))
    t.start()
    t.join(timeout=3)
    # First chunk is granted from the initial allowance cap; must not hang.
    assert done, "rate limiter deadlocked at low limit"
    print("rate limiter deadlock regression OK")


class ETagHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    etag = '"v1"'
    data = DATA

    def log_message(self, *a):
        pass

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-Length", str(len(self.data)))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("ETag", self.etag)
        self.end_headers()

    def do_GET(self):
        rng = self.headers.get("Range")
        if rng and self.headers.get("If-Range") not in (None, self.etag):
            body = self.data  # validator changed -> 200 full body
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if rng:
            spec = rng.split("=", 1)[1]
            a, _, b = spec.partition("-")
            start, end = int(a), int(b) if b else len(self.data) - 1
            body = self.data[start:end + 1]
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(self.data)}")
        else:
            body = self.data
            self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("ETag", self.etag)
        self.end_headers()
        self.wfile.write(body)


def wait(item, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline and item.status not in (Status.COMPLETED, Status.FAILED):
        time.sleep(0.05)
    return item.status


def test_etag_and_range():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), ETagHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    tmp = Path(tempfile.mkdtemp())
    settings = dict(DEFAULT_SETTINGS, max_retries=2, retry_delay_seconds=1)
    engine = DownloadEngine(settings, on_update=lambda i: None)
    item = engine.add(DownloadItem(url=f"http://127.0.0.1:{port}/f.bin",
                                   save_dir=str(tmp), connections=4,
                                   checksum_sha256=hashlib.sha256(DATA).hexdigest()))
    assert wait(item) == Status.COMPLETED, item.error
    assert (tmp / "f.bin").read_bytes() == DATA
    assert item.etag == '"v1"', item.etag
    assert item.computed_sha256 == hashlib.sha256(DATA).hexdigest()
    print("etag/checksum/range OK")
    engine.shutdown()
    srv.shutdown()


def test_scheme_allowlist():
    tmp = Path(tempfile.mkdtemp())
    settings = dict(DEFAULT_SETTINGS, max_retries=1, retry_delay_seconds=1)
    engine = DownloadEngine(settings, on_update=lambda i: None)
    item = engine.add(DownloadItem(url="file:///etc/passwd", save_dir=str(tmp)))
    assert wait(item, timeout=20) == Status.FAILED
    assert not (tmp / "passwd").exists()
    print("scheme allowlist OK")
    engine.shutdown()


if __name__ == "__main__":
    test_rate_limiter_no_deadlock()
    test_etag_and_range()
    test_scheme_allowlist()
    print("ALL REGRESSION TESTS PASSED")
