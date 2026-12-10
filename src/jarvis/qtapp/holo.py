"""His reactor and his holographic wireframe head, drawn natively with QPainter.

The same drawings as the web command center (app.js drawReactor, avatar.js drawAvatar), moved
to Python so the Mac app is a real app, not a web page. Both are driven by `Life`: his voice
loudness (the engine's voice.level envelope), his voice state, and whether he is online.
Pure drawing: no network, no text from the engine is drawn here.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)

from jarvis.qtapp.theme import rgb

_R = rgb(232, 16, 44)
RED = (_R.red(), _R.green(), _R.blue())
_RNG = random.Random()  # noqa: S311 (blinks and sparkle, not security)


@dataclass
class Life:
    """What makes him move: time, voice loudness, state, thinking, wake flash and wave."""

    t: float = 0.0
    level: float = 0.0
    think: float = 0.0
    wave: float = -1.0
    flash: float = 0.0
    state: str = "idle"
    online: bool = False
    env: list[float] = field(default_factory=list)
    env_step: float = 0.05
    env_start: float = 0.0

    def voice(self, env: list[float], step: float) -> None:
        self.env, self.env_step, self.env_start = list(env), step or 0.05, self.t

    def set_state(self, state: str) -> None:
        if state == "awake" and self.state != "awake":
            self.flash, self.wave = 1.0, 0.0
        self.state = state

    def tick(self, dt: float) -> None:
        self.t += dt
        idx = math.floor((self.t - self.env_start) / self.env_step)
        target = self.env[idx] if 0 <= idx < len(self.env) else 0.0
        rate = 25 if target > self.level else 8
        self.level += (target - self.level) * min(1.0, dt * rate)
        self.think += ((1.0 if self.state == "thinking" else 0.0) - self.think) * min(1.0, dt * 4)
        self.flash = max(0.0, self.flash - dt * 1.4)
        if self.wave >= 0:
            self.wave += dt * 1.1
            if self.wave >= 1:
                self.wave = -1.0


def _rgba(a: float, power: float, light: float = 0.0) -> QColor:
    r = int(232 + 23 * light)
    g = int(16 + 170 * light)
    b = int(44 + 160 * light)
    return rgb(r, g, b, int(255 * max(0.0, min(1.0, a * power))))


# ---------------------------------------------------------------------------- reactor
def draw_reactor(p: QPainter, cx: float, cy: float, size: float, R: Life,
                 small: bool = False) -> None:
    c = size / 2
    s = size / 2 / 170
    spin = R.t * (3.2 if R.state == "thinking" else 1.7 if R.state == "speaking" else 0.8)
    power = min(1.2, (0.8 if R.online else 0.45) + 0.2 * R.level + 0.35 * R.flash
                + (0.12 if R.state == "thinking" else 0))
    p.save()
    p.translate(cx - c, cy - c)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    def col(a: float) -> QColor:
        return _rgba(a, power)

    def arc(r: float, a0: float, sweep: float, w: float, a: float,
            dash: bool = False) -> None:
        pen = QPen(col(a), w)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        if dash:
            pen.setDashPattern([3 / max(w, 0.1), 4 / max(w, 0.1)])
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        # canvas angles go clockwise from 3 o'clock; Qt's go counter-clockwise in 1/16 degrees
        p.drawArc(QRectF(c - r, c - r, 2 * r, 2 * r), int(-a0 * 16), int(-sweep * 16))

    halo = QRadialGradient(c, c, 170 * s)
    halo.setColorAt(0, col(0.42))
    halo.setColorAt(0.55, col(0.12))
    halo.setColorAt(1, QColor(*RED, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(halo))
    p.drawEllipse(QPointF(c, c), 170 * s, 170 * s)
    if small:
        arc(124 * s, -spin * 14, 300, 18 * s, 0.9)
    else:
        for i in range(90):  # tick ring that grows inward with his real voice
            a = math.radians(i * 4 + spin * 6)
            major = i % 5 == 0
            jag = 0.55 + 0.45 * abs(math.sin(i * 1.7 + R.t * 9) * math.cos(i * 0.6 - R.t * 5))
            v = R.level * jag * 22
            r1 = ((148 if major else 152) - v) * s
            r2 = (160 + v * 0.25) * s
            p.setPen(QPen(col((0.7 if major else 0.3) + R.level * 0.5 * jag), max(1, 1.4 * s)))
            p.drawLine(QLineF(c + r1 * math.cos(a), c + r1 * math.sin(a),
                              c + r2 * math.cos(a), c + r2 * math.sin(a)))
        arc(140 * s, 0, 360, max(0.8, s), 0.35)
        if R.think > 0.01:  # scanning sweep while thinking
            head = (R.t * 260) % 360
            for k in range(8):
                arc(144 * s, head - k * 7 - 7, 7, max(1.5, (4 - k * 0.35) * s),
                    R.think * (1 - k / 8))
            arc(102 * s, -(R.t * 170) % 360, 50, max(1, 2 * s), R.think * 0.6)
        if 0 <= R.wave < 1:  # wake-up shockwave
            r = (54 + R.wave * 116) * s
            p.setPen(QPen(col((1 - R.wave) * 0.9), max(1.5, (6 - 4 * R.wave) * s)))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(c, c), r, r)
        for k in range(3):
            arc(124 * s, k * 120 - spin * 14, 70, max(2, 7 * s), 0.95)
        for k in range(6):
            arc(110 * s, k * 60 + spin * 22, 34, max(1, 3 * s), 0.5)
        arc(96 * s, 0, 360, max(0.8, 1.3 * s), 0.55, dash=True)
        for i in range(10):  # coils
            p.save()
            p.translate(c, c)
            p.rotate(i * 36 + spin * 9)
            p.setBrush(col(0.18))
            p.setPen(QPen(col(0.95), max(1, 1.8 * s)))
            p.drawRoundedRect(QRectF(64 * s, -8 * s, 18 * s, 16 * s), 2.5 * s, 2.5 * s)
            p.restore()
        p.setPen(QPen(col(0.85), max(1, 2.2 * s)))
        for i in range(48):  # iris spokes
            a = math.radians(i * 7.5 - spin * 4)
            r1, r2 = 40 * s, (51 if i % 2 else 56) * s
            p.drawLine(QLineF(c + r1 * math.cos(a), c + r1 * math.sin(a),
                              c + r2 * math.cos(a), c + r2 * math.sin(a)))
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(14):  # orbiting sparks
            sp = (-1 if i % 2 else 1) * (12 + i * 2.3)
            rr = (116, 132, 150)[i % 3] * s
            a = math.radians(i * 51.4 + spin * sp)
            tw = 0.35 + 0.65 * abs(math.sin(R.t * (1.3 + i * 0.21) + i))
            p.setBrush(col(min(1.0, tw * (0.6 + R.level + R.think))))
            rad = (2.2 + tw * 2 + R.level * 2.5) * s
            p.drawEllipse(QPointF(c + rr * math.cos(a), c + rr * math.sin(a)), rad, rad)
        arc(132 * s, 0, 360, max(1.5, 4 * s), 0.9)
    pulse = 0.86 + 0.14 * math.sin(R.t * 2.4)
    cr = (54 + R.level * 10) * s
    core = QRadialGradient(c, c, cr)
    core.setColorAt(0, QColor(255, 255, 255, 255))
    core.setColorAt(0.3, rgb(255, 190, 200, int(255 * 0.9 * pulse)))
    core.setColorAt(0.6, col(0.75 * pulse))
    core.setColorAt(1, QColor(*RED, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(core))
    p.drawEllipse(QPointF(c, c), cr, cr)
    p.restore()


# ---------------------------------------------------------------------------- hologram head
def _width(y: float) -> float:
    rnd = math.sqrt(max(0.0, 1 - y * y))
    jaw = 1 - 0.26 * y ** 2.2 if y > 0 else 1 - 0.06 * y * y
    return 0.72 * rnd ** 0.8 * jaw


def _surface_z(x: float, y: float) -> float:
    w = _width(y) or 1e-6
    d = w * 0.92
    k = min(1.0, abs(x) / w)
    z = d * math.sqrt(1 - k * k)
    z += 0.05 * math.exp(-((y + 0.18) ** 2) / 0.004) * math.exp(-(x * x) / 0.12)
    z += 0.13 * math.exp(-((y - 0.12) ** 2) / 0.02) * math.exp(-(x * x) / 0.006)
    z += 0.05 * math.exp(-((y - 0.78) ** 2) / 0.01) * math.exp(-(x * x) / 0.05)
    return z


@dataclass
class Head:
    """The head's own life: blinking, where it looks, the jaw, rising sparks."""

    blink_at: float = 2.5
    blink: float = 0.0
    gaze_x: float = 0.0
    gaze_y: float = 0.0
    gaze_tx: float = 0.0
    gaze_ty: float = 0.0
    next_gaze: float = 1.0
    jaw: float = 0.0
    sparks: list[list[float]] = field(default_factory=list)


def draw_head(p: QPainter, cx: float, cy: float, size: float, R: Life, H: Head,
              dt: float) -> None:
    t, lv, think = R.t, R.level, R.think
    power = min(1.25, (0.85 if R.online else 0.45) + 0.25 * lv + 0.4 * R.flash)

    def col(a: float, light: float = 0.0) -> QColor:
        return _rgba(a, power, light)

    # life
    H.blink_at -= dt
    if H.blink_at <= 0:
        H.blink, H.blink_at = 1.0, 2.2 + _RNG.random() * 4
    H.blink = max(0.0, H.blink - dt * 7)
    lid = (1 - H.blink) * 2 if H.blink > 0.5 else H.blink * 2
    opened = 1 - (1 - lid) * (1 if H.blink > 0 else 0)
    H.next_gaze -= dt
    if H.next_gaze <= 0:
        H.next_gaze = 0.7 + _RNG.random() if think > 0.5 else 1.5 + _RNG.random() * 3
        if think > 0.5:
            H.gaze_tx = (-1 if _RNG.random() < 0.5 else 1) * (0.5 + _RNG.random() * 0.4)
            H.gaze_ty = -0.4 - _RNG.random() * 0.3
        else:
            H.gaze_tx, H.gaze_ty = (_RNG.random() - 0.5) * 0.6, (_RNG.random() - 0.5) * 0.3
    if R.state in ("awake", "hearing", "speaking"):
        H.gaze_tx *= 0.9
        H.gaze_ty *= 0.9
    H.gaze_x += (H.gaze_tx - H.gaze_x) * min(1.0, dt * 10)
    H.gaze_y += (H.gaze_ty - H.gaze_y) * min(1.0, dt * 10)
    H.jaw += (lv - H.jaw) * min(1.0, dt * 18)

    yaw = 0.22 * math.sin(t * 0.37) + 0.12 * H.gaze_x + 0.05 * math.sin(t * 1.3) * think
    pitch = 0.06 * math.sin(t * 0.29) - 0.05 * H.jaw + 0.04 * H.gaze_y
    cyw, syw, cpt, spt = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
    S = size * 0.3
    ox, oy = cx - size / 2, cy - size / 2
    cx0, cy0 = ox + size / 2, oy + size * 0.38
    glitch = (_RNG.random() - 0.5) * 6 if _RNG.random() < 0.012 else 0.0
    jaw_open = min(1.0, H.jaw * 1.4)
    hinge = 0.345
    rigid = [False]

    def project(x: float, y: float, z: float) -> tuple[float, float, float]:
        if y > hinge and not rigid[0]:  # below the mouth line drops with the jaw
            k = min(1.0, (y - hinge) / 0.035)
            e = k * k * (3 - 2 * k)
            y += jaw_open * 0.15 * e
            z -= jaw_open * 0.03 * e
        x1, z1 = x * cyw + z * syw, -x * syw + z * cyw
        y2, z2 = y * cpt - z1 * spt, y * spt + z1 * cpt
        f = 3.2 / (3.2 - z2)
        return cx0 + x1 * f * S + glitch, cy0 + y2 * f * S, z2

    def poly(pts: list[tuple[float, float, float]], color: QColor, w: float,
             close: bool = False, fill: QColor | None = None) -> None:
        path = QPainterPath(QPointF(pts[0][0], pts[0][1]))
        for q in pts[1:]:
            path.lineTo(q[0], q[1])
        if close:
            path.closeSubpath()
        if fill is not None:
            p.fillPath(path, fill)
        p.strokePath(path, QPen(color, w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                                Qt.PenJoinStyle.RoundJoin))

    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    # projector base, beam and halo
    base_y = oy + size * 0.93
    halo = QRadialGradient(cx0, cy0, S * 1.6)
    halo.setColorAt(0, col(0.22))
    halo.setColorAt(1, QColor(*RED, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(halo))
    p.drawEllipse(QPointF(cx0, cy0), S * 1.6, S * 1.6)
    beam = QLinearGradient(0, base_y, 0, cy0 - S)
    beam.setColorAt(0, col(0.28))
    beam.setColorAt(1, QColor(*RED, 0))
    path = QPainterPath(QPointF(cx0 - S * 0.25, base_y))
    path.lineTo(cx0 - S * 1.05, cy0 - S * 0.8)
    path.lineTo(cx0 + S * 1.05, cy0 - S * 0.8)
    path.lineTo(cx0 + S * 0.25, base_y)
    path.closeSubpath()
    p.fillPath(path, QBrush(beam))
    p.setBrush(Qt.BrushStyle.NoBrush)
    for i in range(3):
        p.setPen(QPen(col(0.75 - i * 0.2), 2 - i * 0.5))
        p.drawEllipse(QPointF(cx0, base_y), S * (0.3 + i * 0.14), S * (0.06 + i * 0.025))
    if len(H.sparks) < 40 and _RNG.random() < 0.5 + lv:  # rising particles
        H.sparks.append([(_RNG.random() - 0.5) * S * 0.6, 0.0, 20 + _RNG.random() * 50, 1.0])
    for sp in H.sparks:
        sp[1] -= sp[2] * dt
        sp[0] *= 1 + dt * 0.8
        sp[3] -= dt * 0.45
        p.fillRect(QRectF(cx0 + sp[0], base_y + sp[1], 2, 2), col(sp[3] * 0.8, 0.3))
    H.sparks = [sp for sp in H.sparks if sp[3] > 0]

    # wireframe head (added light, like a hologram)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
    scan = ((t * 0.55) % 1.6) * 2 - 1.3
    lat, lon = 26, 28
    for i in range(1, lat):
        y = -1 + 2 * i / lat
        w = _width(y)
        if w < 0.02:
            continue
        pts = []
        for j in range(65):
            u = j / 64 * math.tau
            x = w * math.cos(u)
            z = _surface_z(x, y) if math.sin(u) >= 0 else -_surface_z(x, y) * 0.95
            pts.append(project(x, y, z))
        band = math.exp(-((y - scan) ** 2) / 0.012)
        front_pen = QPen(col(0.42 + band * 0.6, band * 0.5), 1.2)
        back_pen = QPen(col(0.08, band * 0.5), 0.7)
        front: list[QLineF] = []
        back: list[QLineF] = []
        for j in range(64):
            a, b = pts[j], pts[j + 1]
            (front if (a[2] + b[2]) / 2 > 0 else back).append(QLineF(a[0], a[1], b[0], b[1]))
        p.setPen(back_pen)
        p.drawLines(back)
        p.setPen(front_pen)
        p.drawLines(front)
    p.setPen(QPen(col(0.16), 0.8))
    for j in range(lon):  # vertical lines, front half only
        u = j / lon * math.tau
        if math.sin(u) < 0.05:
            continue
        lines, prev = [], None
        for i in range(1, 40):
            y = -0.98 + 1.96 * i / 40
            x = _width(y) * math.cos(u)
            q = project(x, y, _surface_z(x, y))
            if prev is not None:
                lines.append(QLineF(prev[0], prev[1], q[0], q[1]))
            prev = q
        p.drawLines(lines)

    def face_line(pts: list[tuple[float, float]], a: float, w: float) -> None:
        poly([project(x, y, _surface_z(x, y) + 0.012) for x, y in pts], col(a), w)

    face_line([(0, -0.08), (0.008, 0.02), (0.02, 0.12), (0.03, 0.17)], 0.7, 1.4)
    face_line([(-0.08, 0.18), (-0.04, 0.2), (0, 0.205), (0.04, 0.2), (0.08, 0.18)], 0.6, 1.3)
    face_line([(-0.03, 0.27), (0, 0.29), (0.03, 0.27)], 0.35, 1)

    rigid[0] = True  # neck and shoulders don't move with the jaw
    for i in range(7):
        y, w = 0.86 + i * 0.09, 0.27 + i * 0.012
        arc_pts = [j / 32 * math.pi for j in range(33)]
        poly([project(w * math.cos(u), y, w * 0.9 * math.sin(u) - 0.08) for u in arc_pts],
             col(0.5 - i * 0.05), 1.2)
    for side in (-1, 1):
        pts = []
        for k in range(21):
            f = k / 20
            pts.append(project(side * (0.3 + f * 0.95),
                               1.34 + 0.22 * f ** 1.6 - 0.1 * math.sin(f * math.pi),
                               -0.1 - 0.15 * f))
        poly(pts, col(0.45), 1.5)
    rigid[0] = False

    lid_open = max(0.08, opened) * (1.25 if R.state == "awake" else 1)
    for side in (-1, 1):
        ex, ey, ew, eh = side * 0.27, -0.06, 0.13, 0.055 * lid_open
        ring = []
        for k in range(25):
            ang = k / 24 * math.tau
            x = ex + ew * math.cos(ang)
            y = ey + eh * math.sin(ang) * (1.1 if math.sin(ang) < 0 else 0.8)
            ring.append(project(x, y, _surface_z(x, y) + 0.01))
        poly(ring, col(0.95, 0.2), 1.6, close=True, fill=col(0.25 + 0.3 * R.flash))
        if lid_open > 0.3:  # glowing iris that looks around
            ix, iy = ex + H.gaze_x * 0.05, ey + H.gaze_y * 0.025
            q = project(ix, iy, _surface_z(ix, iy) + 0.02)
            r = S * 0.045
            glow = QRadialGradient(q[0], q[1], r * 2.2)
            glow.setColorAt(0, QColor(255, 240, 240, 255))
            glow.setColorAt(0.35, col(0.95, 0.4))
            glow.setColorAt(1, QColor(*RED, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(glow))
            p.drawEllipse(QPointF(q[0], q[1]), r * 2.2, r * 2.2)
            p.setBrush(Qt.BrushStyle.NoBrush)
        lift = 0.03 * R.flash + 0.025 * lv
        brow = []
        for k in range(11):
            x = ex - 0.15 + 0.3 * k / 10
            y = ey - 0.11 - lift - 0.03 * math.sin(k / 10 * math.pi)
            brow.append(project(x, y, _surface_z(x, y) + 0.015))
        poly(brow, col(0.8), 2)

    mw, my, gap = 0.19 + 0.03 * lv, 0.33, 0.03
    upper, lower = [], []
    for k in range(17):
        f = k / 16
        x = -mw + 2 * mw * f
        bow = math.sin(f * math.pi)
        yu, yl = my - 0.012 * bow, my + gap * bow * (0.6 + 0.4 * bow)
        upper.append(project(x, yu, _surface_z(x, yu) + 0.01))
        lower.append(project(x, yl, _surface_z(x, min(yl, 0.95)) + 0.01))
    poly(upper + lower[::-1], col(0.95, 0.15), 1.8, close=True,
         fill=col(0.18 + jaw_open * 0.5, 0.15))
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
    if think > 0.02:  # a slow scan ring around the head while thinking
        p.setPen(QPen(col(think * 0.6), 2))
        a0 = math.degrees(t * 2.4)
        p.drawArc(QRectF(cx0 - S * 1.1, cy0 - S * 0.1 - S * 0.22, S * 2.2, S * 0.44),
                  int(-a0 * 16), int(-math.degrees(1.4) * 16))
    p.restore()
