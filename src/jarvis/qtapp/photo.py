"""His picture hologram: the same face as the Windows app (Face.cs, HeadMesh.cs), on the GPU.

The user's own picture (made once with `python -m jarvis.avatar`, kept in JARVIS's data folder,
never bundled) is laid over a 3D head shape (a rounded head with a nose and a neck, placed from
the marked eyes and mouth) as a grid mesh drawn with OpenGL. He turns his head, nods and tilts;
his eyes get there first and the head follows; moods change his tilt, glow and lids. The mesh is
cut along the lips so the jaw drops with his real voice and the open mouth shows through. Eye
and chest lights, scanlines, a sweeping band, the thinking ring and the build-up (points flying
in, top first, with glowing grid lines) match the Windows app. A port of HeadMesh/HeadMotion.
"""

from __future__ import annotations

import math
import random
import re
from dataclasses import dataclass
from typing import Any

import numpy as np
from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QCursor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QRadialGradient,
    QSurfaceFormat,
)
from PySide6.QtOpenGL import (
    QOpenGLBuffer,
    QOpenGLShader,
    QOpenGLShaderProgram,
    QOpenGLTexture,
    QOpenGLVertexArrayObject,
)
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import QWidget

from jarvis.qtapp.holo import Life

GL_TRIANGLES, GL_FLOAT, GL_BLEND, GL_DEPTH_TEST = 0x0004, 0x1406, 0x0BE2, 0x0B71
GL_ONE, GL_ONE_MINUS_SRC_ALPHA, GL_LEQUAL = 1, 0x0303, 0x0203
GL_COLOR_BIT, GL_DEPTH_BIT = 0x00004000, 0x00000100


def _smooth(a: float, b: float, x: Any) -> Any:
    k = np.clip((np.asarray(x, dtype=float) - a) / (b - a), 0, 1)
    return k * k * (3 - 2 * k)


# ---------------------------------------------------------------------------------- motion
MOODS: dict[str, tuple[float, float, float, float, float, float]] = {
    # tilt, pitch, glow, lid, bounce, warm
    "calm": (0, 0, 1, 1, 0, 0), "happy": (0.07, -0.03, 1.3, 0.8, 1, 1),
    "curious": (0.13, -0.02, 1.15, 1.05, 0, 0.3), "focused": (0, 0.02, 1.2, 0.88, 0, 0),
    "concerned": (-0.06, 0.07, 0.75, 0.85, 0, -0.6), "bored": (-0.04, 0.1, 0.7, 0.7, 0, -0.3),
    "surprised": (0, -0.07, 1.7, 1.15, 0, 0.5),
}


@dataclass
class Pose:
    yaw: float = 0.0
    pitch: float = 0.0
    roll: float = 0.0
    eye_x: float = 0.0
    eye_y: float = 0.0
    glow: float = 1.0
    lid: float = 1.0
    warm: float = 0.0


class HeadMotion:
    """Where he looks and how he feels (the Windows app's HeadMotion rules)."""

    def __init__(self, seed: int = 11) -> None:
        self.rnd = random.Random(seed)  # noqa: S311 (animation, not security)
        self.yaw = self.pitch = self.vy = self.vp = 0.0
        self.gx = self.gy = self.vgx = self.vgy = self.ty = self.tp = 0.0
        self.next = 0.5
        self.t = self.mood_until = self.idle_since = 0.0
        self.glance_until, self.glance_cool = -1.0, 0.0
        self.m = list(MOODS["calm"])
        self.mood = "calm"

    def set_mood(self, name: str, secs: float) -> None:
        if name in MOODS:
            self.mood, self.mood_until, self.idle_since = name, self.t + secs, self.t

    def feel(self, text: str) -> None:
        """A feeling from what he says."""
        s = (text or "").lower().strip()
        if not s:
            return

        def has(*words: str) -> bool:
            return any(re.search(r"\b" + re.escape(w) + r"\b", s) for w in words)

        if has("sorry", "can't", "cannot", "couldn't", "unfortunately", "not done", "error",
               "failed", "problem"):
            self.set_mood("concerned", 6)
        elif "!" in s or has("haha", "lol", "great", "awesome", "nice", "love", "glad",
                             "perfect", "done", "ready"):
            self.set_mood("happy", 6)
        elif s.endswith("?") or has("hmm", "interesting", "curious", "wonder"):
            self.set_mood("curious", 5)
        else:
            self.set_mood("calm", 4)

    def pointer_woke(self) -> None:
        """The mouse started moving after a rest: sometimes he glances at it."""
        if self.t < self.glance_cool or self.rnd.random() >= 0.4:
            return
        self.glance_until = self.t + 1.1 + self.rnd.random() * 1.4
        self.glance_cool = self.t + 9 + self.rnd.random() * 9

    @staticmethod
    def _spring(x: float, v: float, target: float, w: float, dt: float) -> tuple[float, float]:
        v = (v + w * w * dt * (target - x)) / (1 + 2 * w * dt + w * w * dt * dt)
        return x + v * dt, v

    def update(self, dt: float, t: float, think: float, flash: float, jaw: float,
               attending: bool, pointer: tuple[float, float] | None) -> Pose:
        self.t = t
        R = self.rnd.random
        if flash > 0.6:
            self.set_mood("surprised", 0.9)
        elif think > 0.5 and self.mood != "focused":
            self.set_mood("focused", 1.5)
        if attending or think > 0.5:
            self.idle_since = t
        if t > self.mood_until:
            idle = t - self.idle_since
            if attending:
                self.set_mood("focused", 2)
            elif idle > 45 and R() < 0.6:
                self.set_mood("bored", 6 + R() * 8)
            else:
                pick = R()
                self.set_mood("curious" if pick < 0.2 else "happy" if pick < 0.32 else "calm",
                              4 + R() * 7)
                self.idle_since = t - idle
        k = min(1.0, dt * 2.5)
        self.m = [a + (b - a) * k for a, b in zip(self.m, MOODS[self.mood], strict=True)]
        m_tilt, m_pitch, m_glow, m_lid, m_bounce, m_warm = self.m

        if t < self.glance_until and pointer is not None:  # a glance at the pointer
            self.ty = max(-1.0, min(1.0, pointer[0])) * 0.4
            self.tp = max(-1.0, min(1.0, pointer[1])) * 0.2
            self.next = 0.6 + R() * 0.8
        else:
            self.next -= dt
            if self.next <= 0:  # his own thoughts
                if think > 0.5:
                    self.ty = (-1 if R() < 0.5 else 1) * (0.15 + R() * 0.2)
                    self.tp, self.next = -0.1 - R() * 0.1, 0.9 + R() * 1.3
                elif attending:
                    self.ty, self.tp = (R() - 0.5) * 0.14, (R() - 0.5) * 0.08
                    self.next = 1 + R() * 1.5
                elif self.mood == "bored":
                    self.ty, self.tp, self.next = (R() - 0.5) * 0.6, 0.05 + R() * 0.12, \
                        3 + R() * 4
                elif self.mood == "curious":
                    self.ty = (-1 if R() < 0.5 else 1) * (0.2 + R() * 0.3)
                    self.tp, self.next = (R() - 0.5) * 0.2, 0.8 + R() * 1.4
                elif R() < 0.35:
                    self.ty, self.tp, self.next = (R() - 0.5) * 0.06, (R() - 0.5) * 0.04, \
                        2 + R() * 3
                else:
                    self.ty, self.tp, self.next = (R() - 0.5) * 0.85, (R() - 0.5) * 0.32, \
                        1.6 + R() * 3.4
        self.gx, self.vgx = self._spring(self.gx, self.vgx, self.ty, 20, dt)
        self.gy, self.vgy = self._spring(self.gy, self.vgy, self.tp, 20, dt)
        self.yaw, self.vy = self._spring(self.yaw, self.vy, self.ty * 0.85, 4.2, dt)
        self.pitch, self.vp = self._spring(self.pitch, self.vp, self.tp * 0.8, 4.2, dt)
        talk = min(1.0, jaw * 1.5)
        yaw = self.yaw + 0.02 * math.sin(t * 0.31) + 0.03 * talk * math.sin(t * 1.7)
        pitch = (self.pitch + m_pitch + 0.015 * math.sin(t * 0.23)
                 + 0.035 * talk * math.sin(t * 5.1) - 0.03 * flash
                 + 0.025 * m_bounce * max(0.0, math.sin(t * 5.5)) * (0.4 + talk))
        return Pose(yaw, pitch, -0.16 * yaw + m_tilt + 0.02 * math.sin(t * 0.47),
                    max(-1.0, min(1.0, (self.gx - self.yaw) / 0.3)),
                    max(-1.0, min(1.0, (self.gy - self.pitch) / 0.2)), m_glow, m_lid, m_warm)


# ---------------------------------------------------------------------------------- mesh
NC = NR = 36


class HeadMesh:
    """The picture over a 3D head (HeadMesh.cs). X is in picture heights (0..aspect), Y is
    0..1. The grid is cut along the lips so the jaw can drop."""

    def __init__(self, eyes: list[list[float]], mouth: dict[str, float], aspect: float) -> None:
        a = self.aspect = aspect
        (e0x, e0y), (e1x, e1y) = eyes[0], eyes[1]
        d = self.d = max(0.05, math.hypot((e1x - e0x) * a, e1y - e0y))
        self.eye_y = (e0y + e1y) / 2
        self.cx = (e0x + e1x) / 2 * a
        self.cy = self.eye_y - 0.07 * d
        self.rx, self.ry = 1.2 * d, 1.46 * d
        self.mx, self.my, self.mw = mouth["x"] * a, mouth["y"], max(0.02, mouth["w"] * a)
        self.chin_y, self.sh_y = self.my + 0.5 * d, self.my + 1.05 * d
        xs = [i / NC * a for i in range(NC + 1)]
        ys = [j / NR for j in range(NR + 1)]
        cl = self._snap(xs, self.mx - self.mw / 2)
        cr = self._snap(xs, self.mx + self.mw / 2)
        rm = self._snap(ys, self.my)
        rows = [self._vertex(xs[i], ys[j], False) for j in range(NR + 1) for i in range(NC + 1)]

        def vid(i: int, j: int) -> int:
            return j * (NC + 1) + i

        lower: dict[int, int] = {}
        if cr - cl >= 2:
            for i in range(cl + 1, cr):
                rows.append(self._vertex(xs[i], ys[rm], True))
                lower[i] = len(rows) - 1
        tris: list[int] = []
        for j in range(NR):
            for i in range(NC):
                p0, p1, p2, p3 = vid(i, j), vid(i + 1, j), vid(i, j + 1), vid(i + 1, j + 1)
                if j == rm:
                    p0, p1 = lower.get(i, p0), lower.get(i + 1, p1)
                tris += [p0, p2, p1, p1, p2, p3]
        self.v = np.array(rows, dtype=np.float64)  # x y z weight jaw lift nx ny nz
        self.tris = np.array(tris, dtype=np.int32)
        self.uv = np.stack([self.v[:, 0] / a, self.v[:, 1]], axis=1).astype(np.float32)
        self.upper_lip = [vid(i, rm) for i in range(cl, cr + 1)]
        self.lower_lip = [lower.get(i, vid(i, rm)) for i in range(cl, cr + 1)]

    @staticmethod
    def _snap(arr: list[float], v: float) -> int:
        b = 1
        for i in range(1, len(arr) - 1):
            if abs(arr[i] - v) < abs(arr[b] - v):
                b = i
        arr[b] = v
        return b

    def depth(self, x: Any, y: Any) -> Any:
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        ex, ey = (x - self.cx) / self.rx, (y - self.cy) / self.ry
        e2 = ex * ex + ey * ey
        z = np.where(e2 < 1, 0.9 * self.rx * np.sqrt(np.clip(1 - e2, 0, None)), 0.0)
        nose_y = self.eye_y + (self.my - self.eye_y) * 0.6
        z = z + 0.1 * self.rx * np.exp(-((x - self.cx) ** 2) / (2 * (0.13 * self.d) ** 2)
                                       - (y - nose_y) ** 2 / (2 * (0.3 * self.d) ** 2))
        k = np.abs(x - self.cx) / (0.62 * self.rx)
        neck = (0.5 * self.rx * np.sqrt(np.clip(1 - k * k, 0, None))
                * (1 - _smooth(self.sh_y, self.sh_y + 0.8 * self.d, y)))
        return np.where((y > self.cy) & (k < 1), np.maximum(z, neck), z)

    def weight(self, x: Any, y: Any) -> Any:
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        ex, ey = (x - self.cx) / self.rx, (y - self.cy) / self.ry
        head = 1 - _smooth(1.0, 1.45, np.sqrt(ex * ex + ey * ey))
        neck = np.where(y > self.cy,
                        (1 - _smooth(0.7, 1.2, np.abs(x - self.cx) / (0.75 * self.rx)))
                        * (1 - _smooth(self.chin_y, self.sh_y, y)), 0.0)
        return np.maximum(head, neck)

    def _vertex(self, x: float, y: float, lip: bool) -> list[float]:
        e = 0.004
        z = float(self.depth(x, y))
        gx = float(self.depth(x + e, y) - self.depth(x - e, y)) / (2 * e)
        gy = float(self.depth(x, y + e) - self.depth(x, y - e)) / (2 * e)
        n = math.sqrt(gx * gx + gy * gy + 1)
        lens = max(0.0, 1 - ((x - self.mx) / (self.mw / 2)) ** 2)
        jaw = lift = 0.0
        if lip:
            jaw = lens
        elif y > self.my + 1e-6:
            jaw = float((1 - _smooth(0.3 * self.mw, 0.9 * self.mw, abs(x - self.mx)))
                        * (1 - _smooth(self.chin_y, self.chin_y + 0.5 * self.d, y)))
        elif abs(y - self.my) < 1e-6:
            lift = lens
        return [x, y, z, float(self.weight(x, y)), jaw, lift, -gx / n, -gy / n, 1 / n]

    def turn(self, p: Pose, x: Any, y: Any, z: Any, w: Any, nx: Any = 0.0, ny: Any = 0.0,
             nz: Any = 1.0) -> tuple[Any, Any, Any, Any]:
        """Points turned with the head: picture x, y, depth and shade (works on arrays)."""
        py0, pz0, F = self.chin_y, -0.4 * self.rx, 2.6
        x, y, z, w = (np.asarray(v, dtype=float) for v in (x, y, z, w))
        dx, dy, dz = x - self.cx, y - py0, z - pz0
        ax, ay, az = (np.broadcast_to(np.asarray(v, dtype=float), dx.shape).copy()
                      for v in (nx, ny, nz))
        c, s = np.cos(w * p.roll), np.sin(w * p.roll)
        dx, dy = dx * c - dy * s, dx * s + dy * c
        ax, ay = ax * c - ay * s, ax * s + ay * c
        c, s = np.cos(w * p.pitch), np.sin(w * p.pitch)
        dy, dz = dy * c + dz * s, -dy * s + dz * c
        ay, az = ay * c + az * s, -ay * s + az * c
        c, s = np.cos(w * p.yaw), np.sin(w * p.yaw)
        dx, dz = dx * c + dz * s, -dx * s + dz * c
        az = -ax * s + az * c
        zr = pz0 + dz
        k = (F - z) / (F - zr)
        shade = np.clip(1 + 1.1 * (az - np.asarray(nz, dtype=float)), 0.45, 1.1)
        return self.cx + dx * k, self.cy + (py0 + dy - self.cy) * k, zr, shade

    def deform(self, p: Pose, drop: float) -> tuple[Any, Any, Any, Any]:
        """Every mesh point turned with the head; drop = how far the jaw is open."""
        v = self.v
        return self.turn(p, v[:, 0], v[:, 1] + drop * v[:, 4] - 0.2 * drop * v[:, 5], v[:, 2],
                         v[:, 3], v[:, 6], v[:, 7], v[:, 8])

    def feature(self, p: Pose, x: float, y: float, lift: float = 0.01) -> tuple[float, float]:
        """A feature point (eye, chest light) turned with the head."""
        X, Y, _, _ = self.turn(p, x, y, float(self.depth(x, y)) + lift, float(self.weight(x, y)))
        return float(X), float(Y)


# ---------------------------------------------------------------------------------- drawing
VERT = """
attribute vec3 a_pos; attribute vec2 a_uv; attribute float a_shade;
uniform vec2 u_size; varying vec2 v_uv; varying float v_shade;
void main() {
  gl_Position = vec4(a_pos.x / u_size.x * 2.0 - 1.0, 1.0 - a_pos.y / u_size.y * 2.0,
                     -a_pos.z * 0.25, 1.0);
  v_uv = a_uv; v_shade = a_shade;
}"""
FRAG = """
uniform sampler2D u_t; uniform float u_a; varying vec2 v_uv; varying float v_shade;
void main() {
  vec4 c = texture2D(u_t, v_uv);
  float a = c.a * u_a;
  if (mod(gl_FragCoord.y, 3.0) >= 2.0) a *= 0.16;   // hologram scanlines
  float lit = 0.5 + 0.5 * min(1.0, v_shade);         // lit by how much it faces you
  gl_FragColor = vec4(c.rgb * lit * a, a);           // premultiplied
}"""


def _blue(a: float, light: float = 0) -> QColor:
    return QColor(int(60 + 175 * light), int(180 + 70 * light), 255,
                  int(max(0.0, min(1.0, a)) * 255))


def _eye_color(a: float, light: float, warm: float) -> QColor:
    """Eye light tinted by mood: warm = gold-white, cool = deeper blue."""
    r, g, b = 60 + 175 * light, 180 + 70 * light, 255.0
    warm = max(-1.0, min(1.0, warm))
    if warm >= 0:
        r += (255 - r) * warm * 0.6
        g += (215 - g) * warm * 0.5
        b += (150 - b) * warm * 0.5
    else:
        r *= 1 + warm * 0.5
        g *= 1 + warm * 0.3
    return QColor(int(r), int(g), int(b), int(max(0.0, min(1.0, a)) * 255))


class PhotoFace:
    """The picture, its marked points (from the engine's avatar.info) and its head mesh."""

    def __init__(self, image: QImage, eyes: list[list[float]], mouth: dict[str, float],
                 chest: dict[str, float] | None, aspect: float) -> None:
        self.image = image.convertToFormat(QImage.Format.Format_RGBA8888)
        self.eyes, self.mouth, self.chest, self.aspect = eyes, mouth, chest, aspect
        self.mesh = HeadMesh(eyes, mouth, aspect)
        # build-up: where each point flies in from and when (top first), and how solid the
        # picture is there (no grid lines over empty space)
        n = len(self.mesh.v)
        rnd = np.random.default_rng(5)
        ang, dist = rnd.random(n) * math.tau, 0.25 + rnd.random(n) * 0.55
        self.bx, self.by = np.cos(ang) * dist, np.sin(ang) * dist
        self.delay = 0.6 * self.mesh.uv[:, 1] + 0.25 * rnd.random(n)
        img = self.image
        px = np.frombuffer(img.constBits(), np.uint8, img.sizeInBytes())
        px = px.reshape(img.height(), img.bytesPerLine())
        ix = np.clip((self.mesh.uv[:, 0] * img.width()).astype(int), 0, img.width() - 1)
        iy = np.clip((self.mesh.uv[:, 1] * img.height()).astype(int), 0, img.height() - 1)
        self.solid = px[iy, ix * 4 + 3] / 255.0

    @classmethod
    def from_info(cls, info: dict[str, Any]) -> PhotoFace | None:
        """None when there is no picture or it won't load."""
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
        except (KeyError, TypeError, ValueError, IndexError):
            return None
        if len(eyes) < 2:
            return None
        return cls(img, eyes, mouth, chest, aspect)


class FaceView(QOpenGLWidget):
    """Draws the picture face: OpenGL for the turning head, QPainter for the lights."""

    def __init__(self, face: PhotoFace, life: Life, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        fmt = QSurfaceFormat()
        fmt.setAlphaBufferSize(8)
        fmt.setDepthBufferSize(24)
        fmt.setSamples(4)
        self.setFormat(fmt)
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysStackOnTop, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.face, self.life = face, life
        self.motion = HeadMotion(11)
        self.pose = Pose()
        self.build = 0.0
        self.blink_at, self.blink, self.jaw = 2.5, 0.0, 0.0
        self.was_online = True
        self._cursor: QPointF | None = None
        self._cursor_at = -99.0
        self._prog: QOpenGLShaderProgram | None = None
        self._tex: QOpenGLTexture | None = None
        self._vbo = QOpenGLBuffer(QOpenGLBuffer.Type.VertexBuffer)
        self._vao = QOpenGLVertexArrayObject()
        self.gl_ok = True

    # --- life -------------------------------------------------------------------------------
    def live(self, dt: float) -> None:
        L = self.life
        self.blink_at -= dt
        if self.blink_at <= 0:
            self.blink, self.blink_at = 1.0, 2.2 + self.motion.rnd.random() * 4
        self.blink = max(0.0, self.blink - dt * 7)
        self.jaw += (L.level - self.jaw) * min(1.0, dt * 18)
        if L.online and not self.was_online:
            self.build = 0.0  # back online: he puts himself together again
        self.was_online = L.online
        self.build = min(1.0, self.build + dt / 2.8)
        self.pose = self.motion.update(dt, L.t, L.think, L.flash, self.jaw,
                                       L.flash > 0.05 or L.level > 0.05, self._pointer())

    def _pointer(self) -> tuple[float, float] | None:
        if not self.isVisible():
            return None
        now = QPointF(QCursor.pos())
        if self._cursor is None:
            self._cursor = now
        if (now - self._cursor).manhattanLength() > 3:
            if self.life.t - self._cursor_at > 2.5:
                self.motion.pointer_woke()
            self._cursor, self._cursor_at = now, self.life.t
        me = self.mapToGlobal(QPointF(self.width() / 2, self.height() * 0.38))
        scr = self.screen()
        geo = scr.availableGeometry() if scr is not None else None
        sw = max(500.0, (geo.width() if geo else 1600) * 0.45)
        sh = max(400.0, (geo.height() if geo else 900) * 0.5)
        return ((now.x() - me.x()) / sw, (now.y() - me.y()) / sh)

    # --- OpenGL -----------------------------------------------------------------------------
    def initializeGL(self) -> None:  # noqa: N802
        prog = QOpenGLShaderProgram(self)
        ok = (prog.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Vertex, VERT)
              and prog.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Fragment, FRAG))
        prog.bindAttributeLocation("a_pos", 0)
        prog.bindAttributeLocation("a_uv", 1)
        prog.bindAttributeLocation("a_shade", 2)
        if not ok or not prog.link():
            self.gl_ok = False
            return
        self._prog = prog
        self._vao.create()
        self._vbo.create()
        self._vbo.setUsagePattern(QOpenGLBuffer.UsagePattern.DynamicDraw)
        tex = QOpenGLTexture(self.face.image)
        tex.setMinificationFilter(QOpenGLTexture.Filter.LinearMipMapLinear)
        tex.setMagnificationFilter(QOpenGLTexture.Filter.Linear)
        tex.setWrapMode(QOpenGLTexture.WrapMode.ClampToEdge)
        self._tex = tex

    def paintGL(self) -> None:  # noqa: N802
        f = self.context().functions()
        f.glClearColor(0, 0, 0, 0)
        f.glClear(GL_COLOR_BIT | GL_DEPTH_BIT)
        W, H = self.width(), self.height()
        size = min(W, H)
        if size <= 0 or self._prog is None or self._tex is None:
            return
        face, mesh, pose, L = self.face, self.face.mesh, self.pose, self.life
        t, lv, B = L.t, L.level, self.build
        building = B < 1
        ov = float(_smooth(0.75, 1, B))  # the eye and chest lights come on at the end
        h = size * 0.98 * (1 + 0.008 * math.sin(t * 1.3))
        w = h * face.aspect
        x0, y0 = (W - w) / 2, (H - h) / 2 + 1.5 * math.sin(t * 1.3)
        power = min(1.0, (1.0 if L.online else 0.55) * (0.9 + 0.1 * math.sin(t * 1.3)) + 0.2 * lv)
        drop = self.jaw * 0.032

        X, Y, Z, shade = mesh.deform(pose, drop)
        arrived = np.ones(len(X))
        if building:  # each point flies in from its own direction, top first
            arrived = np.clip((B * 1.35 - face.delay) / 0.45, 0, 1)
            off = (1 - arrived) ** 3
            X = X + off * face.bx * 0.25 * W / h
            Y = Y - off * (face.by * 0.25 + 0.075) * H / h
        sx, sy = x0 + X * h, y0 + Y * h

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if drop > 0.0012 and not building:  # the open mouth, seen through the cut
            self._mouth(p, sx, sy, drop, h)

        tris = mesh.tris
        if building:  # only the triangles whose points have arrived
            t3 = tris.reshape(-1, 3)
            tris = t3[(arrived > 0.04)[t3].all(axis=1)].reshape(-1)
        if len(tris):
            alpha = power * (0.35 + 0.65 * float(_smooth(0.2, 1, B)) if building else 1.0)
            p.beginNativePainting()
            self._draw_mesh(sx, sy, Z, shade, tris, alpha, W, H)
            p.endNativePainting()
        if building:
            self._assembly(p, sx, sy, arrived, B, ov, x0, y0, w, h)
        p.setOpacity(max(0.4, power) * ov)
        self._lights(p, pose, x0, y0, w, h, t, lv)
        p.end()

    def _draw_mesh(self, sx: Any, sy: Any, Z: Any, shade: Any, tris: Any, alpha: float,
                   W: int, H: int) -> None:
        assert self._prog is not None and self._tex is not None
        f = self.context().functions()
        data = np.empty((len(tris), 6), dtype=np.float32)
        data[:, 0], data[:, 1], data[:, 2] = sx[tris], sy[tris], Z[tris]
        data[:, 3:5] = self.face.mesh.uv[tris]
        data[:, 5] = np.minimum(1.0, shade[tris])
        raw = data.tobytes()
        f.glEnable(GL_DEPTH_TEST)
        f.glDepthFunc(GL_LEQUAL)
        f.glClear(GL_DEPTH_BIT)
        f.glEnable(GL_BLEND)
        f.glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_ALPHA)
        prog = self._prog
        prog.bind()
        self._vao.bind()
        self._vbo.bind()
        self._vbo.allocate(raw, len(raw))
        for i in range(3):
            prog.enableAttributeArray(i)
        prog.setAttributeBuffer(0, GL_FLOAT, 0, 3, 24)
        prog.setAttributeBuffer(1, GL_FLOAT, 12, 2, 24)
        prog.setAttributeBuffer(2, GL_FLOAT, 20, 1, 24)
        prog.setUniformValue1f(prog.uniformLocation("u_a"), float(alpha))
        prog.setUniformValue1i(prog.uniformLocation("u_t"), 0)
        prog.setUniformValue(prog.uniformLocation("u_size"), float(W), float(H))
        self._tex.bind(0)
        f.glDrawArrays(GL_TRIANGLES, 0, len(tris))
        self._tex.release()
        self._vbo.release()
        self._vao.release()
        prog.release()
        f.glDisable(GL_DEPTH_TEST)

    def _mouth(self, p: QPainter, sx: Any, sy: Any, drop: float, h: float) -> None:
        mesh = self.face.mesh
        lip = [QPointF(sx[k], sy[k]) for k in mesh.upper_lip] + \
              [QPointF(sx[k], sy[k]) for k in reversed(mesh.lower_lip)]
        path = QPainterPath()
        path.addPolygon(QPolygonF(lip))
        p.fillPath(path, QColor(2, 6, 14, 245))
        mid = lip[len(mesh.upper_lip) // 2]
        r = mesh.mw * h * 0.5
        c = QPointF(mid.x(), mid.y() + drop * h * 0.5)
        g = QRadialGradient(c, r)
        g.setColorAt(0, _blue(0.4 * self.jaw))
        g.setColorAt(1, _blue(0))
        p.fillPath(path, QBrush(g))  # the glow only inside the mouth

    def _lights(self, p: QPainter, pose: Pose, x0: float, y0: float, w: float, h: float,
                t: float, lv: float) -> None:
        face, mesh, L = self.face, self.face.mesh, self.life

        def S(xy: tuple[float, float]) -> QPointF:
            return QPointF(x0 + xy[0] * h, y0 + xy[1] * h)

        p.setPen(Qt.PenStyle.NoPen)
        # eyes: lids when blinking, glow with his voice; the bright core moves where he looks
        lid = min(abs(self.blink * 2 - 1) if self.blink > 0 else 1.0, pose.lid)
        eye_w = w * 0.055
        for ex0, ey0 in face.eyes:
            c = S(mesh.feature(pose, ex0 * face.aspect, ey0))
            if lid < 0.95:
                p.save()
                p.translate(c)
                p.rotate(-math.degrees(pose.roll))
                p.setBrush(QColor(8, 22, 44, 235))
                p.drawEllipse(QPointF(0, 0), eye_w, eye_w * 0.42 * (1 - lid) + 0.4)
                p.restore()
            a = min(1.0, (0.3 + 0.45 * lv + 0.6 * L.flash + 0.12 * math.sin(t * 2.1))
                    * min(1.0, lid) * pose.glow)
            g = QRadialGradient(c, eye_w * 1.8)
            g.setColorAt(0, _eye_color(a * 0.8, 0.6, pose.warm))
            g.setColorAt(0.3, _eye_color(a * 0.5, 0, pose.warm))
            g.setColorAt(1, _eye_color(0, 0, pose.warm))
            p.setBrush(QBrush(g))
            p.drawEllipse(c, eye_w * 1.8, eye_w * 1.8)
            if lid > 0.4:
                pc = QPointF(c.x() + pose.eye_x * eye_w * 0.45,
                             c.y() + pose.eye_y * eye_w * 0.18)
                core = QRadialGradient(pc, eye_w * 0.5)
                core.setColorAt(0, _eye_color(min(1.0, a * 1.1), 1, pose.warm))
                core.setColorAt(1, _eye_color(0, 0.5, pose.warm))
                p.setBrush(QBrush(core))
                p.drawEllipse(pc, eye_w * 0.5, eye_w * 0.5)
        if face.chest:  # chest light pulses with his voice
            ch = face.chest
            c = S(mesh.feature(pose, ch["x"] * face.aspect, ch["y"], 0))
            r = ch["r"] * w
            a = min(1.0, (0.45 + 0.55 * lv + 0.4 * L.flash) * (0.85 + 0.15 * math.sin(t * 2.4)))
            g = QRadialGradient(c, r * 2.6)
            g.setColorAt(0, _blue(a, 1))
            g.setColorAt(0.35, _blue(a * 0.55))
            g.setColorAt(1, _blue(0))
            p.setBrush(QBrush(g))
            p.drawEllipse(c, r * 2.6, r * 2.6)
        # a soft band of light sweeping down the hologram
        band = y0 + ((t * 0.18) % 1.3) * h - h * 0.15
        bg = QLinearGradient(0, band - h * 0.05, 0, band + h * 0.05)
        bg.setColorAt(0, _blue(0))
        bg.setColorAt(0.5, _blue(0.1 + 0.08 * lv))
        bg.setColorAt(1, _blue(0))
        p.drawImage(QPointF(x0, band - h * 0.05), self._band(int(w), int(h * 0.1) + 1, lv))
        if L.think > 0.02:  # thinking: a ring of light circling the head (turns with him)
            c = S(mesh.feature(pose, mesh.cx, mesh.cy - mesh.ry * 0.55, 0))
            rx, ry, a0 = mesh.rx * h * 1.5, mesh.rx * h * 0.25, t * 2.2
            pts = [QPointF(c.x() + rx * math.cos(a0 + 1.5 * k / 16),
                           c.y() + ry * math.sin(a0 + 1.5 * k / 16)) for k in range(17)]
            p.save()
            p.translate(c)
            p.rotate(-math.degrees(pose.roll))
            p.translate(-c)
            p.setPen(QPen(_blue(0.7 * L.think), 2.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPolyline(QPolygonF(pts))
            p.restore()

    def _band(self, bw: int, bh: int, lv: float) -> QImage:
        """The sweeping band: bright in the middle, fading to nothing at the top, bottom and
        sides (the Windows app's soft mask). Painting over OpenGL ignores clipping, so it is
        made as a small image."""
        img = QImage(max(1, bw), max(1, bh), QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        q = QPainter(img)
        g = QLinearGradient(0, 0, 0, bh)
        g.setColorAt(0, _blue(0))
        g.setColorAt(0.5, _blue(0.1 + 0.08 * lv))
        g.setColorAt(1, _blue(0))
        q.fillRect(img.rect(), g)
        q.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        side = QLinearGradient(0, 0, bw, 0)
        for at, a in ((0, 0), (0.25, 255), (0.75, 255), (1, 0)):
            side.setColorAt(at, QColor(0, 0, 0, a))
        q.fillRect(img.rect(), side)
        q.end()
        return img

    def _assembly(self, p: QPainter, sx: Any, sy: Any, arrived: Any, B: float, ov: float,
                  x0: float, y0: float, w: float, h: float) -> None:
        """Glowing grid lines on the points that are arriving, and a scan line sweeping down."""
        lit = self.face.solid * np.sin(np.pi * arrived)
        n = NC + 1
        grid = (NR + 1) * n
        ids = np.arange(grid)
        across = ids[(ids % n) < NC]
        down = ids[: grid - n]
        levels: list[list[QLineF]] = [[] for _ in range(6)]
        for a_ids, b_ids in ((across, across + 1), (down, down + n)):
            al = np.minimum(lit[a_ids], lit[b_ids])
            keep = al >= 0.05
            for a, b, v in zip(a_ids[keep], b_ids[keep], al[keep], strict=True):
                levels[min(5, int(v * 6))].append(QLineF(sx[a], sy[a], sx[b], sy[b]))
        for i, lines in enumerate(levels):
            if lines:
                p.setPen(QPen(QColor(110, 215, 255, int(255 * 0.55 * (i + 0.5) / 6)), 1))
                p.drawLines(lines)
        fy = y0 + max(0.0, min(1.0, (B * 1.35 - 0.35) / 0.6)) * h
        g = QLinearGradient(0, fy - 14, 0, fy + 14)
        g.setColorAt(0, QColor(120, 220, 255, 0))
        g.setColorAt(0.5, QColor(170, 235, 255, int(255 * 0.55 * (1 - ov))))
        g.setColorAt(1, QColor(120, 220, 255, 0))
        p.fillRect(QRectF(x0, fy - 14, w, 28), g)
