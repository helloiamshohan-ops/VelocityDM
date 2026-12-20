"""Engine tests against a local range-capable HTTP server."""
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
from velocitydm.models import DownloadItem, Status, categorize
from velocitydm.store import Store, DEFAULT_SETTINGS

DATA = os.urandom(4 * 1024 * 1024 + 12345)


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-Length", str(len(DATA)))
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()

    def do_GET(self):
        rng = self.headers.get("Range")
        if rng:
            spec = rng.split("=", 1)[1]
            start_s, _, end_s = spec.partition("-")
            start = int(start_s)
            end = int(end_s) if end_s else len(DATA) - 1
            body = DATA[start:end + 1]
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(DATA)}")
        else:
            body = DATA
            self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        # drip-feed so pause can be observed
        view = memoryview(body)
        for i in range(0, len(body), 65536):
            self.wfile.write(view[i:i + 65536])
            time.sleep(0.01)


def serve():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def wait_status(item, statuses, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if item.status in statuses:
            return True
        time.sleep(0.05)
    return False


def main():
    srv, port = serve()
    tmp = Path(tempfile.mkdtemp())
    settings = dict(DEFAULT_SETTINGS, max_concurrent=2, max_retries=2, retry_delay_seconds=1)
    events = []
    engine = DownloadEngine(settings, on_update=lambda i: None,
                            on_event=lambda e, i: events.append(e))
    url = f"http://127.0.0.1:{port}/file.zip"

    # segmented download completes byte-identical
    item = engine.add(DownloadItem(url=url, save_dir=str(tmp), connections=4))
    assert wait_status(item, {Status.COMPLETED, Status.FAILED}), item.status
    assert item.status == Status.COMPLETED, item.error
    got = (tmp / "file.zip").read_bytes()
    assert hashlib.sha256(got).hexdigest() == hashlib.sha256(DATA).hexdigest()
    assert len(item.segments) >= 2, item.segments
    print("segmented download OK, segments:", len(item.segments))

    # pause then resume
    item2 = engine.add(DownloadItem(url=url, save_dir=str(tmp), filename="second.zip",
                                    connections=2))
    time.sleep(0.4)
    engine.pause(item2.id)
    time.sleep(0.5)
    paused_at = item2.downloaded
    assert item2.status == Status.PAUSED, item2.status
    engine.resume(item2.id)
    assert wait_status(item2, {Status.COMPLETED, Status.FAILED}), item2.status
    assert item2.status == Status.COMPLETED, item2.error
    assert (tmp / "second.zip").read_bytes() == DATA
    print(f"pause/resume OK (paused at {paused_at} bytes)")

    # categories + store round-trip
    assert categorize("movie.mkv") == "Video"
    assert categorize("setup.exe") == "Programs"
    store = Store(tmp / "test.db")
    store.save(item)
    loaded = store.load_all()
    assert loaded and loaded[0].filename == "file.zip"
    assert "completed" in events
    print("categories/store/events OK")
    engine.shutdown()
    srv.shutdown()
    print("ALL TESTS PASSED")


if __name__ == "__main__":
    main()
