"""Qt Quick/QML frontend (premium UI) over the same Python backend.

Run with:  python run.py --qml
The widget UI remains available as the default/fallback.
"""
from __future__ import annotations

import sys
import threading
from pathlib import Path

from PySide6.QtCore import QObject, Property, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

from .engine import DownloadEngine
from .models import DownloadItem, Status
from .store import Store
from .util import fmt_bytes, fmt_eta, fmt_speed


class Backend(QObject):
    changed = Signal()

    def __init__(self, store: Store):
        super().__init__()
        self.store = store
        self.settings = store.get_settings()
        self._page = "Overview"
        self._search = ""
        self._dark = self.settings.get("theme", "dark") == "dark"
        self.engine = DownloadEngine(
            self.settings,
            on_update=lambda item: self.store.save(item),
        )
        for item in store.load_all():
            self.engine.items[item.id] = item
            self.engine._controls[item.id] = threading.Event()
            if item.status == Status.DOWNLOADING:
                item.status = Status.PAUSED
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.changed.emit)
        self._timer.start(700)

    # --- properties consumed by QML ---
    @Property(str, notify=changed)
    def page(self) -> str:
        return self._page

    @Property(bool, notify=changed)
    def dark(self) -> bool:
        return self._dark

    def _items(self) -> list[DownloadItem]:
        items = sorted(self.engine.items.values(), key=lambda i: -i.created_at)
        p = self._page
        filters = {
            "Active Downloads": (Status.DOWNLOADING,),
            "Queued Downloads": (Status.QUEUED, Status.SCHEDULED),
            "Paused Downloads": (Status.PAUSED,),
            "Completed Downloads": (Status.COMPLETED,),
            "Failed Downloads": (Status.FAILED, Status.CANCELLED),
            "Scheduler": (Status.SCHEDULED,),
        }
        if p in filters:
            items = [i for i in items if i.status in filters[p]]
        elif p == "Media Downloads":
            items = [i for i in items if i.category in ("Video", "Music")]
        elif p == "Categories":
            items = sorted(items, key=lambda i: (i.category, -i.created_at))
        if self._search:
            q = self._search.lower()
            items = [i for i in items if q in i.filename.lower() or q in i.url.lower()]
        return items

    @Property("QVariantList", notify=changed)
    def downloads(self) -> list:
        return [{
            "id": i.id,
            "filename": i.filename,
            "status": i.status.value,
            "progress": i.progress,
            "detail": (f"{fmt_bytes(i.downloaded)} / {fmt_bytes(i.total_size)} · "
                       f"{fmt_speed(i.speed)} · ETA {fmt_eta(i.eta_seconds)} · "
                       f"{i.category} · {len(i.segments)} segments"),
        } for i in self._items()]

    @Property(str, notify=changed)
    def speedText(self) -> str:
        return fmt_speed(sum(i.speed for i in self.engine.items.values()
                             if i.status == Status.DOWNLOADING))

    @Property(str, notify=changed)
    def activeCount(self) -> str:
        return str(sum(1 for i in self.engine.items.values()
                       if i.status == Status.DOWNLOADING))

    @Property(str, notify=changed)
    def queuedCount(self) -> str:
        return str(sum(1 for i in self.engine.items.values()
                       if i.status in (Status.QUEUED, Status.SCHEDULED)))

    @Property(str, notify=changed)
    def completedCount(self) -> str:
        return str(sum(1 for i in self.engine.items.values()
                       if i.status == Status.COMPLETED))

    @Property(str, notify=changed)
    def totalText(self) -> str:
        return fmt_bytes(sum(i.downloaded for i in self.engine.items.values()))

    # --- slots called from QML ---
    @Slot(str)
    def setSearch(self, text: str) -> None:
        self._search = text
        self.changed.emit()

    @Slot(int)
    def setSpeedLimit(self, kbps: int) -> None:
        self.settings["global_speed_limit_kbps"] = max(0, kbps)
        self.store.save_settings(self.settings)
        self.engine.settings = self.settings
        self.engine.limiter.rate = kbps * 1024 if kbps > 0 else 0
        self.changed.emit()

    @Property(int, notify=changed)
    def speedLimitKbps(self) -> int:
        return int(self.settings.get("global_speed_limit_kbps", 0))

    @Slot(str)
    def setPage(self, page: str) -> None:
        self._page = page
        self.changed.emit()

    @Slot()
    def toggleTheme(self) -> None:
        self._dark = not self._dark
        self.settings["theme"] = "dark" if self._dark else "light"
        self.store.save_settings(self.settings)
        self.changed.emit()

    @Slot(str)
    def addUrl(self, url: str) -> None:
        url = url.strip()
        if not url.startswith(("http://", "https://", "ftp://")):
            return
        item = DownloadItem(
            url=url, save_dir=self.settings["download_dir"],
            connections=int(self.settings.get("connections_per_download", 8)))
        self.store.save(item)
        self.engine.add(item, start=True)
        self.changed.emit()

    @Slot(str)
    def pause(self, item_id: str) -> None:
        self.engine.pause(item_id)
        self.changed.emit()

    @Slot(str)
    def resume(self, item_id: str) -> None:
        self.engine.resume(item_id)
        self.changed.emit()

    @Slot(str)
    def cancel(self, item_id: str) -> None:
        self.engine.cancel(item_id)
        self.changed.emit()


def main() -> int:
    app = QGuiApplication(sys.argv)
    app.setApplicationName("VelocityDM")
    store = Store(Path.home() / ".velocitydm" / "velocitydm.db")
    backend = Backend(store)
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("backend", backend)
    qml = Path(__file__).resolve().parent / "qml" / "Main.qml"
    engine.load(QUrl.fromLocalFile(str(qml)))
    if not engine.rootObjects():
        return 1
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
