"""Window background: solid dark surface with a faint top light (painted once per resize)."""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import (
    QColor,
    QPainter,
    QPaintEvent,
    QPixmap,
    QRadialGradient,
    QResizeEvent,
)
from PySide6.QtWidgets import QWidget

from jarvis.ui import theme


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
        pm.fill(QColor(theme.BG))
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        light = QRadialGradient(QPointF(w * 0.6, -80), max(w, 600) * 0.7)
        light.setColorAt(0.0, QColor(45, 127, 249, 22))  # faint top light, not a glow
        light.setColorAt(1.0, QColor(10, 13, 19, 0))
        p.fillRect(pm.rect(), light)
        p.end()
        return pm

    def paintEvent(self, event: QPaintEvent) -> None:
        if self._cache is None or self._cache.size() != self.size():
            self._cache = self._render()
        p = QPainter(self)
        p.drawPixmap(0, 0, self._cache)
        p.end()
