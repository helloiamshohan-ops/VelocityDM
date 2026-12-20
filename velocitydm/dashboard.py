"""Dashboard widgets: stat cards + live speed chart."""
from __future__ import annotations

from collections import deque

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from .util import fmt_speed


class StatCard(QFrame):
    def __init__(self, title: str, accent: str = "#2f6fed"):
        super().__init__()
        self.setObjectName("statCard")
        self.setStyleSheet(
            f"#statCard {{ border: 1px solid rgba(128,140,165,0.35); "
            f"border-left: 4px solid {accent}; border-radius: 10px; }}")
        layout = QVBoxLayout(self)
        self.title = QLabel(title.upper())
        self.title.setStyleSheet("font-size: 11px; letter-spacing: 1px; opacity: 0.7;")
        self.value = QLabel("—")
        self.value.setStyleSheet("font-size: 24px; font-weight: 700;")
        self.sub = QLabel("")
        self.sub.setStyleSheet("font-size: 12px; opacity: 0.75;")
        layout.addWidget(self.title)
        layout.addWidget(self.value)
        layout.addWidget(self.sub)

    def set(self, value: str, sub: str = "") -> None:
        self.value.setText(value)
        self.sub.setText(sub)


class SpeedChart(QWidget):
    """Rolling network-activity chart (last ~60 samples)."""

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(140)
        self.samples: deque[float] = deque([0.0] * 60, maxlen=60)

    def push(self, bps: float) -> None:
        self.samples.append(bps)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        peak = max(self.samples) or 1.0
        # grid
        p.setPen(QPen(QColor(128, 140, 165, 60), 1))
        for i in range(1, 4):
            y = h * i / 4
            p.drawLine(0, int(y), w, int(y))
        pts = [QPointF(w * i / (len(self.samples) - 1),
                       h - 8 - (h - 24) * (v / peak))
               for i, v in enumerate(self.samples)]
        # filled area
        area = QPolygonF([QPointF(0, h)] + pts + [QPointF(w, h)])
        p.setBrush(QColor(47, 111, 237, 60))
        p.setPen(Qt.NoPen)
        p.drawPolygon(area)
        p.setPen(QPen(QColor("#2f6fed"), 2))
        p.drawPolyline(QPolygonF(pts))
        p.setPen(QPen(QColor(160, 170, 190), 1))
        p.drawText(8, 16, f"Peak {fmt_speed(peak)}")
        p.end()
