"""Concurrency stress: rapid pause/resume/restart/cancel must never corrupt."""
import hashlib
import http.server
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from velocitydm.engine import DownloadEngine
from velocitydm.models import DownloadItem, Status
from velocitydm.store import DEFAULT_SETTINGS

DATA = os.urandom(4 * 1024 * 1024)


class SlowHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-Length", str(len(DATA)))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("ETag", '"stress1"')
        self.end_headers()

    def do_GET(self):
        rng = self.headers.get("Range")
        if rng:
            a, _, b = rng.split("=", 1)[1].partition("-")
            start, end = int(a), int(b) if b else len(DATA) - 1
            body = DATA[start:end + 1]
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(DATA)}")
        else:
            body = DATA
            self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("ETag", '"stress1"')
        self.end_headers()
        for i in range(0, len(body), 65536):
            self.wfile.write(body[i:i + 65536])
            time.sleep(0.01)  # keep workers busy so races can manifest


def main() -> None:
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), SlowHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    tmp = Path(tempfile.mkdtemp())
    settings = dict(DEFAULT_SETTINGS, max_retries=3, retry_delay_seconds=1)
    engine = DownloadEngine(settings, on_update=lambda i: None)
    item = engine.add(DownloadItem(url=f"http://127.0.0.1:{port}/s.bin",
                                   save_dir=str(tmp), connections=4))
    # Rapid lifecycle hammering
    for _ in range(6):
        time.sleep(0.15)
        engine.pause(item.id)
        engine.resume(item.id)
    engine.restart(item.id)
    for _ in range(3):
        time.sleep(0.15)
        engine.pause(item.id)
        engine.resume(item.id)
    deadline = time.time() + 90
    while time.time() < deadline and item.status not in (Status.COMPLETED, Status.FAILED):
        time.sleep(0.1)
    assert item.status == Status.COMPLETED, f"{item.status} {item.error}"
    assert hashlib.sha256((tmp / "s.bin").read_bytes()).hexdigest() == \
        hashlib.sha256(DATA).hexdigest(), "file corrupted after lifecycle stress"
    # No duplicate workers remain
    assert not engine._threads[item.id].is_alive()
    engine.shutdown()
    srv.shutdown()
    print("STRESS TEST PASSED (hash verified after pause/resume/restart hammering)")


if __name__ == "__main__":
    main()
