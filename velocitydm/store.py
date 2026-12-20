"""SQLite persistence: download history + settings."""
from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from .models import DownloadItem, Status
from .secrets import protect, redact_url, unprotect

DEFAULT_SETTINGS = {
    "download_dir": str(Path.home() / "Downloads" / "VelocityDM"),
    "connections_per_download": 8,
    "max_concurrent": 3,
    "speed_limit_kbps": 0,          # 0 = unlimited
    "theme": "dark",
    "clipboard_monitor": True,
    "browser_api_port": 17999,
    "browser_api_enabled": True,
    "notifications": True,
    "max_retries": 5,
    "retry_delay_seconds": 5,
    "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "category_dirs": {},            # category -> directory override
    "schedule_enabled": False,
    "schedule_time": "02:00",
    "proxy": "",                    # e.g. http://127.0.0.1:8080
    "video_format": "best",
    "browser_api_token": "",
    "shutdown_after_downloads": False,
    "shutdown_action": "shutdown",  # or "sleep"
    "queues": ["Main"],
}


class Store:
    def __init__(self, db_path: Path):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(db_path), check_same_thread=False)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS downloads (id TEXT PRIMARY KEY, data TEXT, created_at REAL)"
        )
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)"
        )
        self._db.commit()
        # Integrity check + restrict DB file permissions (best effort).
        try:
            ok = self._db.execute("PRAGMA integrity_check").fetchone()
            if ok and ok[0] != "ok":
                raise sqlite3.DatabaseError(f"integrity check failed: {ok[0]}")
        except sqlite3.DatabaseError:
            raise
        self._db.execute("PRAGMA user_version = 2")  # schema version tracking
        self._db.commit()
        try:
            db_path.chmod(0o600)
        except OSError:
            pass

    # ---- downloads ----
    def save(self, item: DownloadItem) -> None:
        data = item.to_dict()
        # Never persist URL userinfo or sensitive referer parameters.
        data["url"] = redact_url(str(data.get("url", "")))
        data["referer"] = redact_url(str(data.get("referer", "")))
        # Passwords only as OS-protected ciphertext, never plaintext.
        if item.password:
            data["password_enc"] = protect(item.password)
        with self._lock:
            try:
                self._db.execute(
                    "INSERT OR REPLACE INTO downloads VALUES (?,?,?)",
                    (item.id, json.dumps(data), item.created_at),
                )
                self._db.commit()
            except Exception:
                self._db.rollback()
                raise

    def delete(self, item_id: str) -> None:
        with self._lock:
            self._db.execute("DELETE FROM downloads WHERE id=?", (item_id,))
            self._db.commit()

    def load_all(self) -> list[DownloadItem]:
        with self._lock:
            rows = self._db.execute(
                "SELECT data FROM downloads ORDER BY created_at DESC"
            ).fetchall()
        items = []
        for (data,) in rows:
            try:
                parsed = json.loads(data)
                item = DownloadItem.from_dict(parsed)
                if parsed.get("password_enc"):
                    item.password = unprotect(str(parsed["password_enc"]))
            except Exception:
                continue
            if item.status == Status.DOWNLOADING:
                item.status = Status.PAUSED  # was interrupted by app exit
            items.append(item)
        return items

    def clear_completed(self) -> None:
        for item in self.load_all():
            if item.status in (Status.COMPLETED, Status.CANCELLED):
                self.delete(item.id)

    # ---- settings ----
    def get_settings(self) -> dict:
        settings = dict(DEFAULT_SETTINGS)
        with self._lock:
            rows = self._db.execute("SELECT key, value FROM settings").fetchall()
        for key, value in rows:
            try:
                settings[key] = json.loads(value)
            except Exception:
                settings[key] = value
        tok = str(settings.get("browser_api_token", ""))
        if tok.startswith(("dpapi:", "kf1:", "aesgcm1:")):
            settings["browser_api_token"] = unprotect(tok)
        elif tok:
            settings["browser_api_token"] = ""  # legacy plaintext: rotate
        return settings

    def save_settings(self, settings: dict) -> None:
        with self._lock:
            for key, value in settings.items():
                if key == "browser_api_token" and value:
                    value = protect(str(value))
                self._db.execute(
                    "INSERT OR REPLACE INTO settings VALUES (?,?)",
                    (key, json.dumps(value)),
                )
            self._db.commit()
