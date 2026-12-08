"""Window background: deep navy gradient with a faint HUD grid (painted once per resize)."""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import (
    QColor,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
    QRadialGradient,
    QResizeEvent,
)
from PySide6.QtWidgets import QWidget


class Backdrop(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self._cache: QPixmap | None = None

    def resizeEvent(self, event: QResizeEvent) -> None:
        self._cache = None
        super().resizeEvent(event)

    def _render(self) -> QPixmap:
        pm = QPixmap(self.size())
        pm.fill(QColor("#03060c"))
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        glow = QRadialGradient(QPointF(w * 0.55, h * 0.45), max(w, h) * 0.75)
        glow.setColorAt(0.0, QColor(18, 52, 96, 150))
        glow.setColorAt(0.45, QColor(8, 24, 48, 90))
        glow.setColorAt(1.0, QColor(3, 6, 12, 0))
        p.fillRect(pm.rect(), glow)
        p.setPen(QPen(QColor(58, 216, 255, 10), 1))
        step = 48
        for x in range(0, w, step):
            p.drawLine(x, 0, x, h)
        for y in range(0, h, step):
            p.drawLine(0, y, w, y)
        p.end()
        return pm

    def paintEvent(self, event: QPaintEvent) -> None:
        if self._cache is None or self._cache.size() != self.size():
            self._cache = self._render()
        p = QPainter(self)
        p.drawPixmap(0, 0, self._cache)
        p.end()
