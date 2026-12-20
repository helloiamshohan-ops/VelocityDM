"""Offscreen GUI smoke test: launch window, run a real download, screenshot."""
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_engine import serve, DATA  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from velocitydm.app import MainWindow  # noqa: E402
from velocitydm.models import DownloadItem, Status  # noqa: E402
from velocitydm.store import Store  # noqa: E402


def main():
    srv, port = serve()
    tmp = Path(tempfile.mkdtemp())
    app = QApplication([])
    store = Store(tmp / "gui.db")
    settings = store.get_settings()
    settings["download_dir"] = str(tmp / "downloads")
    settings["clipboard_monitor"] = False
    store.save_settings(settings)
    win = MainWindow(store)
    win.show()
    item = DownloadItem(url=f"http://127.0.0.1:{port}/movie.mkv",
                        save_dir=str(tmp / "downloads"), connections=4)
    win._register(item, start=True)
    deadline = time.time() + 60
    while time.time() < deadline and item.status not in (Status.COMPLETED, Status.FAILED):
        app.processEvents()
        time.sleep(0.05)
    app.processEvents()
    assert item.status == Status.COMPLETED, (item.status, item.error)
    assert (tmp / "downloads" / "movie.mkv").read_bytes() == DATA
    assert win.table.rowCount() == 1
    assert item.category == "Video"
    shot = Path(__file__).resolve().parent.parent / "assets" / "screenshot.png"
    win.grab().save(str(shot))
    print(f"GUI test OK, screenshot: {shot} ({shot.stat().st_size} bytes)")
    win.close()
    srv.shutdown()


if __name__ == "__main__":
    main()
