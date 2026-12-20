"""Reproducible VelocityDM benchmark harness (stdlib + velocitydm engine).

Runs a local range-capable HTTP server with configurable per-connection
throttle and latency, then measures the engine under several scenarios.
Prints a markdown table and writes BENCHMARKS.md in the project root.

Usage:  python tests/benchmark.py
"""
from __future__ import annotations

import hashlib
import http.server
import os
import platform
import resource
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from velocitydm.engine import DownloadEngine          # noqa: E402
from velocitydm.models import DownloadItem, Status    # noqa: E402
from velocitydm.store import DEFAULT_SETTINGS         # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MB = 1024 * 1024
# Deterministic payload (repeating pattern) so hashes are reproducible.
_PATTERN = bytes(range(256)) * 4096  # 1 MiB


def payload(size: int) -> bytes:
    reps, rem = divmod(size, len(_PATTERN))
    return _PATTERN * reps + _PATTERN[:rem]


class BenchHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    throttle_bps = 0      # per-connection bytes/sec, 0 = unlimited
    latency_s = 0.0

    def log_message(self, *a):
        pass

    def _size(self) -> int:
        # path: /f/<size>/file.bin
        try:
            return int(self.path.split("/")[2])
        except Exception:
            return MB

    def do_HEAD(self):
        size = self._size()
        self.send_response(200)
        self.send_header("Content-Length", str(size))
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()

    def do_GET(self):
        if self.latency_s:
            time.sleep(self.latency_s)
        size = self._size()
        data = payload(size)
        rng = self.headers.get("Range")
        if rng:
            spec = rng.split("=", 1)[1]
            start_s, _, end_s = spec.partition("-")
            start = int(start_s)
            end = int(end_s) if end_s else size - 1
            body = data[start:end + 1]
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            body = data
            self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        chunk = 64 * 1024
        view = memoryview(body)
        sent_at = time.monotonic()
        sent = 0
        try:
            for i in range(0, len(body), chunk):
                part = view[i:i + chunk]
                self.wfile.write(part)
                sent += len(part)
                if self.throttle_bps:
                    expected = sent / self.throttle_bps
                    delay = sent_at + expected - time.monotonic()
                    if delay > 0:
                        time.sleep(delay)
        except (BrokenPipeError, ConnectionResetError):
            pass


@dataclass
class Result:
    scenario: str
    size_mb: float
    connections: int
    seconds: float
    avg_mbps: float
    peak_mbps: float
    cpu_s: float
    rss_mb: float
    ok: bool
    note: str = ""


def _cpu() -> float:
    r = resource.getrusage(resource.RUSAGE_SELF)
    c = resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime + r.ru_stime + c.ru_utime + c.ru_stime


def _rss_mb() -> float:
    # ru_maxrss is KiB on Linux, bytes on macOS
    v = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return v / 1024 if sys.platform.startswith("linux") else v / MB


def run_downloads(engine: DownloadEngine, items: list[DownloadItem],
                  timeout: float = 180) -> tuple[float, float]:
    """Wait for items; return (elapsed, peak sampled throughput MB/s)."""
    start = time.monotonic()
    peak = 0.0
    last_bytes = sum(i.downloaded for i in items)
    last_t = start
    deadline = start + timeout
    while time.monotonic() < deadline:
        if all(i.status in (Status.COMPLETED, Status.FAILED) for i in items):
            break
        time.sleep(0.02)
        now = time.monotonic()
        cur = sum(i.downloaded for i in items)
        if now - last_t >= 0.1:
            peak = max(peak, (cur - last_bytes) / (now - last_t) / MB)
            peak = max(peak, max((i.speed for i in items), default=0) / MB)
            last_bytes, last_t = cur, now
    return time.monotonic() - start, peak


def scenario(name: str, port: int, size: int, conns: int, throttle: int,
             latency: float, tmp: Path, count: int = 1) -> Result:
    BenchHandler.throttle_bps = throttle
    BenchHandler.latency_s = latency
    settings = dict(DEFAULT_SETTINGS, max_concurrent=max(3, count),
                    max_retries=2, retry_delay_seconds=1)
    engine = DownloadEngine(settings, on_update=lambda i: None)
    cpu0 = _cpu()
    items = []
    for n in range(count):
        # Short unique names: the engine sanitizes/truncates long filenames,
        # which would collide across scenarios in the same directory.
        uniq = f"bench_{abs(hash((name, time.time_ns()))) % 10**8}_{n}.bin"
        item = DownloadItem(
            url=f"http://127.0.0.1:{port}/f/{size}/file{n}.bin",
            save_dir=str(tmp), filename=uniq,
            connections=conns)
        items.append(engine.add(item))
    elapsed, peak = run_downloads(engine, items)
    engine.shutdown()
    ok = all(i.status == Status.COMPLETED for i in items)
    expected = hashlib.sha256(payload(size)).hexdigest()
    for i in items:
        p = Path(i.save_dir) / i.filename
        ok = ok and p.exists() and hashlib.sha256(p.read_bytes()).hexdigest() == expected
    total = size * count
    return Result(name, total / MB, conns, elapsed,
                  total / MB / elapsed if elapsed else 0, peak,
                  _cpu() - cpu0, _rss_mb(), ok)


def scenario_pause_resume(port: int, tmp: Path) -> Result:
    size, conns = 8 * MB, 4
    BenchHandler.throttle_bps = 1 * MB
    BenchHandler.latency_s = 0.05
    settings = dict(DEFAULT_SETTINGS, max_concurrent=3, max_retries=2,
                    retry_delay_seconds=1)
    engine = DownloadEngine(settings, on_update=lambda i: None)
    cpu0 = _cpu()
    item = engine.add(DownloadItem(
        url=f"http://127.0.0.1:{port}/f/{size}/file.bin",
        save_dir=str(tmp), filename="pause_resume.bin", connections=conns))
    start = time.monotonic()
    while item.downloaded < size * 0.4 and time.monotonic() - start < 60:
        time.sleep(0.02)
    engine.pause(item.id)
    time.sleep(0.6)  # let segment threads settle
    paused_bytes = item.downloaded
    resume_at = time.monotonic()
    engine.resume(item.id)
    recovery = None
    while time.monotonic() - resume_at < 120:
        if recovery is None and item.downloaded > paused_bytes:
            recovery = time.monotonic() - resume_at
        if item.status in (Status.COMPLETED, Status.FAILED):
            break
        time.sleep(0.01)
    elapsed = time.monotonic() - start
    engine.shutdown()
    p = Path(item.save_dir) / item.filename
    ok = (item.status == Status.COMPLETED and p.exists()
          and hashlib.sha256(p.read_bytes()).hexdigest()
          == hashlib.sha256(payload(size)).hexdigest())
    return Result("Pause/resume recovery (8MB, 4 conn)", size / MB, conns,
                  elapsed, size / MB / elapsed, 0, _cpu() - cpu0, _rss_mb(), ok,
                  note=f"paused at {paused_bytes/MB:.1f}MB, "
                       f"recovery to first new byte: "
                       f"{recovery:.2f}s" if recovery is not None else "no recovery")


def main() -> int:
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), BenchHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    tmp = Path(tempfile.mkdtemp(prefix="velocitydm-bench-"))
    results: list[Result] = []
    try:
        results.append(scenario("Small file 1MB, 1 conn, unthrottled",
                                port, 1 * MB, 1, 0, 0, tmp))
        results.append(scenario("Large 16MB, 1 conn, 2MB/s/conn, 50ms latency",
                                port, 16 * MB, 1, 2 * MB, 0.05, tmp))
        results.append(scenario("Large 16MB, 4 conn, 2MB/s/conn, 50ms latency",
                                port, 16 * MB, 4, 2 * MB, 0.05, tmp))
        results.append(scenario("Large 16MB, 8 conn, 2MB/s/conn, 50ms latency",
                                port, 16 * MB, 8, 2 * MB, 0.05, tmp))
        results.append(scenario("Large 16MB, 8 conn, unthrottled",
                                port, 16 * MB, 8, 0, 0, tmp))
        results.append(scenario_pause_resume(port, tmp))
        results.append(scenario("3 simultaneous x 4MB, 4 conn each, 2MB/s/conn",
                                port, 4 * MB, 4, 2 * MB, 0.05, tmp, count=3))
    finally:
        srv.shutdown()

    lines = [
        "| Scenario | Size (MB) | Conn | Time (s) | Avg (MB/s) | Peak (MB/s) | CPU (s) | Peak RSS (MB) | OK |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in results:
        lines.append(
            f"| {r.scenario} | {r.size_mb:.0f} | {r.connections} | {r.seconds:.2f} "
            f"| {r.avg_mbps:.2f} | {r.peak_mbps:.2f} | {r.cpu_s:.2f} "
            f"| {r.rss_mb:.0f} | {'yes' if r.ok else 'NO'} |")
    table = "\n".join(lines)
    notes = "\n".join(f"- {r.scenario}: {r.note}" for r in results if r.note)
    print(table)
    if notes:
        print(notes)

    env = (f"{platform.system()} {platform.release()} ({platform.machine()}), "
           f"Python {platform.python_version()}, {os.cpu_count()} CPUs")
    doc = f"""# VelocityDM Benchmarks

## Methodology

`tests/benchmark.py` runs a local range-capable HTTP server (stdlib
`ThreadingHTTPServer`) with configurable **per-connection throttle** and
**fixed latency**, serving a deterministic payload whose SHA-256 is verified
after every scenario. It drives the real `DownloadEngine` through its public
API only. Peak throughput is sampled every 100 ms from downloaded-byte deltas
and `item.speed`; CPU is `resource.getrusage` (self + children) delta; peak
RSS is `ru_maxrss`. Reproduce with:

```bash
python tests/benchmark.py
```

Per-connection throttling models servers that cap each connection, which is
the situation where segmented downloading helps. Unthrottled localhost numbers
mostly measure loopback + disk, not internet performance. The server runs in
the same process, so CPU/RSS figures include server-side payload handling and
overstate the client's own footprint; treat them as relative, not absolute.

## Environment

{env}. Localhost loopback, temp directory on local disk.

## Results

{table}

{notes}

## Honest limitations — no IDM comparison

Internet Download Manager is Windows-only, is not installed in this
environment, and cannot be benchmarked here under identical conditions.
**No claim is made that VelocityDM is faster or slower than IDM.** These
numbers only characterize VelocityDM's own engine (segmentation scaling,
pause/resume recovery, resource use) on a local synthetic server. A valid
IDM comparison would require both products on the same Windows machine,
same network, same server, same files, repeated runs.
"""
    (PROJECT_ROOT / "BENCHMARKS.md").write_text(doc)
    print(f"\nWrote {PROJECT_ROOT / 'BENCHMARKS.md'}")
    return 0 if all(r.ok for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
