"""VelocityDM main window."""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal, QObject
from PySide6.QtGui import QAction, QClipboard
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QGridLayout, QHBoxLayout, QHeaderView,
    QInputDialog, QLabel, QLineEdit, QListWidget, QMainWindow, QMenu,
    QMessageBox, QProgressBar, QSplitter, QStackedWidget, QStatusBar,
    QSystemTrayIcon, QTableWidget, QTableWidgetItem, QToolBar, QVBoxLayout,
    QWidget,
)
from PySide6.QtGui import QPixmap
from PySide6.QtCore import QSize

from . import __version__
from .dashboard import SpeedChart, StatCard

from .browser_api import BrowserAPI
from .dialogs import AddDownloadDialog, PropertiesDialog, SettingsDialog
from .engine import DownloadEngine
from .models import CATEGORIES, DownloadItem, Status, categorize
from .store import Store
from .themes import DARK, LIGHT
from .util import fmt_bytes, fmt_eta, fmt_speed
from .video import download_video, ytdlp_available

URL_RE = re.compile(r"https?://[^\s\"'<>]+", re.I)
DOWNLOADABLE = re.compile(
    r"\.(zip|rar|7z|tar|gz|iso|exe|msi|apk|pdf|mp4|mkv|mp3|flac|dmg|deb|epub)(\?|#|$)", re.I)
COLUMNS = ["File Name", "Size", "Status", "Progress", "Speed", "ETA", "Category", "Added"]


class Bridge(QObject):
    """Marshals engine callbacks (worker threads) onto the GUI thread."""
    updated = Signal(object)
    event = Signal(str, object)
    browser_download = Signal(dict)


class MainWindow(QMainWindow):
    def __init__(self, store: Store):
        super().__init__()
        self.setWindowTitle("Velocity Download Manager")
        _icon = Path(__file__).resolve().parent.parent / "assets" / "icon.png"
        if _icon.exists():
            from PySide6.QtGui import QIcon
            self.setWindowIcon(QIcon(str(_icon)))
        self.resize(1180, 680)
        self.store = store
        self.settings = store.get_settings()
        self.bridge = Bridge()
        self.bridge.updated.connect(self._on_item_updated)
        self.bridge.event.connect(self._on_event)
        self.bridge.browser_download.connect(self._on_browser_download)
        self.engine = DownloadEngine(
            self.settings,
            on_update=lambda item: self.bridge.updated.emit(item),
            on_event=lambda e, i: self.bridge.event.emit(e, i),
        )
        for item in store.load_all():
            self.engine.items[item.id] = item
            self.engine._controls[item.id] = __import__("threading").Event()
            if item.status == Status.QUEUED:
                item.status = Status.PAUSED
        self._build_ui()
        self._apply_theme()
        self._refresh_table()
        self._setup_tray()
        self._health_timer = QTimer(self)
        self._health_timer.timeout.connect(self._health_check)
        self._health_timer.start(30000)
        self._setup_clipboard()
        self._setup_browser_api()
        self._tick = QTimer(self)
        self._tick.timeout.connect(self._refresh_table)
        self._tick.start(700)

    # ---------------- UI ----------------
    def _build_ui(self) -> None:
        toolbar = QToolBar("Main")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)
        actions = [
            ("＋ Add URL", self.add_url),
            ("▶ Resume", lambda: self._act("resume")),
            ("⏸ Pause", lambda: self._act("pause")),
            ("✖ Cancel", lambda: self._act("cancel")),
            ("↻ Restart", lambda: self._act("restart")),
            ("🗑 Delete", lambda: self._act("delete")),
            ("🎬 Video", self.add_video),
            ("📋 Batch", self.add_batch),
            ("🧹 Clear Done", self.clear_completed),
            ("⚙ Settings", self.open_settings),
            ("⤓ Import", self.import_list),
            ("⤒ Export", self.export_list),
            ("ℹ About", lambda: self._show_page("About")),
        ]
        for label, slot in actions:
            act = QAction(label, self)
            act.triggered.connect(slot)
            toolbar.addAction(act)
        toolbar.addSeparator()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search downloads…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _: self._refresh_table())
        toolbar.addWidget(self.search)

        splitter = QSplitter(Qt.Horizontal)
        self.sidebar = QListWidget()
        self.nav_items = (["Dashboard", "All Downloads", "Active", "Queues",
                           "Scheduler", "— Categories —"]
                          + [c for c in CATEGORIES if c not in ("All Downloads", "Completed", "Unfinished")]
                          + ["Completed", "History", "Video", "Browser Integration",
                             "Settings", "About"])
        self.sidebar.addItems(self.nav_items)
        self.sidebar.setCurrentRow(1)
        self.sidebar.setMaximumWidth(230)
        self.sidebar.currentTextChanged.connect(self._on_nav)
        splitter.addWidget(self.sidebar)

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for i in range(1, len(COLUMNS)):
            header.setSectionResizeMode(i, QHeaderView.ResizeToContents)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._context_menu)
        self.table.doubleClicked.connect(lambda _: self._properties())
        self.pages = QStackedWidget()
        self.pages.addWidget(self._dashboard_page())
        self.pages.addWidget(self.table)
        self.pages.addWidget(self._about_page())
        self.pages.setCurrentIndex(1)
        splitter.addWidget(self.pages)
        splitter.setStretchFactor(1, 1)
        self.setCentralWidget(splitter)
        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage("Ready")

    def _apply_theme(self) -> None:
        self.setStyleSheet(DARK if self.settings.get("theme") == "dark" else LIGHT)

    def _setup_tray(self) -> None:
        self.tray = None
        self._quitting = False
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(self)
            _icon = (Path(__file__).resolve().parent.parent
                     / "assets" / "icon.png")
            if _icon.exists():
                from PySide6.QtGui import QIcon
                self.tray.setIcon(QIcon(str(_icon)))
            elif not self.windowIcon().isNull():
                self.tray.setIcon(self.windowIcon())
            self.tray.setToolTip("Velocity Download Manager")
            menu = QMenu()
            menu.addAction("Open VelocityDM", self._restore_window)
            menu.addAction("Show Downloads", self._restore_window)
            menu.addAction("Pause All", self._pause_all)
            menu.addAction("Resume All", self._resume_all)
            menu.addAction("Browser Integration Status", self._browser_status)
            menu.addAction("Settings", self._restore_window)
            menu.addAction("Exit VelocityDM", self._exit_app)
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(
                lambda reason: self._restore_window()
                if reason == QSystemTrayIcon.DoubleClick else None)
            self.tray.show()

    def _health_check(self) -> None:
        """Self-repair: restart the localhost bridge if it stopped."""
        if self.settings.get("browser_api_enabled", True) and not self.api:
            self._setup_browser_api()

    def _restore_window(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _pause_all(self) -> None:
        for item in list(self.engine.items.values()):
            self.engine.pause(item.id)

    def _resume_all(self) -> None:
        for item in list(self.engine.items.values()):
            if item.status == Status.PAUSED:
                self.engine.resume(item.id)

    def _browser_status(self) -> None:
        ok = bool(self.api)
        QMessageBox.information(
            self, "Browser Integration",
            "Local bridge: " + ("running" if ok else "not running") +
            "\nNative host registration is handled by the installer.\n"
            "Extension must be installed once per browser.")

    def _exit_app(self) -> None:
        self._quitting = True
        self.close()
        QApplication.quit()

    def _setup_clipboard(self) -> None:
        self._last_clip = ""
        clip: QClipboard = QApplication.clipboard()
        clip.dataChanged.connect(self._on_clipboard)

    def _on_clipboard(self) -> None:
        if not self.settings.get("clipboard_monitor", True):
            return
        text = QApplication.clipboard().text().strip()
        if not text or text == self._last_clip:
            return
        self._last_clip = text
        m = URL_RE.search(text)
        if m and DOWNLOADABLE.search(m.group(0)):
            url = m.group(0)
            if QMessageBox.question(
                    self, "Download detected",
                    f"A downloadable link was copied:\n{url}\n\nDownload it with VelocityDM?"
            ) == QMessageBox.Yes:
                self._add_url(url)

    def _setup_browser_api(self) -> None:
        self.api = None
        if not self.settings.get("browser_api_token"):
            import secrets
            self.settings["browser_api_token"] = secrets.token_urlsafe(24)
            self.store.save_settings(self.settings)
        try:
            token_file = Path.home() / ".velocitydm" / "browser_token"
            token_file.parent.mkdir(parents=True, exist_ok=True)
            token_file.write_text(self.settings["browser_api_token"])
            token_file.chmod(0o600)
        except OSError:
            pass
        if self.settings.get("browser_api_enabled", True):
            self.api = BrowserAPI(int(self.settings.get("browser_api_port", 17999)),
                                  lambda data: self.bridge.browser_download.emit(data),
                                  token=str(self.settings.get("browser_api_token", "")),
                                  status_provider=self._api_status)
            if not self.api.start():
                self.statusBar().showMessage("Browser API port unavailable")

    def _api_status(self) -> dict:
        items = list(self.engine.items.values())
        return {
            "active": sum(1 for i in items if i.status == Status.DOWNLOADING),
            "queued": sum(1 for i in items if i.status in (Status.QUEUED, Status.SCHEDULED)),
            "speed_bps": sum(i.speed for i in items if i.status == Status.DOWNLOADING),
        }

    def _on_browser_download(self, data: dict) -> None:
        rid = str(data.get("request_id", ""))
        if rid:
            seen = getattr(self, "_seen_request_ids", None)
            if seen is None:
                seen = self._seen_request_ids = set()
            if rid in seen:
                return  # idempotent: duplicate browser event, already accepted
            seen.add(rid)
            if len(seen) > 1000:
                seen.clear()
        self._add_url(str(data.get("url", "")), referer=str(data.get("referer", "")),
                      filename=str(data.get("filename", "")), confirm=False,
                      cookies=str(data.get("cookies", "")))
        self.showNormal()
        self.raise_()

    # ---------------- actions ----------------
    def add_url(self) -> None:
        clip = QApplication.clipboard().text().strip()
        prefill = clip if URL_RE.match(clip) else ""
        dlg = AddDownloadDialog(self.settings, url=prefill, parent=self)
        if dlg.exec():
            item = dlg.make_item()
            if not item.url:
                return
            self._register(item, start=dlg.start_now.isChecked())

    def _add_url(self, url: str, referer: str = "", filename: str = "",
                 confirm: bool = True, cookies: str = "") -> None:
        if confirm:
            dlg = AddDownloadDialog(self.settings, url=url, parent=self)
            if not dlg.exec():
                return
            item = dlg.make_item()
            self._register(item, start=dlg.start_now.isChecked())
            return
        item = DownloadItem(url=url, save_dir=self._dir_for(filename or url),
                            filename=filename, referer=referer,
                            connections=int(self.settings.get("connections_per_download", 8)))
        item.cookies = cookies  # opt-in from extension; memory only
        self._register(item, start=True)

    def _dir_for(self, name: str) -> str:
        cat = categorize(name)
        overrides = self.settings.get("category_dirs") or {}
        return overrides.get(cat) or self.settings["download_dir"]

    def _register(self, item: DownloadItem, start: bool) -> None:
        dup = self.engine.find_duplicate(item.url, item.filename)
        if dup is not None and QMessageBox.question(
                self, "Duplicate download",
                f"'{item.filename}' is already in your list ({dup.status.value}).\n"
                "Download it again anyway?") != QMessageBox.Yes:
            return
        self.store.save(item)
        self.engine.add(item, start=start)
        self._refresh_table()

    def add_video(self) -> None:
        if not ytdlp_available():
            QMessageBox.information(
                self, "Video download",
                "yt-dlp is not installed. Install it (pip install yt-dlp) to enable "
                "video downloading from supported sites, where permitted.")
            return
        from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QFormLayout, QDialogButtonBox
        from .video import FORMAT_PRESETS
        dlg = QDialog(self)
        dlg.setWindowTitle("Download Video / Audio")
        dlg.setMinimumWidth(540)
        form = QFormLayout(dlg)
        url_field = QLineEdit()
        url_field.setPlaceholderText("https://… (video or playlist page)")
        fmt_box = QComboBox()
        fmt_box.addItems(list(FORMAT_PRESETS.keys()))
        subs = QCheckBox("Download subtitles (if available)")
        playlist = QCheckBox("Download entire playlist")
        form.addRow("URL:", url_field)
        form.addRow("Format:", fmt_box)
        form.addRow(subs)
        form.addRow(playlist)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        if not dlg.exec() or not url_field.text().strip():
            return
        url = url_field.text().strip()
        preset = fmt_box.currentText()
        self.statusBar().showMessage(f"Downloading media: {url}")
        download_video(
            url, self.settings["download_dir"],
            fmt=FORMAT_PRESETS[preset],
            subtitles=subs.isChecked(), playlist=playlist.isChecked(),
            audio_only=preset.startswith("Audio"),
            on_line=lambda line: self.statusBar().showMessage(line[:140]),
            on_done=lambda success, msg: self.bridge.event.emit(
                "video_done" if success else "video_failed",
                DownloadItem(url=url, save_dir=self.settings["download_dir"])),
        )

    def add_batch(self) -> None:
        text, ok = QInputDialog.getMultiLineText(
            self, "Batch Download", "Paste URLs (one per line):")
        if not ok:
            return
        count = 0
        for line in text.splitlines():
            url = line.strip()
            if url.startswith(("http://", "https://", "ftp://")):
                item = DownloadItem(
                    url=url, save_dir=self._dir_for(url),
                    connections=int(self.settings.get("connections_per_download", 8)))
                self._register(item, start=True)
                count += 1
        self.statusBar().showMessage(f"Added {count} downloads to the queue")

    def clear_completed(self) -> None:
        done = [i for i in list(self.engine.items.values())
                if i.status in (Status.COMPLETED, Status.CANCELLED)]
        for item in done:
            self.engine.remove(item.id)
            self.store.delete(item.id)
        self._refresh_table()
        self.statusBar().showMessage(f"Cleared {len(done)} finished downloads")

    def _selected(self) -> DownloadItem | None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return None
        item_id = self.table.item(rows[0].row(), 0).data(Qt.UserRole)
        return self.engine.items.get(item_id)

    def _act(self, action: str) -> None:
        item = self._selected()
        if not item:
            return
        if action == "pause":
            self.engine.pause(item.id)
        elif action == "resume":
            self.engine.resume(item.id)
        elif action == "cancel":
            self.engine.cancel(item.id)
        elif action == "restart":
            self.engine.restart(item.id)
        elif action == "delete":
            if QMessageBox.question(self, "Delete download",
                                    f"Remove '{item.filename}' from the list?") == QMessageBox.Yes:
                self.engine.remove(item.id)
                self.store.delete(item.id)
        self.store.save(item) if action != "delete" else None
        self._refresh_table()

    def _properties(self) -> None:
        item = self._selected()
        if item:
            PropertiesDialog(item, self).exec()

    def _context_menu(self, pos) -> None:
        item = self._selected()
        if not item:
            return
        menu = QMenu(self)
        menu.addAction("Resume", lambda: self._act("resume"))
        menu.addAction("Pause", lambda: self._act("pause"))
        menu.addAction("Restart", lambda: self._act("restart"))
        menu.addAction("Cancel", lambda: self._act("cancel"))
        menu.addSeparator()
        menu.addAction("Open folder", lambda: self._open_folder(item))
        menu.addAction("Copy URL", lambda: QApplication.clipboard().setText(item.url))
        menu.addAction("Properties", self._properties)
        menu.addSeparator()
        menu.addAction("Delete", lambda: self._act("delete"))
        menu.exec(self.table.viewport().mapToGlobal(pos))

    def _open_folder(self, item: DownloadItem) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(item.save_dir))

    def open_settings(self) -> None:
        dlg = SettingsDialog(self.settings, self)
        if dlg.exec():
            self.settings = dlg.result_settings()
            self.store.save_settings(self.settings)
            self.engine.settings = self.settings
            self.engine.limiter.rate = int(self.settings.get("speed_limit_kbps", 0)) * 1024
            self._apply_theme()
            if self.api:
                self.api.stop()
            self._setup_browser_api()
            self.statusBar().showMessage("Settings saved")

    # ---------------- engine callbacks ----------------
    _last_save: dict[str, float] = {}

    def _on_item_updated(self, item: DownloadItem) -> None:
        now = time.time()
        if now - self._last_save.get(item.id, 0) > 2 or item.status != Status.DOWNLOADING:
            self._last_save[item.id] = now
            self.store.save(item)

    def _on_event(self, event: str, item: DownloadItem) -> None:
        self.store.save(item)
        self._refresh_table()
        if not self.settings.get("notifications", True):
            return
        if event == "completed":
            msg = f"Download completed: {item.filename}"
        elif event == "failed":
            msg = f"Download failed: {item.filename} — {item.error}"
        elif event == "video_done":
            msg = "Video download completed"
        elif event == "video_failed":
            msg = "Video download failed"
        else:
            return
        self.statusBar().showMessage(msg)
        if event in ("completed", "failed") and self.settings.get("shutdown_after_downloads"):
            remaining = [i for i in self.engine.items.values()
                         if i.status in (Status.DOWNLOADING, Status.QUEUED, Status.SCHEDULED)]
            if not remaining:
                action = self.settings.get("shutdown_action", "shutdown")
                if QMessageBox.question(
                        self, "All downloads finished",
                        f"{action.capitalize()} the computer now?") == QMessageBox.Yes:
                    import subprocess as _sp
                    if sys.platform.startswith("win"):
                        _sp.Popen(["shutdown", "/s" if action == "shutdown" else "/h", "/t", "30"])
                    else:
                        _sp.Popen(["systemctl", "poweroff" if action == "shutdown" else "suspend"])
        if self.tray:
            self.tray.showMessage("Velocity Download Manager", msg,
                                  QSystemTrayIcon.Information, 5000)

    # ---------------- table ----------------
    def _visible_items(self) -> list[DownloadItem]:
        cat = self.sidebar.currentItem().text() if self.sidebar.currentItem() else "All Downloads"
        items = sorted(self.engine.items.values(),
                       key=lambda i: (-i.priority, -i.created_at))
        if cat in ("All Downloads", "Dashboard", "History", "Queues"):
            result = items
        elif cat == "Active":
            result = [i for i in items if i.status in
                      (Status.DOWNLOADING, Status.QUEUED, Status.PAUSED)]
        elif cat == "Scheduler":
            result = [i for i in items if i.status == Status.SCHEDULED or i.scheduled_at]
        elif cat == "Completed":
            result = [i for i in items if i.status == Status.COMPLETED]
        elif cat == "Video":
            result = [i for i in items if i.category == "Video"]
        else:
            result = [i for i in items if i.category == cat]
        query = self.search.text().strip().lower() if hasattr(self, "search") else ""
        if query:
            result = [i for i in result if query in i.filename.lower()
                      or query in i.url.lower() or query in i.category.lower()]
        return result

    def _on_nav(self, text: str) -> None:
        if text == "Dashboard":
            self.pages.setCurrentIndex(0)
        elif text == "About":
            self.pages.setCurrentIndex(2)
        elif text == "Settings":
            self.pages.setCurrentIndex(1)
            self.open_settings()
        elif text == "Browser Integration":
            self.pages.setCurrentIndex(1)
            QMessageBox.information(
                self, "Browser Integration",
                "Load the bundled browser-extension folder as an unpacked extension "
                "in Chrome, Edge, Brave, or Firefox.\n\n"
                f"Local API: http://127.0.0.1:{self.settings.get('browser_api_port', 17999)} "
                "(loopback only"
                + (", token protected" if self.settings.get("browser_api_token") else "")
                + ").\nDownloads of common file types are intercepted automatically; "
                "right-click any link for 'Download with VelocityDM'.")
        elif text.startswith("—"):
            return
        else:
            self.pages.setCurrentIndex(1)
        self._refresh_table()

    def _show_page(self, name: str) -> None:
        rows = [self.sidebar.item(i).text() for i in range(self.sidebar.count())]
        if name in rows:
            self.sidebar.setCurrentRow(rows.index(name))

    def _dashboard_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        title = QLabel("Dashboard")
        title.setStyleSheet("font-size: 26px; font-weight: 800;")
        layout.addWidget(title)
        grid = QGridLayout()
        self.card_speed = StatCard("Current speed", "#35c759")
        self.card_active = StatCard("Active", "#2f6fed")
        self.card_queued = StatCard("Queued", "#ff9f0a")
        self.card_done = StatCard("Completed", "#35c759")
        self.card_failed = StatCard("Failed", "#ff453a")
        self.card_total = StatCard("Total downloaded", "#bf5af2")
        for i, card in enumerate([self.card_speed, self.card_active, self.card_queued,
                                  self.card_done, self.card_failed, self.card_total]):
            grid.addWidget(card, i // 3, i % 3)
        layout.addLayout(grid)
        layout.addWidget(QLabel("Network activity"))
        self.chart = SpeedChart()
        layout.addWidget(self.chart)
        layout.addStretch()
        return page

    def _about_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setAlignment(Qt.AlignCenter)
        logo = QLabel()
        logo_path = Path(__file__).resolve().parent.parent / "assets" / "logo.png"
        if logo_path.exists():
            logo.setPixmap(QPixmap(str(logo_path)).scaled(
                140, 140, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        logo.setAlignment(Qt.AlignCenter)
        name = QLabel("Velocity Download Manager")
        name.setStyleSheet("font-size: 30px; font-weight: 800;")
        name.setAlignment(Qt.AlignCenter)
        info = QLabel(
            f"Version {__version__} · Ultimate Edition\n\n"
            "Developed by Shohan Khan\n"
            "helloiamshohan@gmail.com\n\n"
            "A fast, intelligent, independent download manager.\n"
            "Copyright © 2026 Shohan Khan. All rights reserved.")
        info.setAlignment(Qt.AlignCenter)
        info.setStyleSheet("font-size: 15px; line-height: 1.5;")
        for w in (logo, name, info):
            layout.addWidget(w)
        return page

    def import_list(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Import download list", "", "Lists (*.txt *.json);;All files (*)")
        if not path:
            return
        text = Path(path).read_text(errors="ignore")
        urls = URL_RE.findall(text)
        for url in urls:
            item = DownloadItem(url=url, save_dir=self._dir_for(url),
                                connections=int(self.settings.get("connections_per_download", 8)))
            self._register(item, start=True)
        self.statusBar().showMessage(f"Imported {len(urls)} downloads")

    def export_list(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Export download list", "velocitydm-downloads.json", "JSON (*.json)")
        if not path:
            return
        import json as _json
        data = [i.to_dict() for i in self.engine.items.values()]
        Path(path).write_text(_json.dumps(data, indent=2))
        self.statusBar().showMessage(f"Exported {len(data)} downloads")

    def _refresh_table(self) -> None:
        items = self._visible_items()
        self.table.setRowCount(len(items))
        total_speed = 0.0
        for row, item in enumerate(items):
            total_speed += item.speed if item.status == Status.DOWNLOADING else 0
            name = QTableWidgetItem(item.filename)
            name.setData(Qt.UserRole, item.id)
            name.setToolTip(item.url)
            self.table.setItem(row, 0, name)
            self.table.setItem(row, 1, QTableWidgetItem(fmt_bytes(item.total_size)))
            self.table.setItem(row, 2, QTableWidgetItem(item.status.value))
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(int(item.progress))
            bar.setFormat(f"{item.progress:.1f}%")
            self.table.setCellWidget(row, 3, bar)
            self.table.setItem(row, 4, QTableWidgetItem(
                fmt_speed(item.speed) if item.status == Status.DOWNLOADING else "—"))
            self.table.setItem(row, 5, QTableWidgetItem(
                fmt_eta(item.eta_seconds) if item.status == Status.DOWNLOADING else "—"))
            self.table.setItem(row, 6, QTableWidgetItem(item.category))
            self.table.setItem(row, 7, QTableWidgetItem(
                time.strftime("%Y-%m-%d %H:%M", time.localtime(item.created_at))))
        active = sum(1 for i in self.engine.items.values() if i.status == Status.DOWNLOADING)
        self.statusBar().showMessage(
            f"{len(self.engine.items)} downloads · {active} active · {fmt_speed(total_speed)}")
        if hasattr(self, "chart"):
            self.chart.push(total_speed)
            items_all = list(self.engine.items.values())
            self.card_speed.set(fmt_speed(total_speed))
            self.card_active.set(str(active))
            self.card_queued.set(str(sum(1 for i in items_all if i.status in (Status.QUEUED, Status.SCHEDULED))))
            self.card_done.set(str(sum(1 for i in items_all if i.status == Status.COMPLETED)))
            self.card_failed.set(str(sum(1 for i in items_all if i.status == Status.FAILED)))
            self.card_total.set(fmt_bytes(sum(i.downloaded for i in items_all)))

    def closeEvent(self, event) -> None:  # noqa: N802
        # Close minimizes to tray; engine + browser bridge keep running.
        if (not getattr(self, "_quitting", False)
                and self.settings.get("minimize_to_tray", True)
                and self.tray is not None):
            event.ignore()
            self.hide()
            self.tray.showMessage(
                "Velocity Download Manager",
                "Running in the system tray. Downloads and browser "
                "integration remain active.",
                QSystemTrayIcon.Information, 3000)
            return
        for item in self.engine.items.values():
            self.store.save(item)
        self.engine.shutdown()
        if self.api:
            self.api.stop()
        super().closeEvent(event)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("VelocityDM")
    app.setQuitOnLastWindowClosed(False)  # tray keeps engine alive
    data_dir = Path.home() / ".velocitydm"
    data_dir.mkdir(parents=True, exist_ok=True)
    from PySide6.QtCore import QLockFile
    lock = QLockFile(str(data_dir / "velocitydm.lock"))
    if not lock.tryLock(100):
        # Another instance owns the engine/bridge; do not start duplicates.
        return 0
    app._instance_lock = lock  # keep alive for process lifetime
    store = Store(data_dir / "velocitydm.db")
    window = MainWindow(store)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
