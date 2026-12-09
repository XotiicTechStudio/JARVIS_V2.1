"""The JARVIS reactor, drawn with QPainter so it stays sharp at any size (boot screen,
desktop pet). Original design: rings, coils and a glowing core."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QRadialGradient

from jarvis.ui import theme


def paint_reactor(p: QPainter, cx: float, cy: float, scale: float, t: float,
                  power: float = 1.0, progress: float | None = None, calm: bool = False,
                  color: str = theme.ACCENT, speed: float = 1.0) -> None:
    """The JARVIS reactor (design size: 160 px radius) drawn at `scale`. `progress` draws the
    thin progress arc; `speed` scales the spin (busier states spin faster)."""
    spin = 0.0 if calm else t * speed
    s = scale
    accent = QColor(color)

    def col(alpha: float) -> QColor:
        c = QColor(accent)
        c.setAlphaF(max(0.0, min(1.0, alpha * power)))
        return c

    # outer tick ring
    for i in range(90):
        a = math.radians(i * 4 + spin * 6)
        r1, r2 = ((150 * s, 160 * s) if i % 5 == 0 else (153 * s, 158 * s))
        p.setPen(QPen(col(0.55 if i % 5 == 0 else 0.25), 1.3))
        p.drawLine(QPointF(cx + r1 * math.cos(a), cy + r1 * math.sin(a)),
                   QPointF(cx + r2 * math.cos(a), cy + r2 * math.sin(a)))
    # progress arc
    if progress is not None:
        prog = QPen(col(0.95), max(1.2, 2.4 * s))
        prog.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(prog)
        p.drawArc(QRectF(cx - 142 * s, cy - 142 * s, 284 * s, 284 * s), 90 * 16,
                  -round(progress * 360 * 16))
    # segmented arcs, counter-rotating
    seg = QPen(col(0.85), max(2.0, 5 * s))
    seg.setCapStyle(Qt.PenCapStyle.FlatCap)
    p.setPen(seg)
    for k in range(3):
        start = k * 120 - spin * 14
        p.drawArc(QRectF(cx - 124 * s, cy - 124 * s, 248 * s, 248 * s), round(start * 16),
                  62 * 16)
    # dashed ring
    dash = QPen(col(0.5), 1.2)
    dash.setDashPattern([4, 5])
    p.setPen(dash)
    p.drawEllipse(QPointF(cx, cy), 100 * s, 100 * s)
    # coils
    p.setPen(QPen(col(0.9), 1.6))
    for i in range(10):
        a = i * 36 + spin * 9
        p.save()
        p.translate(cx, cy)
        p.rotate(a)
        p.drawRoundedRect(QRectF(66 * s, -7 * s, 16 * s, 14 * s), 2 * s, 2 * s)
        p.restore()
    # core
    pulse = 1.0 if calm else 0.88 + 0.12 * math.sin(t * 2.4)
    core = QRadialGradient(QPointF(cx, cy), 46 * s)
    core.setColorAt(0.0, QColor(255, 255, 255, round(235 * power)))
    mid = QColor(color).lighter(140)
    mid.setAlpha(round(200 * power * pulse))
    core.setColorAt(0.35, mid)
    core.setColorAt(1.0, QColor(31, 120, 240, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(core)
    p.drawEllipse(QPointF(cx, cy), 46 * s, 46 * s)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(col(0.9), 1.5))
    p.drawEllipse(QPointF(cx, cy), 30 * s, 30 * s)
