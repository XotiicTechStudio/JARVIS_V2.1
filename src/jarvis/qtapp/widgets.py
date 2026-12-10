"""Building blocks with the Windows app's look: glowing framed panels with bracket corners,
glowing titles, stat tiles, and the live hologram/reactor view."""

from __future__ import annotations

import time
from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
)
from PySide6.QtWidgets import (
    QGraphicsDropShadowEffect,
    QHBoxLayout,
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
    c = theme.W("#1E90FF")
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
        glow(lab, 14, 230)
    return lab


GLOW_PAD = 8  # room around a panel for its glow


def _hud_shape(r: QRectF, k: float) -> QPainterPath:
    """The Windows panel outline: top-left and bottom-right corners cut off."""
    path = QPainterPath()
    x0, y0, x1, y1 = r.left(), r.top(), r.right(), r.bottom()
    path.moveTo(x0 + k, y0)
    path.lineTo(x1, y0)
    path.lineTo(x1, y1 - k)
    path.lineTo(x1 - k, y1)
    path.lineTo(x0, y1)
    path.lineTo(x0, y0 + k)
    path.closeSubpath()
    return path


def paint_hud(p: QPainter, r: QRectF, cut: float = 12.0, intensity: float = 1.0,
              glow_on: bool = True) -> None:
    """A port of the Windows HudPanel: translucent glass, a bright thin edge, a lit top edge,
    bright corner brackets and a soft glow around it."""
    from PySide6.QtGui import QLinearGradient

    from jarvis.qtapp.theme import W

    def c(argb: str, a: float | None = None) -> QColor:
        col = W(argb)
        if a is not None:
            col.setAlpha(max(0, min(255, int(a))))
        return col

    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    w, h = r.width(), r.height()
    if w < 4 or h < 4:
        return
    k = min(cut, min(w, h) / 4)
    shape = _hud_shape(r.adjusted(0.5, 0.5, -0.5, -0.5), k)
    if glow_on:  # the DropShadowEffect (blur 28, 0.85) around the panel
        for width, a in ((16, 16), (11, 26), (7, 40), (4, 60)):
            g = c("#1E8CFF", a * intensity)
            p.strokePath(shape, QPen(g, width))
    fill = QLinearGradient(r.topLeft(), r.topLeft() + QPointF(w * 0.3, h))
    fill.setColorAt(0, c("#B4081A38"))
    fill.setColorAt(0.55, c("#C4040B1C"))
    fill.setColorAt(1, c("#D2030816"))
    p.fillPath(shape, fill)
    edge = QLinearGradient(r.topLeft(), r.bottomRight())
    edge.setColorAt(0, c("#4FC3FF", 255 * intensity))
    edge.setColorAt(0.5, c("#1F6FE0", 200 * intensity))
    edge.setColorAt(1, c("#4FC3FF", 255 * intensity))
    p.strokePath(shape, QPen(QBrush(edge), 1.2))
    sheen = QLinearGradient(0, r.top() + 1.5, 0, r.top() + 1.5 + min(40, h / 3))
    sheen.setColorAt(0, c("#304FA8FF"))
    sheen.setColorAt(1, c("#004FA8FF"))
    p.save()
    p.setClipPath(shape)
    p.fillRect(QRectF(r.left() + k, r.top() + 1.5, max(0, w - k - 2), min(40, h / 3)), sheen)
    p.restore()
    top = QLinearGradient(r.left(), 0, r.right(), 0)
    top.setColorAt(0, c("#9FE4FF", 0))
    top.setColorAt(0.25, c("#9FE4FF", 230 * intensity))
    top.setColorAt(0.7, c("#9FE4FF", 0))
    p.setPen(QPen(QBrush(top), 1.4))
    p.drawLine(QPointF(r.left() + k + 4, r.top() + 1.5), QPointF(r.right() - 10, r.top() + 1.5))
    pen = QPen(c("#7FD8FF", 255 * intensity), 2.2)
    pen.setCapStyle(Qt.PenCapStyle.SquareCap)
    pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    L = min(26, w / 6)
    x0, y0, x1, y1 = r.left() + 0.5, r.top() + 0.5, r.right() - 0.5, r.bottom() - 0.5

    def poly(*pts: tuple[float, float]) -> None:
        path = QPainterPath()
        path.moveTo(*pts[0])
        for pt in pts[1:]:
            path.lineTo(*pt)
        p.drawPath(path)

    poly((x0, y0 + k + L), (x0, y0 + k), (x0 + k, y0), (x0 + k + L, y0))
    poly((x1 - L, y1), (x1 - k, y1), (x1, y1 - k), (x1, y1 - k - L))
    poly((x1 - L, y0), (x1, y0), (x1, y0 + L))
    poly((x0, y1 - L), (x0, y1), (x0 + L, y1))


def paint_frame(p: QPainter, r: QRectF, radius: float = 12.0) -> None:
    """Kept for older callers: the Windows HUD panel."""
    paint_hud(p, r, radius)


# Panel titles get the same icon the Windows app shows next to them.
PANEL_ICONS = {
    "waiting for you": "shield", "roster": "people", "agent messages": "chat", "tasks": "tasks",
    "requests": "search", "report": "file", "schedules": "clock", "results": "folder",
    "memories": "books", "notes": "books", "memory map": "brain", "load history": "chart",
    "graphics card": "chip", "disks": "folder", "top processes": "monitor", "version": "download",
    "bot control": "discord", "how he talks": "chat", "setup": "gear", "live feed": "bolt",
    "ai brain": "brain", "assistant: name, personality, voice": "robot", "voice": "mic",
    "pc control": "monitor", "game mode": "game", "chat style": "chat", "appearance": "palette",
    "about": "info", "his face": "face", "linked pcs": "link", "activity": "history",
    "cloud brains (your own account)": "cloud", "conversations": "chat",
}


class Panel(QWidget):
    """A framed HUD panel like the Windows app's: an optional title row (icon, title, and a
    widget on the right), then content in `.body`."""

    def __init__(self, title: str = "", parent: QWidget | None = None, icon: str | None = None,
                 right: QWidget | None = None, cut: float = 12.0,
                 padding: tuple[int, int, int, int] = (18, 14, 18, 14)) -> None:
        super().__init__(parent)
        self.cut, self.intensity = cut, 1.0
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        lay = QVBoxLayout(self)
        g = GLOW_PAD
        lay.setContentsMargins(padding[0] + g, padding[1] + g, padding[2] + g, padding[3] + g)
        lay.setSpacing(8)
        self.head: QHBoxLayout | None = None
        if title or right is not None:
            head = QHBoxLayout()
            head.setSpacing(8)
            icon = icon or PANEL_ICONS.get(title.lower())
            if icon:
                head.addWidget(icon_label(icon, 15))
            if title:
                self.title_label = label(title, "panel", wrap=False)
                head.addWidget(self.title_label)
            head.addStretch(1)
            if right is not None:
                head.addWidget(right)
            lay.addLayout(head)
            lay.addSpacing(2)
            self.head = head
        self.body = lay

    def paintEvent(self, e: QPaintEvent) -> None:  # noqa: N802 (Qt name)
        p = QPainter(self)
        g = GLOW_PAD
        paint_hud(p, QRectF(self.rect()).adjusted(g, g, -g, -g), self.cut, self.intensity)
        p.end()


def icon_label(name: str, size: int = 15, color: QColor | None = None) -> QLabel:
    """An icon in the accent colour with a soft glow (the Windows "Icon" style)."""
    from jarvis.qtapp import icons
    from jarvis.qtapp.theme import W_ACCENT

    lab = QLabel()
    lab.setPixmap(icons.pixmap(name, (color or W_ACCENT).name(), size))
    lab.setFixedSize(size + 2, size + 2)
    glow(lab, 10, 115)
    return lab


class HoloView(QWidget):
    """His reactor or his hologram head, alive: driven by voice level and state events.
    Clicking it asks him to listen (talk without saying his name)."""

    clicked = Signal()

    def __init__(self, mode: str = "face", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.mode = mode
        self.life = Life()
        self.head = Head()
        self.face_view: Any = None  # FaceView: his picture hologram (GPU), when there is one
        self._last = time.monotonic()
        self.setMinimumSize(160, 160)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Click to talk")
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)  # ~30 fps

    def set_mode(self, mode: str) -> None:
        self.mode = "reactor" if mode == "reactor" else "face"
        if self.face_view is not None:
            self.face_view.setVisible(self.mode == "face")
        self.update()

    def set_photo(self, info: dict[str, Any]) -> bool:
        """Shows his picture hologram (same as the Windows app) when the user made one."""
        from jarvis.qtapp.photo import FaceView, PhotoFace

        face = PhotoFace.from_info(info)
        if face is None:
            return False
        if self.face_view is not None:
            self.face_view.deleteLater()
        self.face_view = FaceView(face, self.life, self)
        self.face_view.setGeometry(self.rect())
        self.face_view.setVisible(self.mode == "face")
        return True

    def resizeEvent(self, e: Any) -> None:  # noqa: N802
        if self.face_view is not None:
            self.face_view.setGeometry(self.rect())
        super().resizeEvent(e)

    def _tick(self) -> None:
        now = time.monotonic()
        self._dt = min(0.1, now - self._last)
        self._last = now
        self.life.tick(self._dt)
        fv = self.face_view
        if fv is not None and fv.isVisible():
            fv.live(self._dt)
            fv.update()
        elif self.isVisible():
            self.update()

    def paintEvent(self, e: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        size = min(self.width(), self.height())
        cx, cy = self.width() / 2, self.height() / 2
        if self.mode == "reactor":
            draw_reactor(p, cx, cy, size, self.life)
        else:
            if self.face_view is None or not self.face_view.gl_ok:
                draw_head(p, cx, cy, size, self.life, self.head, getattr(self, "_dt", 0.03))
        p.end()

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()


def empty_state(icon: str, title: str, text: str, when: str = "") -> QWidget:
    """The Windows "honest empty state": a glowing ring with an icon, a title and a line."""
    from jarvis.qtapp import icons
    from jarvis.qtapp.theme import W_ACCENT, q

    w = QWidget()
    w.setMaximumWidth(420)
    lay = QVBoxLayout(w)
    lay.setContentsMargins(10, 18, 10, 18)
    lay.setSpacing(0)
    ring = QLabel()
    ring.setFixedSize(74, 74)
    ring.setAlignment(Qt.AlignmentFlag.AlignCenter)
    ring.setPixmap(icons.pixmap(icon, W_ACCENT.name(), 30))
    ring.setStyleSheet(f"background: {q('#401F6FE0')}; border: 1.5px solid {q('#E02677E8')}; "
                       "border-radius: 37px;")
    glow(ring, 10, 115)
    lay.addWidget(ring, 0, Qt.AlignmentFlag.AlignHCenter)
    t = label(title, "panel", wrap=False)
    t.setStyleSheet("font-size: 16px;")
    t.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lay.addSpacing(12)
    lay.addWidget(t)
    s = label(text, muted=True)
    s.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lay.addSpacing(4)
    lay.addWidget(s)
    if when:  # "Arrives in M6": a small outlined pill, like Windows
        pill = QLabel(when)
        pill.setStyleSheet(f"color: {W_ACCENT.name()}; border: 1px solid {q('#A02677E8')}; "
                           "border-radius: 9px; padding: 1px 10px; font-size: 11px;")
        lay.addSpacing(10)
        lay.addWidget(pill, 0, Qt.AlignmentFlag.AlignHCenter)
    outer = QWidget()
    o = QHBoxLayout(outer)
    o.addStretch(1)
    o.addWidget(w)
    o.addStretch(1)
    return outer


class Stat(Panel):
    """A small stat tile (the Windows Ui.Stat): icon + caps label, a big value, a note."""

    def __init__(self, title: str, value: str = "–", note: str = "", icon: str = "bolt") -> None:
        super().__init__(padding=(14, 10, 14, 10), cut=10)
        head = QHBoxLayout()
        head.setSpacing(6)
        head.addWidget(icon_label(icon, 12))
        cap = label(title.upper(), muted=True, wrap=False)
        cap.setStyleSheet("font-size: 10.5px; font-weight: 600; letter-spacing: 0.5px;")
        head.addWidget(cap)
        head.addStretch(1)
        self.body.addLayout(head)
        self.value = label(value, wrap=False)
        self.value.setStyleSheet("font-size: 22px; font-weight: 700; color: white;")
        self.body.addWidget(self.value)
        self.note = label(note, muted=True, wrap=False)
        self.note.setStyleSheet("font-size: 11px;")
        self.body.addWidget(self.note)
        self.body.setSpacing(2)

    def set(self, value: str, note: str | None = None) -> None:
        self.value.setText(value)
        if note is not None:
            self.note.setText(note)
