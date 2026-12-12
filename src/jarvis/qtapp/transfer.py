"""Moving JARVIS between linked PCs (Mac app): the same beam-out / beam-in as Windows.

The dock is a real widget window that can't be squashed below its layout's size, so the effect
plays on a see-through "ghost" window: a picture of the dock (his GPU face copied in) that folds
into a line of light and shoots off with a vertical beam. The real dock hides while it plays.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QEasingCurve, QPointF, QRect, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QBrush, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import QWidget

from jarvis.qtapp.theme import rgb


def _smooth(a: float, b: float, t: float) -> float:
    x = max(0.0, min(1.0, (t - a) / (b - a)))
    return x * x * (3 - 2 * x)


def leave_frame(t: float) -> tuple[float, float, float, float]:
    """(scale x, scale y, opacity, beam) at time t in 0..1 of the leaving animation."""
    up = _smooth(0.0, 0.3, t)
    fold = _smooth(0.3, 0.7, t)
    gone = _smooth(0.7, 1.0, t)
    sx = (1 + 0.06 * up) * (1 + 0.2 * fold) * (1 - gone)
    sy = (1 + 0.06 * up) * (1 - 0.98 * fold)
    beam = _smooth(0.35, 0.55, t) * (1 - _smooth(0.8, 1.0, t))
    return sx, sy, 1 - gone, beam


def arrive_frame(t: float) -> tuple[float, float, float, float]:
    """The leaving animation played backwards."""
    return leave_frame(1 - t)


def snapshot(dock: QWidget) -> QPixmap:
    pix = dock.grab()
    holo = getattr(dock, "holo", None)
    fv = getattr(holo, "face_view", None)
    if fv is not None and fv.isVisible():
        try:  # the GPU face doesn't show up in grab(): copy it in
            img = fv.grabFramebuffer()
            p = QPainter(pix)
            p.drawImage(fv.mapTo(dock, fv.rect().topLeft()), img)
            p.end()
        except RuntimeError:
            pass
    return pix


class Ghost(QWidget):
    def __init__(self, pix: QPixmap, around: QRect) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.pix = pix
        w, h = around.width(), around.height()
        self.setGeometry(around.center().x() - int(w * 0.7), around.center().y() - h,
                         int(w * 1.4), h * 2)
        self.sx = self.sy = self.op = 1.0
        self.beam = 0.0

    def set_frame(self, f: tuple[float, float, float, float]) -> None:
        self.sx, self.sy, self.op, self.beam = f
        self.update()

    def paintEvent(self, e: Any) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        c = QPointF(self.width() / 2, self.height() / 2)
        dpr = self.pix.devicePixelRatio()
        pw, ph = self.pix.width() / dpr, self.pix.height() / dpr
        if self.sx > 0.001 and self.sy > 0.001:
            p.setOpacity(self.op)
            w, h = pw * self.sx, max(2.0, ph * self.sy)
            p.drawPixmap(QRectF(c.x() - w / 2, c.y() - h / 2, w, h), self.pix,
                         QRectF(self.pix.rect()))
        if self.beam > 0:
            p.setOpacity(self.beam)
            g = QLinearGradient(0, 0, 0, self.height())
            g.setColorAt(0, rgb(255, 120, 140, 0))
            g.setColorAt(0.5, rgb(255, 210, 220, 240))
            g.setColorAt(1, rgb(255, 120, 140, 0))
            p.setPen(Qt.PenStyle.NoPen)
            for width, alpha in ((26.0, 0.25), (12.0, 0.5), (4.0, 1.0)):
                p.setOpacity(self.beam * alpha)
                p.setBrush(QBrush(g))
                p.drawRect(QRectF(c.x() - width / 2, 0, width, self.height()))
        p.end()


_alive: set[Any] = set()  # ghosts playing now (a parentless window needs a Python reference)


def _play(dock: QWidget, frame: Callable[[float], tuple[float, float, float, float]],
          ms: int, done: Callable[[], None]) -> QVariantAnimation:
    ghost = Ghost(snapshot(dock), dock.geometry())
    ghost.set_frame(frame(0))
    ghost.show()
    _alive.add(ghost)
    anim = QVariantAnimation(ghost)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setDuration(ms)
    anim.setEasingCurve(QEasingCurve.Type.Linear)
    anim.valueChanged.connect(lambda v: ghost.set_frame(frame(float(v))))

    def end() -> None:
        done()
        ghost.close()
        ghost.deleteLater()
        _alive.discard(ghost)

    anim.finished.connect(end)
    anim.start()
    return anim


def play_leave(dock: QWidget, to: str) -> None:
    """He beams out of this PC. The dock stays hidden until he comes back."""
    if hasattr(dock, "status"):
        dock.status.setText(f"Heading over to {to}")
    if not dock.isVisible():
        return
    _play(dock, leave_frame, 1300, lambda: None)
    dock.hide()


def play_arrive(dock: QWidget, frm: str) -> None:
    """He beams in: a line of light unfolds into the dock, then he rebuilds himself."""
    holo = getattr(dock, "holo", None)
    fv = getattr(holo, "face_view", None)
    if hasattr(dock, "status"):
        dock.status.setText(f"Here from {frm}")

    def show() -> None:
        if fv is not None:
            fv.build = 0.0  # he puts himself together again
        dock.show()
        dock.raise_()

    _play(dock, arrive_frame, 1100, show)
