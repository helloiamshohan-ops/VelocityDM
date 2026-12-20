"""Data models for VelocityDM."""
from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass, field, asdict
from enum import Enum
from pathlib import Path
from urllib.parse import urlparse, unquote


class Status(str, Enum):
    QUEUED = "Queued"
    DOWNLOADING = "Downloading"
    PAUSED = "Paused"
    COMPLETED = "Completed"
    FAILED = "Failed"
    CANCELLED = "Cancelled"
    SCHEDULED = "Scheduled"


CATEGORY_EXTENSIONS: dict[str, set[str]] = {
    "Compressed": {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".iso", ".dmg"},
    "Documents": {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".epub", ".mobi"},
    "Music": {".mp3", ".flac", ".wav", ".ogg", ".m4a", ".aac", ".wma"},
    "Programs": {".exe", ".msi", ".apk", ".deb", ".rpm", ".appimage", ".bat", ".sh"},
    "Video": {".mp4", ".mkv", ".avi", ".mov", ".webm", ".wmv", ".flv", ".m4v", ".ts"},
    "Images": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".svg", ".tiff"},
}
CATEGORIES = ["All Downloads", *CATEGORY_EXTENSIONS.keys(), "Other", "Completed", "Unfinished"]


def categorize(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    for cat, exts in CATEGORY_EXTENSIONS.items():
        if ext in exts:
            return cat
    return "Other"


def filename_from_url(url: str) -> str:
    name = unquote(Path(urlparse(url).path).name)
    return name or "download.bin"


@dataclass
class Segment:
    index: int
    start: int
    end: int          # inclusive; -1 = to EOF
    downloaded: int = 0

    @property
    def size(self) -> int:
        return (self.end - self.start + 1) if self.end >= 0 else 0

    @property
    def complete(self) -> bool:
        return self.end >= 0 and self.downloaded >= self.size


@dataclass
class DownloadItem:
    url: str
    save_dir: str
    filename: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    category: str = ""
    status: Status = Status.QUEUED
    total_size: int = 0
    downloaded: int = 0
    connections: int = 8
    resumable: bool = False
    error: str = ""
    referer: str = ""
    user_agent: str = ""
    username: str = ""
    password: str = ""
    scheduled_at: float = 0.0     # epoch; 0 = start immediately
    created_at: float = field(default_factory=time.time)
    completed_at: float = 0.0
    retries: int = 0
    priority: int = 0             # -1 low, 0 normal, 1 high
    queue: str = "Main"
    speed_limit_kbps: int = 0     # per-download, 0 = unlimited
    checksum_sha256: str = ""     # expected hash, verified on completion
    computed_sha256: str = ""
    etag: str = ""
    cookies: str = ""             # memory only, never persisted
    segments: list[Segment] = field(default_factory=list)
    speed: float = 0.0            # bytes/sec, live only

    def __post_init__(self) -> None:
        if not self.filename:
            self.filename = filename_from_url(self.url)
        self.filename = sanitize_filename(self.filename)
        if not self.category:
            self.category = categorize(self.filename)
        if isinstance(self.status, str):
            self.status = Status(self.status)

    @property
    def save_path(self) -> Path:
        return Path(self.save_dir) / self.filename

    @property
    def part_path(self) -> Path:
        return Path(self.save_dir) / (self.filename + ".part")

    @property
    def progress(self) -> float:
        if self.status == Status.COMPLETED:
            return 100.0
        if self.total_size <= 0:
            return 0.0
        return min(100.0, self.downloaded * 100.0 / self.total_size)

    @property
    def eta_seconds(self) -> float:
        if self.speed <= 0 or self.total_size <= 0:
            return -1
        return max(0.0, (self.total_size - self.downloaded) / self.speed)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["status"] = self.status.value
        d.pop("speed", None)
        d.pop("password", None)  # never persist credentials in plain history export
        d.pop("cookies", None)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "DownloadItem":
        d = dict(d)
        segs = [Segment(**s) for s in d.pop("segments", [])]
        item = cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})
        item.segments = segs
        return item


def sanitize_filename(name: str) -> str:
    """Strip path traversal and illegal characters from a file name."""
    name = name.replace("\\", "/").split("/")[-1].strip()
    name = re.sub(r'[<>:"|?*\x00-\x1f]', "_", name)
    name = name.strip(". ")
    return name or "download.bin"
