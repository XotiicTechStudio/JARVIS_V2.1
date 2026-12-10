"""Building blocks with the Windows app's look: glowing framed panels with bracket corners,
glowing titles, stat tiles, and the live hologram/reactor view."""

from __future__ import annotations

import time
from typing import Any

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPainterPath, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QGraphicsDropShadowEffect,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from jarvis.qtapp import theme
from jarvis.qtapp.holo import Head, Life, draw_head, draw_reactor


def glow(widget: QWidget, radius: float = 18, alpha: int = 190) -> None:
    fx = QGraphicsDropShadowEffect(widget)
    fx.setBlurRadius(radius)
    fx.setOffset(0, 0)
    c = QColor(theme.GLOW)
    c.setAlpha(alpha)
    fx.setColor(c)
    widget.setGraphicsEffect(fx)


def label(text: str = "", kind: str = "", muted: bool = False, wrap: bool = True) -> QLabel:
    lab = QLabel(text)
    lab.setTextFormat(Qt.TextFormat.PlainText)  # text from the engine is never read as HTML
    lab.setWordWrap(wrap)
    if kind:
        lab.setProperty("h", kind)
    if muted:
        lab.setProperty("muted", True)
    if kind == "title":
        glow(lab, 22, 230)
    return lab


def paint_frame(p: QPainter, r: QRectF, radius: float = 12.0) -> None:
    """A glowing red frame with a dark red fill and bright bracket corners."""
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(r, radius, radius)
    from PySide6.QtGui import QLinearGradient

    fill = QLinearGradient(r.topLeft(), r.bottomLeft())
    fill.setColorAt(0, theme.PANEL_TOP)
    fill.setColorAt(1, theme.PANEL_BOTTOM)
    p.fillPath(path, fill)
    for w, a in ((9, 22), (6, 40), (3.5, 70)):  # outer glow, then the bright line
        c = QColor(theme.GLOW)
        c.setAlpha(a)
        p.strokePath(path, QPen(c, w))
    p.strokePath(path, QPen(theme.FRAME, 1.5))
    L, o = 22.0, 4.0  # bracket corners just outside the frame
    pen = QPen(theme.BRACKET, 2)
    p.setPen(pen)
    x0, y0, x1, y1 = r.left() - o, r.top() - o, r.right() + o, r.bottom() + o
    for x, y, dx, dy in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        p.drawLine(int(x), int(y), int(x + dx * L), int(y))
        p.drawLine(int(x), int(y), int(x), int(y + dy * L))


class Panel(QWidget):
    """A framed HUD panel with an optional title; add content to `.body`."""

    def __init__(self, title: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 16)
        lay.setSpacing(8)
        if title:
            lay.addWidget(label(title.upper(), "panel"))
        self.body = lay

    def paintEvent(self, e: QPaintEvent) -> None:  # noqa: N802 (Qt name)
        p = QPainter(self)
        paint_frame(p, QRectF(self.rect()).adjusted(6, 6, -6, -6))
        p.end()


class Stat(Panel):
    """A small stat tile: caption, big value, note."""

    def __init__(self, caption: str, value: str = "–", note: str = "") -> None:
        super().__init__()
        self.cap = label(caption.upper(), muted=True)
        self.value = label(value, "stat")
        self.note = label(note, muted=True)
        for w in (self.cap, self.value, self.note):
            self.body.addWidget(w)

    def set(self, value: str, note: str | None = None) -> None:
        self.value.setText(value)
        if note is not None:
            self.note.setText(note)


class HoloView(QWidget):
    """His reactor or his hologram head, alive: driven by voice level and state events.
    Clicking it asks him to listen (talk without saying his name)."""

    clicked = Signal()

    def __init__(self, mode: str = "face", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.mode = mode
        self.life = Life()
        self.head = Head()
        self.photo: Any = None  # PhotoFace: his picture hologram, when the user made one
        self._last = time.monotonic()
        self.setMinimumSize(160, 160)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Click to talk")
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)  # ~30 fps

    def set_mode(self, mode: str) -> None:
        self.mode = "reactor" if mode == "reactor" else "face"
        self.update()

    def _tick(self) -> None:
        now = time.monotonic()
        self._dt = min(0.1, now - self._last)
        self._last = now
        self.life.tick(self._dt)
        if self.isVisible():
            self.update()

    def paintEvent(self, e: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        size = min(self.width(), self.height())
        cx, cy = self.width() / 2, self.height() / 2
        if self.mode == "reactor":
            draw_reactor(p, cx, cy, size, self.life)
        else:
            dt = getattr(self, "_dt", 0.03)
            if self.photo is not None:
                self.photo.draw(p, cx, cy, size, self.life, dt)
            else:
                draw_head(p, cx, cy, size, self.life, self.head, dt)
        p.end()

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
