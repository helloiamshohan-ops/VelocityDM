"""QML frontend loads and backend bindings work (offscreen)."""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

from velocitydm.qml_app import Backend
from velocitydm.store import Store


def main() -> None:
    app = QGuiApplication([])
    backend = Backend(Store(Path(tempfile.mkdtemp()) / "t.db"))
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("backend", backend)
    qml = Path(__file__).resolve().parent.parent / "velocitydm" / "qml" / "Main.qml"
    engine.load(QUrl.fromLocalFile(str(qml)))
    assert engine.rootObjects(), "QML failed to load"
    backend.setPage("About")
    assert backend.page == "About"
    backend.toggleTheme()
    print("QML UI test OK")


if __name__ == "__main__":
    main()
