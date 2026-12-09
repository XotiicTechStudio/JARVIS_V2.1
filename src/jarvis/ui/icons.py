"""JARVIS's own line-icon set, drawn in code (24-unit grid, 1.7 px rounded strokes), so every
icon shares one visual language and nothing is downloaded or borrowed."""

from __future__ import annotations

import math
from collections.abc import Callable

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

Draw = Callable[[QPainter], None]


def _path(*points: tuple[float, float]) -> QPainterPath:
    path = QPainterPath(QPointF(*points[0]))
    for pt in points[1:]:
        path.lineTo(QPointF(*pt))
    return path


def _home(p: QPainter) -> None:
    p.drawPath(_path((3.5, 11), (12, 4), (20.5, 11)))
    p.drawPath(_path((5.5, 9.5), (5.5, 20), (18.5, 20), (18.5, 9.5)))
    p.drawPath(_path((10, 20), (10, 14.5), (14, 14.5), (14, 20)))


def _chat(p: QPainter) -> None:
    path = QPainterPath()
    path.addRoundedRect(QRectF(3.5, 4.5, 17, 12), 3, 3)
    p.drawPath(path)
    p.drawPath(_path((8, 16.5), (8, 20), (12, 16.5)))
    for x in (8.5, 12, 15.5):
        p.drawPoint(QPointF(x, 10.5))


def _shield(p: QPainter) -> None:
    path = QPainterPath(QPointF(12, 3.5))
    path.lineTo(19.5, 6.5)
    path.cubicTo(19.5, 13, 16.5, 18, 12, 20.5)
    path.cubicTo(7.5, 18, 4.5, 13, 4.5, 6.5)
    path.closeSubpath()
    p.drawPath(path)
    p.drawPath(_path((8.8, 12), (11.2, 14.4), (15.4, 9.8)))


def _agents(p: QPainter) -> None:
    p.drawEllipse(QPointF(9, 8.5), 3.2, 3.2)
    p.drawArc(QRectF(3.5, 14, 11, 10), 0, 180 * 16)
    p.drawArc(QRectF(13.3, 5.2, 6, 6), -60 * 16, 240 * 16)
    p.drawPath(_path((16, 14.5), (16.5, 14.5)))
    p.drawArc(QRectF(14, 14.5, 7.5, 9), 0, 90 * 16)


def _coins(p: QPainter) -> None:
    p.drawEllipse(QRectF(4, 4, 11, 5))
    p.drawPath(_path((4, 6.5), (4, 10.5)))
    p.drawPath(_path((15, 6.5), (15, 9)))
    p.drawArc(QRectF(4, 8, 11, 5), 180 * 16, 180 * 16)
    p.drawEllipse(QRectF(9, 11, 11, 5))
    p.drawPath(_path((9, 13.5), (9, 17.5)))
    p.drawPath(_path((20, 13.5), (20, 17.5)))
    p.drawArc(QRectF(9, 15, 11, 5), 180 * 16, 180 * 16)


def _tasks(p: QPainter) -> None:
    for y in (6.5, 12, 17.5):
        p.drawPath(_path((4, y), (5.5, y + 1.4), (8, y - 1.2)))
        p.drawPath(_path((11, y), (20, y)))


def _search(p: QPainter) -> None:
    p.drawEllipse(QPointF(10.5, 10.5), 6, 6)
    p.drawPath(_path((15, 15), (20, 20)))


def _bot(p: QPainter) -> None:
    path = QPainterPath()
    path.addRoundedRect(QRectF(4.5, 8, 15, 11), 3, 3)
    p.drawPath(path)
    p.drawPath(_path((12, 8), (12, 4.5)))
    p.drawPoint(QPointF(12, 4))
    p.drawPoint(QPointF(9.2, 13))
    p.drawPoint(QPointF(14.8, 13))
    p.drawPath(_path((2.5, 12), (2.5, 15)))
    p.drawPath(_path((21.5, 12), (21.5, 15)))


def _chart(p: QPainter) -> None:
    p.drawPath(_path((4, 4), (4, 20), (20, 20)))
    p.drawPath(_path((7, 15.5), (11, 11), (14, 13.5), (19.5, 7)))
    p.drawPath(_path((16, 7), (19.5, 7), (19.5, 10.5)))


def _bolt(p: QPainter) -> None:
    path = _path((13, 3.5), (5.5, 13.5), (11.5, 13.5), (10.5, 20.5), (18.5, 10.5),
                 (12.5, 10.5))
    path.closeSubpath()
    p.drawPath(path)


def _pulse(p: QPainter) -> None:
    path = QPainterPath()
    path.addRoundedRect(QRectF(3.5, 4.5, 17, 13), 2.5, 2.5)
    p.drawPath(path)
    p.drawPath(_path((6.5, 11.5), (9, 11.5), (10.5, 8), (13, 15), (14.5, 11.5), (17.5, 11.5)))
    p.drawPath(_path((9, 20.5), (15, 20.5)))


def _folder(p: QPainter) -> None:
    p.drawPath(_path((3.5, 18.5), (3.5, 6), (9.5, 6), (11.5, 8.5), (20.5, 8.5), (20.5, 18.5),
                     (3.5, 18.5)))


def _memory(p: QPainter) -> None:
    p.drawEllipse(QRectF(5, 3.5, 14, 5))
    p.drawPath(_path((5, 6), (5, 18)))
    p.drawPath(_path((19, 6), (19, 18)))
    p.drawArc(QRectF(5, 9.5, 14, 5), 180 * 16, 180 * 16)
    p.drawArc(QRectF(5, 15.5, 14, 5), 180 * 16, 180 * 16)


def _log(p: QPainter) -> None:
    p.drawEllipse(QPointF(12, 12), 8.5, 8.5)
    p.drawPath(_path((12, 7), (12, 12), (15.5, 14)))


def _gear(p: QPainter) -> None:
    p.drawEllipse(QPointF(12, 12), 3, 3)
    path = QPainterPath()
    teeth = 8
    for i in range(teeth * 2):
        a = math.pi * 2 * i / (teeth * 2)
        r = 8.5 if i % 2 == 0 else 6.6
        a1, a2 = a - math.pi / (teeth * 2.6), a + math.pi / (teeth * 2.6)
        pt1 = QPointF(12 + r * math.cos(a1), 12 + r * math.sin(a1))
        pt2 = QPointF(12 + r * math.cos(a2), 12 + r * math.sin(a2))
        if i == 0:
            path.moveTo(pt1)
        else:
            path.lineTo(pt1)
        path.lineTo(pt2)
    path.closeSubpath()
    p.drawPath(path)


def _bell(p: QPainter) -> None:
    path = QPainterPath(QPointF(5, 17))
    path.lineTo(6.5, 15)
    path.lineTo(6.5, 10.5)
    path.cubicTo(6.5, 7, 9, 4.5, 12, 4.5)
    path.cubicTo(15, 4.5, 17.5, 7, 17.5, 10.5)
    path.lineTo(17.5, 15)
    path.lineTo(19, 17)
    path.closeSubpath()
    p.drawPath(path)
    p.drawArc(QRectF(10, 17.5, 4, 3.5), 180 * 16, 180 * 16)


def _power(p: QPainter) -> None:
    p.drawArc(QRectF(4.5, 5, 15, 15), 120 * 16, 300 * 16)
    p.drawPath(_path((12, 3.5), (12, 11.5)))


def _mic(p: QPainter) -> None:
    path = QPainterPath()
    path.addRoundedRect(QRectF(9, 3.5, 6, 11), 3, 3)
    p.drawPath(path)
    p.drawArc(QRectF(5.5, 7, 13, 11), 180 * 16, 180 * 16)
    p.drawPath(_path((12, 18), (12, 20.5)))


def _send(p: QPainter) -> None:
    path = _path((4, 11.5), (20, 4), (13.5, 20), (11, 13.5))
    path.closeSubpath()
    p.drawPath(path)
    p.drawPath(_path((11, 13.5), (20, 4)))


def _plus(p: QPainter) -> None:
    p.drawPath(_path((12, 5), (12, 19)))
    p.drawPath(_path((5, 12), (19, 12)))


def _reactor(p: QPainter) -> None:
    p.drawEllipse(QPointF(12, 12), 9, 9)
    p.drawEllipse(QPointF(12, 12), 3.2, 3.2)
    for i in range(8):
        a = math.pi * 2 * i / 8
        p.drawLine(QPointF(12 + 5 * math.cos(a), 12 + 5 * math.sin(a)),
                   QPointF(12 + 6.8 * math.cos(a), 12 + 6.8 * math.sin(a)))


ICONS: dict[str, Draw] = {
    "reactor": _reactor,
    "home": _home, "chat": _chat, "approvals": _shield, "agents": _agents, "economy": _coins,
    "tasks": _tasks, "research": _search, "bots": _bot, "stocks": _chart,
    "automations": _bolt, "system": _pulse, "files": _folder, "memory": _memory,
    "activity": _log, "settings": _gear, "bell": _bell, "power": _power, "mic": _mic,
    "send": _send, "plus": _plus, "search": _search,
}


def pixmap(name: str, color: str, size: int = 18, ratio: float = 2.0) -> QPixmap:
    pm = QPixmap(round(size * ratio), round(size * ratio))
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size * ratio / 24, size * ratio / 24)
    pen = QPen(QColor(color), 1.7)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    ICONS[name](p)
    p.end()
    pm.setDevicePixelRatio(ratio)
    return pm


def icon(name: str, color: str, active: str | None = None, size: int = 18) -> QIcon:
    """An icon whose 'on' state (checked buttons) uses the `active` colour."""
    ic = QIcon()
    ic.addPixmap(pixmap(name, color, size), QIcon.Mode.Normal, QIcon.State.Off)
    ic.addPixmap(pixmap(name, active or color, size), QIcon.Mode.Normal, QIcon.State.On)
    ic.addPixmap(pixmap(name, active or color, size), QIcon.Mode.Active, QIcon.State.On)
    return ic
