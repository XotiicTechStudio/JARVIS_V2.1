"""Ring gauge: a thin circular meter with the percentage inside and a caption below.
Same contract as Meter: None means the sensor gave no reading (shown as "n/a", empty ring)."""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QWidget

from jarvis.ui import theme
from jarvis.ui.widgets.meter import UNAVAILABLE, level_state

COLORS = {"ok": theme.ACCENT, "warn": theme.WARN, "bad": theme.DANGER}


class RingGauge(QWidget):
    def __init__(self, name: str, parent: QWidget | None = None, *,
                 warn: float = 80.0, bad: float = 92.0, diameter: int = 64) -> None:
        super().__init__(parent)
        self.name = name
        self.warn, self.bad = warn, bad
        self.diameter = diameter
        self.percent: float | None = None
        self._text = UNAVAILABLE
        self.setToolTip(name)

    def sizeHint(self) -> QSize:
        return QSize(self.diameter + 40, self.diameter + 40)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def set_value(self, percent: float | None, text: str | None = None) -> None:
        self.percent = None if percent is None else max(0.0, min(100.0, percent))
        if percent is None:
            self._text = text or UNAVAILABLE
        else:
            self._text = text if text is not None else f"{self.percent:.0f}%"
        self.setToolTip(f"{self.name}: {self._text}")
        self.update()

    @property
    def text(self) -> str:
        return self._text

    def paintEvent(self, event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        d = self.diameter
        x = (self.width() - d) / 2
        rect = QRectF(x + 3, 3, d - 6, d - 6)
        track = QPen(QColor(theme.BORDER_STRONG), 4)
        track.setCapStyle(Qt.PenCapStyle.FlatCap)
        p.setPen(track)
        p.drawEllipse(rect)
        if self.percent is not None:
            pen = QPen(QColor(COLORS[level_state(self.percent, self.warn, self.bad)]), 4)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawArc(rect, 90 * 16, -round(self.percent / 100 * 360 * 16))
        f = QFont(theme.heading_family())
        f.setPixelSize(round(d * 0.24))
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(QColor(theme.TEXT if self.percent is not None else theme.MUTED))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter,
                   "n/a" if self.percent is None else f"{self.percent:.0f}%")
        f.setPixelSize(12)
        f.setWeight(QFont.Weight.Normal)
        p.setFont(f)
        p.setPen(QColor(theme.TEXT_2))
        p.drawText(QRectF(0, d + 4, self.width(), 16), Qt.AlignmentFlag.AlignCenter, self.name)
        p.setPen(QColor(theme.MUTED))
        f.setPixelSize(11)
        p.setFont(f)
        detail = "" if self._text.endswith("%") and "·" not in self._text else self._text
        p.drawText(QRectF(0, d + 20, self.width(), 16), Qt.AlignmentFlag.AlignCenter, detail)
        p.end()
