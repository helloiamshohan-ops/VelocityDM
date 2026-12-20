"""Add-download, properties, and settings dialogs."""
from __future__ import annotations

import time
from datetime import datetime

from PySide6.QtCore import QDateTime
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDateTimeEdit, QDialog, QDialogButtonBox, QFileDialog,
    QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox,
    QTabWidget, QVBoxLayout, QWidget,
)

from .models import CATEGORIES, DownloadItem, categorize, filename_from_url
from .util import fmt_bytes, fmt_eta, fmt_speed


class AddDownloadDialog(QDialog):
    def __init__(self, settings: dict, url: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add New Download")
        self.setMinimumWidth(560)
        self.settings = settings
        form = QFormLayout(self)
        self.url = QLineEdit(url)
        self.url.setPlaceholderText("https://example.com/file.zip")
        self.filename = QLineEdit(filename_from_url(url) if url else "")
        self.url.textChanged.connect(
            lambda t: self.filename.setText(filename_from_url(t)) if t else None)
        dir_row = QHBoxLayout()
        self.save_dir = QLineEdit(settings["download_dir"])
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        dir_row.addWidget(self.save_dir)
        dir_row.addWidget(browse)
        self.category = QComboBox()
        self.category.addItems([c for c in CATEGORIES if c not in ("All Downloads", "Completed", "Unfinished")])
        self.filename.textChanged.connect(
            lambda t: self.category.setCurrentText(categorize(t)))
        self.connections = QSpinBox()
        self.connections.setRange(1, 32)
        self.connections.setValue(int(settings.get("connections_per_download", 8)))
        self.referer = QLineEdit()
        self.username = QLineEdit()
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.schedule = QCheckBox("Schedule for later")
        self.when = QDateTimeEdit(QDateTime.currentDateTime().addSecs(3600))
        self.when.setCalendarPopup(True)
        self.when.setEnabled(False)
        self.schedule.toggled.connect(self.when.setEnabled)
        self.start_now = QCheckBox("Start immediately")
        self.start_now.setChecked(True)
        form.addRow("URL:", self.url)
        form.addRow("File name:", self.filename)
        form.addRow("Save to:", dir_row)
        form.addRow("Category:", self.category)
        form.addRow("Connections:", self.connections)
        form.addRow("Referer (optional):", self.referer)
        form.addRow("Username (optional):", self.username)
        form.addRow("Password (optional):", self.password)
        form.addRow(self.schedule, self.when)
        form.addRow("", self.start_now)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Choose download folder", self.save_dir.text())
        if d:
            self.save_dir.setText(d)

    def make_item(self) -> DownloadItem:
        scheduled = 0.0
        if self.schedule.isChecked():
            scheduled = self.when.dateTime().toSecsSinceEpoch()
        return DownloadItem(
            url=self.url.text().strip(),
            save_dir=self.save_dir.text().strip(),
            filename=self.filename.text().strip(),
            category=self.category.currentText(),
            connections=self.connections.value(),
            referer=self.referer.text().strip(),
            username=self.username.text().strip(),
            password=self.password.text(),
            scheduled_at=scheduled,
        )


class PropertiesDialog(QDialog):
    def __init__(self, item: DownloadItem, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Download Properties")
        self.setMinimumWidth(520)
        form = QFormLayout(self)
        rows = [
            ("File name", item.filename),
            ("URL", item.url),
            ("Save to", str(item.save_path)),
            ("Category", item.category),
            ("Status", item.status.value),
            ("Size", fmt_bytes(item.total_size)),
            ("Downloaded", f"{fmt_bytes(item.downloaded)} ({item.progress:.1f}%)"),
            ("Speed", fmt_speed(item.speed)),
            ("Time remaining", fmt_eta(item.eta_seconds)),
            ("Connections", str(item.connections)),
            ("Segments", str(len(item.segments))),
            ("Resumable", "Yes" if item.resumable else "No / unknown"),
            ("Retries", str(item.retries)),
            ("Added", datetime.fromtimestamp(item.created_at).strftime("%Y-%m-%d %H:%M:%S")),
            ("Completed", datetime.fromtimestamp(item.completed_at).strftime("%Y-%m-%d %H:%M:%S")
             if item.completed_at else "—"),
            ("Error", item.error or "—"),
        ]
        for label, value in rows:
            w = QLabel(value)
            w.setWordWrap(True)
            w.setTextInteractionFlags(w.textInteractionFlags() | 0x2)  # selectable
            form.addRow(label + ":", w)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        form.addRow(buttons)


class SettingsDialog(QDialog):
    def __init__(self, settings: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setMinimumWidth(560)
        self.settings = dict(settings)
        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        layout.addWidget(tabs)

        # General
        general = QWidget()
        g = QFormLayout(general)
        dir_row = QHBoxLayout()
        self.download_dir = QLineEdit(settings["download_dir"])
        browse = QPushButton("Browse…")
        browse.clicked.connect(lambda: self._browse(self.download_dir))
        dir_row.addWidget(self.download_dir)
        dir_row.addWidget(browse)
        self.theme = QComboBox()
        self.theme.addItems(["dark", "light"])
        self.theme.setCurrentText(settings.get("theme", "dark"))
        self.clipboard = QCheckBox("Monitor clipboard for downloadable URLs")
        self.clipboard.setChecked(bool(settings.get("clipboard_monitor", True)))
        self.notifications = QCheckBox("Notify when downloads complete or fail")
        self.notifications.setChecked(bool(settings.get("notifications", True)))
        g.addRow("Default download folder:", dir_row)
        g.addRow("Theme:", self.theme)
        g.addRow(self.clipboard)
        g.addRow(self.notifications)
        tabs.addTab(general, "General")

        # Connection
        conn = QWidget()
        c = QFormLayout(conn)
        self.connections = QSpinBox(); self.connections.setRange(1, 32)
        self.connections.setValue(int(settings.get("connections_per_download", 8)))
        self.max_concurrent = QSpinBox(); self.max_concurrent.setRange(1, 16)
        self.max_concurrent.setValue(int(settings.get("max_concurrent", 3)))
        self.speed_limit = QSpinBox(); self.speed_limit.setRange(0, 1_000_000)
        self.speed_limit.setSuffix(" KB/s (0 = unlimited)")
        self.speed_limit.setValue(int(settings.get("speed_limit_kbps", 0)))
        self.max_retries = QSpinBox(); self.max_retries.setRange(0, 50)
        self.max_retries.setValue(int(settings.get("max_retries", 5)))
        self.retry_delay = QSpinBox(); self.retry_delay.setRange(1, 300)
        self.retry_delay.setSuffix(" s")
        self.retry_delay.setValue(int(settings.get("retry_delay_seconds", 5)))
        self.proxy = QLineEdit(settings.get("proxy", ""))
        self.proxy.setPlaceholderText("http://127.0.0.1:8080 (optional)")
        self.user_agent = QLineEdit(settings.get("user_agent", ""))
        c.addRow("Connections per download:", self.connections)
        c.addRow("Max simultaneous downloads:", self.max_concurrent)
        c.addRow("Speed limit:", self.speed_limit)
        c.addRow("Max retries:", self.max_retries)
        c.addRow("Retry delay:", self.retry_delay)
        c.addRow("Proxy:", self.proxy)
        c.addRow("User-Agent:", self.user_agent)
        tabs.addTab(conn, "Connection")

        # Browser / scheduler
        other = QWidget()
        o = QFormLayout(other)
        self.browser_api = QCheckBox("Accept downloads from the browser extension (local API)")
        self.browser_api.setChecked(bool(settings.get("browser_api_enabled", True)))
        self.browser_port = QSpinBox(); self.browser_port.setRange(1024, 65535)
        self.browser_port.setValue(int(settings.get("browser_api_port", 17999)))
        self.video_format = QLineEdit(settings.get("video_format", "best"))
        self.browser_token = QLineEdit(settings.get("browser_api_token", ""))
        self.browser_token.setPlaceholderText("Optional shared secret (match extension options)")
        self.shutdown_after = QCheckBox("Ask to shut down / sleep when all downloads finish")
        self.shutdown_after.setChecked(bool(settings.get("shutdown_after_downloads", False)))
        o.addRow(self.browser_api)
        o.addRow("Browser API port:", self.browser_port)
        o.addRow("Browser API token:", self.browser_token)
        o.addRow(self.shutdown_after)
        o.addRow("Video format (yt-dlp):", self.video_format)
        o.addRow(QLabel("Load the bundled browser-extension folder as an unpacked\n"
                        "extension in Chrome/Edge to intercept downloads."))
        tabs.addTab(other, "Browser && Video")

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _browse(self, field: QLineEdit):
        d = QFileDialog.getExistingDirectory(self, "Choose folder", field.text())
        if d:
            field.setText(d)

    def result_settings(self) -> dict:
        s = dict(self.settings)
        s.update({
            "download_dir": self.download_dir.text().strip(),
            "theme": self.theme.currentText(),
            "clipboard_monitor": self.clipboard.isChecked(),
            "notifications": self.notifications.isChecked(),
            "connections_per_download": self.connections.value(),
            "max_concurrent": self.max_concurrent.value(),
            "speed_limit_kbps": self.speed_limit.value(),
            "max_retries": self.max_retries.value(),
            "retry_delay_seconds": self.retry_delay.value(),
            "proxy": self.proxy.text().strip(),
            "user_agent": self.user_agent.text().strip(),
            "browser_api_enabled": self.browser_api.isChecked(),
            "browser_api_port": self.browser_port.value(),
            "browser_api_token": self.browser_token.text().strip(),
            "shutdown_after_downloads": self.shutdown_after.isChecked(),
            "video_format": self.video_format.text().strip() or "best",
        })
        return s
