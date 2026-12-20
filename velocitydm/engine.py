"""Segmented multi-connection download engine (stdlib only).

Features: HTTP/HTTPS range segmentation, FTP resume, pause/resume with
persisted segment state, retries with backoff, global speed limit,
queue with max-concurrent, scheduler, per-download credentials/referer/proxy.
"""
from __future__ import annotations

import base64
import ftplib
import hashlib
import logging
import os
import re
import ssl
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

from .models import DownloadItem, Segment, Status

CHUNK = 256 * 1024
log = logging.getLogger("velocitydm.engine")
try:
    from .secrets import install_log_redaction as _install_redaction
    _install_redaction()
except Exception:
    pass
MIN_SEGMENT = 1024 * 1024  # don't segment files smaller than 1 MiB per connection


class _RateLimiter:
    """Simple global token bucket (bytes/sec); 0 = unlimited."""

    def __init__(self) -> None:
        self.rate = 0
        self._lock = threading.Lock()
        self._allowance = 0.0
        self._last = time.monotonic()

    def wait(self, nbytes: int, stop: threading.Event) -> None:
        if self.rate <= 0:
            return
        while not stop.is_set():
            with self._lock:
                now = time.monotonic()
                self._allowance = min(
                    max(self.rate, nbytes),
                    self._allowance + (now - self._last) * self.rate)
                self._last = now
                if self._allowance >= 0:
                    # Debt model: grant now, pay back over time. A limit
                    # below the chunk size can never deadlock this way.
                    self._allowance -= nbytes
                    return
                deficit = -self._allowance / self.rate
            stop.wait(min(deficit, 0.25))


class DownloadEngine:
    def __init__(self, settings: dict, on_update: Callable[[DownloadItem], None],
                 on_event: Callable[[str, DownloadItem], None] | None = None):
        self.settings = settings
        self.on_update = on_update
        self.on_event = on_event or (lambda *_: None)
        self.items: dict[str, DownloadItem] = {}
        self._controls: dict[str, threading.Event] = {}   # set = pause/stop requested
        self._threads: dict[str, threading.Thread] = {}
        self._generations: dict[str, int] = {}
        # Ownership locks make generation check + file write atomic:
        # invalidation cannot interleave between check and write.
        self._ownership_locks: dict[str, threading.Lock] = {}
        self._lock = threading.Lock()
        self.limiter = _RateLimiter()
        self.limiter.rate = int(settings.get("speed_limit_kbps", 0)) * 1024
        self._scheduler_stop = threading.Event()
        threading.Thread(target=self._scheduler_loop, daemon=True).start()

    # ---------- public API ----------
    def find_duplicate(self, url: str, filename: str = "") -> DownloadItem | None:
        for other in self.items.values():
            if other.url == url and other.status != Status.CANCELLED:
                if not filename or other.filename == filename:
                    return other
        return None

    def add(self, item: DownloadItem, start: bool = True) -> DownloadItem:
        with self._lock:
            self.items[item.id] = item
            self._controls[item.id] = threading.Event()
        if item.scheduled_at > time.time():
            item.status = Status.SCHEDULED
        elif start:
            item.status = Status.QUEUED
        self._notify(item)
        self._pump()
        return item

    def pause(self, item_id: str) -> None:
        item = self.items.get(item_id)
        if item and item.status in (Status.DOWNLOADING, Status.QUEUED, Status.SCHEDULED):
            self._invalidate_generation(item_id)
            item.status = Status.PAUSED
            item.speed = 0
            self._notify(item)
            self._pump()

    def resume(self, item_id: str) -> None:
        item = self.items.get(item_id)
        if item and item.status in (Status.PAUSED, Status.FAILED, Status.CANCELLED):
            if not self._join_worker(item_id):  # never two writers on one .part
                item.error = "previous worker still running; resume aborted for safety"
                item.status = Status.FAILED
                self._notify(item)
                return
            item.error = ""
            item.retries = 0
            item.status = Status.QUEUED
            self._controls[item_id].clear()
            self._notify(item)
            self._pump()

    def cancel(self, item_id: str, delete_partial: bool = False) -> None:
        item = self.items.get(item_id)
        if not item:
            return
        self._invalidate_generation(item_id)
        joined = self._join_worker(item_id) if delete_partial else True
        item.status = Status.CANCELLED
        item.speed = 0
        if delete_partial and joined:
            item.part_path.unlink(missing_ok=True)
            item.downloaded = 0
            item.segments = []
        self._notify(item)
        self._pump()

    def _ownership_lock(self, item_id: str) -> threading.Lock:
        with self._lock:
            return self._ownership_locks.setdefault(item_id, threading.Lock())

    def _invalidate_generation(self, item_id: str) -> None:
        """Atomically revoke write ownership from the current generation."""
        with self._ownership_lock(item_id):
            self._generations[item_id] = self._generations.get(item_id, 0) + 1
        ev = self._controls.get(item_id)
        if ev:
            ev.set()

    def _join_worker(self, item_id: str, timeout: float = 10) -> bool:
        """True only when the previous worker is confirmed terminated.
        A timed-out join is a FAILURE: the .part file must not be reused,
        truncated, renamed, or deleted while a writer may still exist."""
        t = self._threads.get(item_id)
        if t and t.is_alive() and t is not threading.current_thread():
            t.join(timeout)
            if t.is_alive():
                log.error("worker for %s did not terminate within %.0fs", item_id, timeout)
                return False
        return True

    def restart(self, item_id: str) -> None:
        item = self.items.get(item_id)
        if not item:
            return
        self._invalidate_generation(item_id)
        if not self._join_worker(item_id):
            item.error = "previous worker still running; restart aborted for safety"
            item.status = Status.FAILED
            self._notify(item)
            return
        item.part_path.unlink(missing_ok=True)
        item.downloaded = 0
        item.segments = []
        item.total_size = 0
        item.completed_at = 0
        self._controls[item_id].clear()
        item.status = Status.QUEUED
        self._notify(item)
        self._pump()

    def remove(self, item_id: str) -> None:
        self.cancel(item_id)
        if not self._join_worker(item_id):
            log.error("remove: worker for %s still running; keeping entry", item_id)
            return
        _item_limiters.pop(item_id, None)
        with self._lock:
            self.items.pop(item_id, None)

    def shutdown(self) -> None:
        self._scheduler_stop.set()
        for ev in self._controls.values():
            ev.set()
        for item_id in list(self._threads):
            self._join_worker(item_id, timeout=5)

    # ---------- queue / scheduler ----------
    def _pump(self) -> None:
        with self._lock:
            active = sum(1 for i in self.items.values() if i.status == Status.DOWNLOADING)
            limit = max(1, int(self.settings.get("max_concurrent", 3)))
            for item in sorted(self.items.values(), key=lambda i: (-i.priority, i.created_at)):
                if active >= limit:
                    break
                if item.status == Status.QUEUED:
                    existing = self._threads.get(item.id)
                    if existing and existing.is_alive():
                        continue  # never duplicate workers for one download
                    item.status = Status.DOWNLOADING
                    self._generations[item.id] = self._generations.get(item.id, 0) + 1
                    self._controls[item.id] = threading.Event()
                    gen = self._generations[item.id]
                    t = threading.Thread(target=self._run, args=(item, gen), daemon=True)
                    self._threads[item.id] = t
                    t.start()
                    active += 1
                    self._notify(item)

    def _scheduler_loop(self) -> None:
        while not self._scheduler_stop.wait(2):
            now = time.time()
            changed = False
            for item in list(self.items.values()):
                if item.status == Status.SCHEDULED and 0 < item.scheduled_at <= now:
                    item.status = Status.QUEUED
                    changed = True
                    self._notify(item)
            if changed:
                self._pump()

    # ---------- worker ----------
    def _notify(self, item: DownloadItem) -> None:
        try:
            self.on_update(item)
        except Exception as exc:
            # Never silently swallow persistence failures.
            log.error("persistence failed for %s: %s", item.filename, exc)
            item.error = f"persistence error: {exc}"

    def _run(self, item: DownloadItem, generation: int = 0) -> None:
        stop = self._controls[item.id]
        item._generation = generation  # type: ignore[attr-defined]
        max_retries = int(self.settings.get("max_retries", 5))
        try:
            while True:
                try:
                    self._download(item, stop)
                    break
                except _Paused:
                    return
                except _RestartFresh:
                    log.warning("validator changed for %s; restarting fresh", item.filename)
                    item.part_path.unlink(missing_ok=True)
                    item.segments = []
                    item.downloaded = 0
                    item.etag = ""
                    if stop.is_set():
                        return
                    continue
                except Exception as exc:  # network / IO error -> retry
                    if stop.is_set():
                        return
                    item.retries += 1
                    item.error = str(exc)
                    log.warning("download %s attempt %d failed: %s", item.filename, item.retries, exc)
                    if getattr(exc, "fatal", False) or item.retries > max_retries:
                        item.status = Status.FAILED
                        item.speed = 0
                        self._notify(item)
                        self.on_event("failed", item)
                        return
                    self._notify(item)
                    delay = float(self.settings.get("retry_delay_seconds", 5)) * (2 ** (item.retries - 1))
                    delay = max(delay, getattr(exc, "retry_after", 0) or 0)
                    if stop.wait(min(delay, 60)):
                        return
            if stop.is_set():
                return
            # finalize
            part = item.part_path
            if part.exists():
                final = item.save_path
                if final.exists():
                    stem, suffix = final.stem, final.suffix
                    n = 1
                    while final.exists():
                        final = final.with_name(f"{stem} ({n}){suffix}")
                        n += 1
                os.replace(part, final)
                item.filename = final.name
            if item.save_path.exists():
                item.computed_sha256 = _sha256(item.save_path)
                if item.checksum_sha256 and item.computed_sha256.lower() != item.checksum_sha256.lower():
                    item.status = Status.FAILED
                    item.error = "SHA-256 checksum mismatch"
                    item.speed = 0
                    self._notify(item)
                    self.on_event("failed", item)
                    return
            item.status = Status.COMPLETED
            item.completed_at = time.time()
            item.downloaded = item.total_size or item.downloaded
            item.speed = 0
            self._notify(item)
            self.on_event("completed", item)
        finally:
            if item.status == Status.DOWNLOADING:
                item.status = Status.PAUSED
                self._notify(item)
            self._pump()

    def _headers(self, item: DownloadItem, extra: dict | None = None) -> dict:
        h = {"User-Agent": item.user_agent or self.settings.get("user_agent", "VelocityDM/1.0"),
             "Accept-Encoding": "identity"}
        if item.referer:
            h["Referer"] = item.referer
        if getattr(item, "cookies", ""):
            h["Cookie"] = item.cookies
        if item.username:
            token = base64.b64encode(f"{item.username}:{item.password}".encode()).decode()
            h["Authorization"] = f"Basic {token}"
        if extra:
            h.update(extra)
        return h

    def _opener(self) -> urllib.request.OpenerDirector:
        handlers: list = [urllib.request.HTTPSHandler(context=ssl.create_default_context())]
        proxy = (self.settings.get("proxy") or "").strip()
        if proxy:
            handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
        return urllib.request.build_opener(*handlers)

    def _probe(self, item: DownloadItem) -> tuple[int, bool, str]:
        """Return (total_size, resumable, filename_hint) via HEAD / ranged GET."""
        if urlparse(item.url).scheme == "ftp":
            return self._probe_ftp(item)
        opener = self._opener()
        req = urllib.request.Request(item.url, headers=self._headers(item), method="HEAD")
        try:
            with opener.open(req, timeout=30) as resp:
                item.etag = resp.headers.get("ETag") or resp.headers.get("Last-Modified") or item.etag
                size = int(resp.headers.get("Content-Length") or 0)
                resumable = "bytes" in (resp.headers.get("Accept-Ranges") or "")
                cd = resp.headers.get("Content-Disposition") or ""
                return size, resumable, _filename_from_disposition(cd)
        except Exception:
            pass
        req = urllib.request.Request(
            item.url, headers=self._headers(item, {"Range": "bytes=0-0"}))
        with opener.open(req, timeout=30) as resp:
            if resp.status == 206:
                cr = resp.headers.get("Content-Range") or ""
                total = int(cr.rsplit("/", 1)[-1]) if "/" in cr else 0
                return total, True, _filename_from_disposition(
                    resp.headers.get("Content-Disposition") or "")
            return int(resp.headers.get("Content-Length") or 0), False, ""

    def _probe_ftp(self, item: DownloadItem) -> tuple[int, bool, str]:
        u = urlparse(item.url)
        ftp = ftplib.FTP(timeout=30)
        ftp.connect(u.hostname, u.port or 21)
        ftp.login(item.username or "anonymous", item.password or "velocitydm@example.com")
        try:
            size = ftp.size(u.path) or 0
        except Exception:
            size = 0
        ftp.quit()
        return size, size > 0, ""

    def _download(self, item: DownloadItem, stop: threading.Event) -> None:
        scheme = urlparse(item.url).scheme.lower()
        if scheme not in ("http", "https", "ftp"):
            raise HttpError(400, f"unsupported URL scheme: {scheme or 'none'}")
        Path(item.save_dir).mkdir(parents=True, exist_ok=True)
        size, resumable, name_hint = self._probe(item)
        if name_hint and item.filename in ("download.bin", ""):
            from .models import sanitize_filename
            item.filename = sanitize_filename(name_hint)
            from .models import categorize
            item.category = categorize(item.filename)
        if size:
            item.total_size = size
        item.resumable = resumable
        self._notify(item)

        if urlparse(item.url).scheme == "ftp":
            self._download_ftp(item, stop)
            return
        if not resumable or not size:
            item.segments = [Segment(0, 0, size - 1 if size else -1, 0)]
            item.downloaded = 0
            self._download_segment(item, item.segments[0], stop, single=True,
                                   speed_state={"bytes": 0, "t": time.monotonic()})
            return

        # (re)build segments, preserving prior progress when layout matches
        conns = _optimal_connections(size, int(item.connections or 8))
        if not item.segments or sum(s.size for s in item.segments) != size:
            # Adaptive allocation: split into ~4x more chunks than workers so
            # fast connections steal work from slow/stalled ones.
            chunks = max(conns, min(conns * 4, size // (256 * 1024) or 1))
            item.segments = _split(size, chunks)
            if not item.part_path.exists():
                item.downloaded = 0
        # preallocate
        if not item.part_path.exists() or item.part_path.stat().st_size != size:
            with open(item.part_path, "wb") as fh:
                fh.truncate(size)
            if item.part_path.stat().st_size == size and item.downloaded and \
                    all(s.downloaded == 0 for s in item.segments):
                item.downloaded = 0
        item.downloaded = sum(s.downloaded for s in item.segments)

        errors: list[Exception] = []
        threads = []
        work_lock = threading.Lock()
        speed_state = {"bytes": item.downloaded, "t": time.monotonic()}

        chunk_attempts: dict[int, int] = {}

        def worker(seg: Segment) -> None:
            try:
                if not seg.complete:
                    self._download_segment(item, seg, stop, speed_state=speed_state)
            except _Paused:
                pass
            except _RestartFresh:
                errors.append(_RestartFresh())
            except Exception as exc:
                if getattr(exc, "fatal", False):
                    errors.append(exc)
                    return
                chunk_attempts[seg.index] = chunk_attempts.get(seg.index, 0) + 1
                if chunk_attempts[seg.index] <= 3 and not stop.is_set():
                    log.warning("chunk %d of %s failed (%s); requeueing",
                                seg.index, item.filename, exc)
                    with work_lock:
                        pending.append(seg)
                else:
                    errors.append(exc)

        pending = [s for s in item.segments if not s.complete]

        active_workers = [0]

        def pull_worker() -> None:
            while not stop.is_set() and not errors:
                with work_lock:
                    if pending:
                        seg = pending.pop(0)
                        active_workers[0] += 1
                    elif active_workers[0] == 0:
                        return
                    else:
                        seg = None
                if seg is None:
                    time.sleep(0.05)
                    continue
                try:
                    worker(seg)
                finally:
                    with work_lock:
                        active_workers[0] -= 1

        for _ in range(min(conns, len(pending) or 1)):
            t = threading.Thread(target=pull_worker, daemon=True)
            threads.append(t)
            t.start()
        for t in threads:
            t.join()
        if stop.is_set():
            raise _Paused()
        if errors:
            raise errors[0]
        item.downloaded = sum(s.downloaded for s in item.segments)
        if item.downloaded < size:
            raise IOError(f"incomplete: {item.downloaded}/{size} bytes")

    def _download_segment(self, item: DownloadItem, seg: Segment,
                          stop: threading.Event, single: bool = False,
                          speed_state: dict | None = None) -> None:
        start = seg.start + seg.downloaded
        headers = {}
        if not single or seg.downloaded:
            headers["Range"] = f"bytes={start}-{seg.end if seg.end >= 0 else ''}"
            if item.etag and seg.downloaded and not item.etag.startswith("W/"):
                headers["If-Range"] = item.etag
        req = urllib.request.Request(item.url, headers=self._headers(item, headers))
        opener = self._opener()
        mode = "r+b" if item.part_path.exists() else "w+b"
        try:
            resp_ctx = opener.open(req, timeout=60)
        except urllib.error.HTTPError as e:
            retry_after = 0.0
            if e.code == 429:
                try:
                    retry_after = float(e.headers.get("Retry-After") or 0)
                except (TypeError, ValueError):
                    retry_after = 30.0
            if e.code == 416 and seg.complete:
                return
            raise HttpError(e.code, f"HTTP {e.code} {e.reason}", retry_after) from e
        with resp_ctx as resp:
            if headers and resp.status not in (200, 206):
                raise HttpError(resp.status)
            if headers and resp.status == 200 and start > 0:
                # Range ignored or If-Range validator changed: file changed
                # on the server or resume is unsafe -> restart from scratch.
                raise _RestartFresh()
            if resp.status == 206:
                cr = resp.headers.get("Content-Range") or ""
                m = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+|\*)", cr.strip())
                if not m:
                    raise IOError(f"malformed Content-Range: {cr!r}")
                got_start, got_end = int(m.group(1)), int(m.group(2))
                if got_start != start:
                    raise IOError(f"range mismatch: asked {start}, got {got_start}")
                if seg.end >= 0 and got_end > seg.end:
                    raise IOError(f"range end {got_end} exceeds segment end {seg.end}")
                if m.group(3) != "*" and item.total_size and int(m.group(3)) != item.total_size:
                    raise _RestartFresh()  # total changed: content changed
            with open(item.part_path, mode) as fh:
                fh.seek(start)
                while True:
                    if stop.is_set() or self._generations.get(item.id) != getattr(item, "_generation", None):
                        raise _Paused()  # stale generation must never write
                    chunk = resp.read(CHUNK)
                    if not chunk:
                        break
                    if seg.end >= 0:
                        remaining = seg.size - seg.downloaded
                        chunk = chunk[:remaining]
                    self.limiter.wait(len(chunk), stop)
                    _item_limiter(item).wait(len(chunk), stop)
                    with self._ownership_lock(item.id):
                        if self._generations.get(item.id) != getattr(item, "_generation", None):
                            raise _Paused()  # stale generation: no write
                        fh.write(chunk)
                        seg.downloaded += len(chunk)
                    if single:
                        item.downloaded = seg.downloaded
                        if item.total_size == 0:
                            item.total_size = 0
                    else:
                        item.downloaded = sum(s.downloaded for s in item.segments)
                    self._update_speed(item, speed_state)
                    self._notify(item)
                    if seg.end >= 0 and seg.complete:
                        break
        if seg.end >= 0 and not seg.complete:
            raise IOError("connection closed early")

    def _update_speed(self, item: DownloadItem, state: dict | None) -> None:
        now = time.monotonic()
        if state is None:
            return
        dt = now - state["t"]
        if dt >= 0.5:
            item.speed = max(0.0, (item.downloaded - state["bytes"]) / dt)
            state["bytes"] = item.downloaded
            state["t"] = now

    def _download_ftp(self, item: DownloadItem, stop: threading.Event) -> None:
        u = urlparse(item.url)
        offset = item.part_path.stat().st_size if item.part_path.exists() and item.resumable else 0
        item.downloaded = offset
        ftp = ftplib.FTP(timeout=60)
        ftp.connect(u.hostname, u.port or 21)
        ftp.login(item.username or "anonymous", item.password or "velocitydm@example.com")
        ftp.voidcmd("TYPE I")
        speed_state = {"bytes": offset, "t": time.monotonic()}
        with open(item.part_path, "ab" if offset else "wb") as fh:
            def cb(data: bytes) -> None:
                if stop.is_set():
                    raise _Paused()
                self.limiter.wait(len(data), stop)
                fh.write(data)
                item.downloaded += len(data)
                self._update_speed(item, speed_state)
                self._notify(item)
            try:
                ftp.retrbinary(f"RETR {u.path}", cb, blocksize=CHUNK, rest=offset or None)
            finally:
                try:
                    ftp.quit()
                except Exception:
                    pass
        if item.total_size and item.downloaded < item.total_size:
            raise IOError("FTP transfer incomplete")


class _Paused(Exception):
    pass


class _RestartFresh(Exception):
    """Server content changed / range unsafe: discard partial and restart."""


class HttpError(IOError):
    def __init__(self, status: int, message: str = "", retry_after: float = 0):
        super().__init__(message or f"HTTP {status}")
        self.status = status
        self.retry_after = retry_after

    @property
    def fatal(self) -> bool:
        return self.status in (400, 401, 403, 404, 410)


def _split(size: int, conns: int) -> list[Segment]:
    per = size // conns
    segs = []
    for i in range(conns):
        start = i * per
        end = size - 1 if i == conns - 1 else (i + 1) * per - 1
        segs.append(Segment(i, start, end, 0))
    return segs


def _filename_from_disposition(cd: str) -> str:
    if "filename=" in cd:
        name = cd.split("filename=", 1)[1].strip().strip('"').split(";")[0].strip()
        return Path(name).name
    return ""


_item_limiters: dict[str, _RateLimiter] = {}


def _item_limiter(item: DownloadItem) -> _RateLimiter:
    lim = _item_limiters.get(item.id)
    if lim is None:
        lim = _RateLimiter()
        _item_limiters[item.id] = lim
    lim.rate = int(item.speed_limit_kbps or 0) * 1024
    return lim


def _optimal_connections(size: int, requested: int) -> int:
    """More connections help only when the file is large enough to amortize
    connection setup; small files download faster on fewer connections."""
    requested = max(1, min(requested, 32))
    if size < 2 * 1024 * 1024:
        return 1
    if size < 16 * 1024 * 1024:
        return min(requested, 4)
    if size < 128 * 1024 * 1024:
        return min(requested, 8)
    return requested


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()
