"""His picture hologram, the same idea as the Windows dock face (Face.cs/HeadMesh.cs) and the
web's picture face, drawn natively with QPainter.

The user's own picture (made once with `python -m jarvis.avatar`, kept in JARVIS's data folder
and never bundled with the app) is drawn in thin vertical strips laid around a rounded head, so
he turns his head, nods and tilts. He looks around on his own, looks up while thinking and faces
you when woken. His mouth opens with his real voice (the chin below the lips drops), his eyes
and chest light glow, he blinks and breathes, and he builds himself up when he appears. Pure
drawing: the picture and its eye/mouth points come from the engine's `avatar.info`.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPen, QRadialGradient

from jarvis.qtapp.holo import Life

_RNG = random.Random()  # noqa: S311 (blinks and flicker, not security)
STRIPS = 72             # vertical slices of the picture (more = smoother turning)
BUILD_S = 2.8           # seconds to build himself up
GLOW = (60, 180, 255)   # the picture hologram's own light (it is a blue hologram)


def _smooth(a: float, b: float, x: float) -> float:
    k = min(1.0, max(0.0, (x - a) / (b - a)))
    return k * k * (3 - 2 * k)


@dataclass
class PhotoFace:
    image: QImage
    eyes: list[list[float]]
    mouth: dict[str, float]
    chest: dict[str, float] | None
    aspect: float
    # life
    blink_at: float = 3.0
    blink: float = 0.0
    jaw: float = 0.0
    glitch: float = 0.0
    build: float = 0.0
    was_online: bool = True
    yaw: float = 0.0
    pitch: float = 0.0
    tilt: float = 0.0
    target_yaw: float = 0.0
    target_pitch: float = 0.0
    next_look: float = 0.6
    _scan: QImage | None = field(default=None, repr=False)

    @classmethod
    def from_info(cls, info: dict[str, Any]) -> PhotoFace | None:
        """From the engine's avatar.info; None when there is no picture (or it won't load)."""
        if not info or not info.get("available") or not info.get("path"):
            return None
        img = QImage(str(info["path"]))
        if img.isNull():
            return None
        try:
            eyes = [[float(v) for v in e] for e in info["eyes"]][:2]
            mouth = {k: float(info["mouth"][k]) for k in ("x", "y", "w")}
            chest = ({k: float(info["chest"][k]) for k in ("x", "y", "r")}
                     if info.get("chest") else None)
            aspect = float(info.get("aspect") or img.width() / max(1, img.height()))
        except (KeyError, TypeError, ValueError):
            return None
        return cls(img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied), eyes, mouth,
                   chest, aspect)

    # --- life -------------------------------------------------------------------------------
    def live(self, dt: float, R: Life) -> None:
        self.blink_at -= dt
        if self.blink_at <= 0:
            self.blink, self.blink_at = 1.0, 2.5 + _RNG.random() * 4
        self.blink = max(0.0, self.blink - dt * 6)
        self.jaw += (R.level - self.jaw) * min(1.0, dt * 18)
        if _RNG.random() < 0.006:
            self.glitch = 0.12
        self.glitch = max(0.0, self.glitch - dt)
        if R.online and not self.was_online:
            self.build = 0.0  # back online: he puts himself together again
        self.was_online = R.online
        self.build = min(1.0, self.build + dt / BUILD_S)
        # where he looks: around on his own, up while thinking, at you when woken or talking
        self.next_look -= dt
        if self.next_look <= 0:
            if R.think > 0.5:
                self.target_yaw = (_RNG.random() - 0.5) * 0.5
                self.target_pitch = -0.18 - _RNG.random() * 0.1
                self.next_look = 0.8 + _RNG.random()
            else:
                self.target_yaw = (_RNG.random() - 0.5) * 0.55
                self.target_pitch = (_RNG.random() - 0.5) * 0.14
                self.next_look = 1.6 + _RNG.random() * 3
        if R.state in ("awake", "hearing", "speaking"):
            self.target_yaw *= 0.85
            self.target_pitch *= 0.85
        ease = min(1.0, dt * 2.6)
        self.yaw += (self.target_yaw - self.yaw) * ease
        self.pitch += (self.target_pitch - self.pitch) * ease
        self.tilt = 0.04 * math.sin(R.t * 0.31) + 0.25 * self.yaw * 0.2

    # --- drawing ----------------------------------------------------------------------------
    def draw(self, p: QPainter, cx: float, cy: float, size: float, R: Life, dt: float) -> None:
        self.live(dt, R)
        t, lv = R.t, R.level
        img = self.image
        iw, ih = img.width(), img.height()
        breath = 1 + 0.008 * math.sin(t * 1.3)
        h = size * 0.98 * breath
        w = h * self.aspect
        x0 = cx - w / 2 + ((_RNG.random() - 0.5) * 8 if self.glitch > 0 else 0)
        y0 = cy - h / 2 + size * 0.01 + 1.5 * math.sin(t * 1.3)
        power = (1.0 if R.online else 0.55) * (0.88 + 0.12 * math.sin(t * 1.3) + 0.25 * lv
                                               + 0.35 * R.flash)
        yaw = self.yaw
        # the head is a rounded surface: u (0..1 across the picture) -> angle on the head
        span = 1.15  # radians across the whole picture

        def warp(u: float) -> tuple[float, float]:
            """x on screen and how much this part faces us (0..1)."""
            a = (u - 0.5) * span + yaw
            return cx + (math.sin(a) / math.sin(span / 2)) * (w / 2), max(0.0, math.cos(a))

        nod = 1 - 0.12 * abs(self.pitch)       # looking up/down shortens the face a little
        shift = self.pitch * h * 0.06

        p.save()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(cx, cy)
        p.rotate(math.degrees(self.tilt))
        p.translate(-cx, -cy)
        B = self.build
        top_y = y0 + shift
        for i in range(STRIPS):  # the picture, strip by strip around the head
            u0, u1 = i / STRIPS, (i + 1) / STRIPS
            xa, fa = warp(u0)
            xb, fb = warp(u1)
            if xb - xa < 0.3:
                continue
            face = (fa + fb) / 2
            # build-up: strips arrive from the top, each fading in with a cyan glow
            arrive = _smooth(0, 1, B * 1.6 - (i % 7) * 0.05 - 0.2)
            if arrive <= 0:
                continue
            p.setOpacity(min(1.0, (0.92 * power + 0.1)) * (0.55 + 0.45 * face) * arrive
                         * (0.75 if self.glitch > 0 else 1))
            src = QRectF(u0 * iw, 0, (u1 - u0) * iw + 0.6, ih)
            dst = QRectF(xa, top_y, xb - xa + 0.6, h * nod)
            if B < 1:
                dst.translate(0, -(1 - arrive) * h * 0.08)
            p.drawImage(dst, img, src)
        p.setOpacity(1.0)

        def X(u: float) -> float:
            return warp(u)[0]

        def Y(v: float) -> float:
            return top_y + v * h * nod

        # mouth: the chin below the lips drops with his voice; the open mouth shows through
        m = self.mouth
        mx, my, mw = X(m["x"]), Y(m["y"]), m["w"] * w * max(0.4, warp(m["x"])[1])
        drop = self.jaw * h * 0.022
        if drop > 0.4 and B >= 1:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(2, 6, 14, 242))
            p.drawEllipse(QPointF(mx, my + drop * 0.45), mw * 0.36, drop * 0.75 + 1)
            sx, sy = (m["x"] - m["w"] * 0.75) * iw, m["y"] * ih
            sw, sh = m["w"] * 1.5 * iw, m["w"] * 0.9 * ih * self.aspect
            chin = img.copy(int(sx), int(sy), max(1, int(sw)), max(1, int(sh)))
            fade = QPainter(chin)  # feather the slice so its edges don't show
            fade.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
            gx = QLinearGradient(0, 0, chin.width(), 0)
            for at, al in ((0, 0), (0.25, 255), (0.75, 255), (1, 0)):
                gx.setColorAt(at, QColor(0, 0, 0, al))
            fade.fillRect(chin.rect(), gx)
            gy = QLinearGradient(0, 0, 0, chin.height())
            for at, al in ((0, 255), (0.7, 255), (1, 0)):
                gy.setColorAt(at, QColor(0, 0, 0, al))
            fade.fillRect(chin.rect(), gy)
            fade.end()
            dw, dh = sw / iw * w, sh / ih * h * nod
            p.drawImage(QRectF(X(m["x"] - m["w"] * 0.75), my + drop, dw, dh), chin)

        # eyes glow with his voice, flash when woken, close when blinking
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        lid = abs(self.blink * 2 - 1) if self.blink > 0 else 1.0
        eye_w = w * 0.055
        for ex, ey in self.eyes:
            ecx, ecy = X(ex), Y(ey)
            if lid < 0.95:
                p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(8, 22, 44, 235))
                p.drawEllipse(QPointF(ecx, ecy), eye_w, eye_w * 0.42 * (1 - lid) + 0.5)
                p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
            a = min(1.0, (0.35 + 0.45 * lv + 0.6 * R.flash + 0.15 * math.sin(t * 2.1)) * lid
                    * (1 if R.online else 0.4)) * B
            g = QRadialGradient(ecx, ecy, eye_w * 1.8)
            g.setColorAt(0, QColor(220, 245, 255, int(255 * a)))
            g.setColorAt(0.3, QColor(*GLOW, int(255 * a * 0.7)))
            g.setColorAt(1, QColor(*GLOW, 0))
            p.fillRect(QRectF(ecx - eye_w * 2, ecy - eye_w * 2, eye_w * 4, eye_w * 4), g)
        if self.chest:  # chest light pulses with his voice
            c = self.chest
            ccx, ccy, r = X(c["x"]), Y(c["y"]), c["r"] * w
            a = min(1.0, (0.45 + 0.55 * lv + 0.4 * R.flash) * (0.85 + 0.15 * math.sin(t * 2.4))
                    * (1 if R.online else 0.4)) * B
            g = QRadialGradient(ccx, ccy, r * 2.6)
            g.setColorAt(0, QColor(235, 250, 255, int(255 * a)))
            g.setColorAt(0.35, QColor(70, 190, 255, int(255 * a * 0.6)))
            g.setColorAt(1, QColor(70, 190, 255, 0))
            p.fillRect(QRectF(ccx - r * 3, ccy - r * 3, r * 6, r * 6), g)
        if B < 1:  # build-up: a bright line where he is being put together
            line_y = Y(min(1.0, B * 1.25))
            g2 = QLinearGradient(0, line_y - 14, 0, line_y + 14)
            g2.setColorAt(0, QColor(*GLOW, 0))
            g2.setColorAt(0.5, QColor(150, 230, 255, int(200 * (1 - B))))
            g2.setColorAt(1, QColor(*GLOW, 0))
            p.fillRect(QRectF(x0 - 20, line_y - 14, w + 40, 28), g2)
        # hologram: a bright band sweeping down
        band = ((t * 0.18) % 1.3) * size - size * 0.15 + (cy - size / 2)
        g3 = QLinearGradient(0, band - 30, 0, band + 30)
        g3.setColorAt(0, QColor(80, 190, 255, 0))
        g3.setColorAt(0.5, QColor(80, 190, 255, int(255 * (0.10 + 0.1 * lv))))
        g3.setColorAt(1, QColor(80, 190, 255, 0))
        p.fillRect(QRectF(x0, band - 30, w, 60), g3)
        # fine scanlines (cut a little out of the picture, so it looks projected)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
        p.setPen(QPen(QColor(0, 0, 0, 40), 1))
        yy = int(y0)
        while yy < y0 + h:
            p.drawLine(int(x0), yy, int(x0 + w), yy)
            yy += 3
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        if R.think > 0.02:  # thinking: a ring of light circling the head
            p.setPen(QPen(QColor(90, 200, 255, int(180 * R.think)), 3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            ey0 = Y(self.eyes[0][1]) - h * 0.02
            p.drawArc(QRectF(cx - w * 0.42, ey0 - h * 0.07, w * 0.84, h * 0.14),
                      int(-math.degrees(t * 2.2) * 16), int(-math.degrees(1.5) * 16))
        p.restore()
