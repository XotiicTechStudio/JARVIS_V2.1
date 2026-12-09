"""The startup sequence: a frameless boot screen with a reactor that powers up, a checklist
that ticks ONLY when each real start-up step finishes, original sounds (see tools/make_sounds.py)
and a fade into the app. Click or Esc speeds it up; reduced motion keeps it calm and short."""

from __future__ import annotations

import asyncio
import math
import time
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import (
    QColor,
    QFont,
    QGuiApplication,
    QKeyEvent,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget

from jarvis import MAKER, WEBSITE, __version__
from jarvis.ui import theme
from jarvis.ui.uiprefs import UiPrefs

SOUNDS = Path(__file__).resolve().parents[1] / "assets" / "sounds"
STEPS: tuple[tuple[str, str], ...] = (
    ("core", "Initializing core systems"),
    ("audit", "Verifying audit chain"),
    ("ai", "Connecting AI model"),
    ("memory", "Loading memory"),
    ("agents", "Starting agent network"),
    ("monitor", "Starting system monitor"),
    ("health", "Running health checks"),
)
INTRO_S = 1.5
REVEAL_S = 0.32


@dataclass
class StepLine:
    key: str
    text: str
    ok: bool = True
    shown_at: float | None = None  # when it was ticked on screen


def ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


class Sound:
    """Plays one WAV via QtMultimedia if it is available; silently does nothing if not."""

    def __init__(self, name: str, volume: float, custom_dir: Path | None = None) -> None:
        self.effect = None
        try:
            from PySide6.QtMultimedia import QSoundEffect
        except ImportError:  # pragma: no cover - multimedia missing
            return
        custom = custom_dir / f"{name}.wav" if custom_dir else None
        path = custom if custom is not None and custom.is_file() else SOUNDS / f"{name}.wav"
        if path.exists():
            self.effect = QSoundEffect()
            self.effect.setSource(QUrl.fromLocalFile(str(path)))
            self.effect.setVolume(volume)

    def play(self) -> None:
        if self.effect is not None:
            self.effect.play()


class BootScreen(QWidget):
    def __init__(self, prefs: UiPrefs | None = None, sounds_dir: Path | None = None) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.prefs = prefs or UiPrefs()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("JARVIS starting")
        self.resize(1120, 680)
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            self.move(geo.center().x() - self.width() // 2, geo.center().y() - self.height() // 2)
        self.lines = [StepLine(k, label) for k, label in STEPS]
        self.queue: list[tuple[str, str, bool]] = []
        self.started = time.monotonic()
        self.fast = False
        self.done = False
        self.status = "Starting…"
        self.shown_progress = 0.0
        self.fade = 0.0
        vol = self.prefs.volume / 100
        # The user's own WAVs in data/sounds (same names) replace the built-in ones.
        sd = sounds_dir
        self.snd_power = Sound("power_on", vol, sd) if self.prefs.boot_sound else None
        self.snd_tick = Sound("tick", vol * 0.8, sd) if self.prefs.step_sound else None
        self.snd_ready = Sound("ready", vol, sd) if self.prefs.ready_sound else None
        self._last_reveal = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._frame)
        self._timer.start(16)

    # --- public API -------------------------------------------------------------------
    def start(self) -> None:
        self.started = time.monotonic()
        self.setWindowOpacity(0.0)
        self.show()
        if self.snd_power:
            self.snd_power.play()

    def step(self, key: str, text: str, ok: bool = True) -> None:
        """Called by start-up as each real step finishes (see services.start_services)."""
        self.queue.append((key, text, ok))

    @property
    def revealed(self) -> int:
        return sum(1 for line in self.lines if line.shown_at is not None)

    async def finish(self, welcome: str = "Welcome back, sir.") -> None:
        """Wait for every step to be shown, play the ready chime, then fade out and close."""
        while self.queue or self.elapsed() < self._intro():
            await asyncio.sleep(0.02)
        for line in self.lines:  # steps start-up never reported (shouldn't happen) are marked
            if line.shown_at is None:
                line.shown_at, line.ok = self.elapsed(), False
        await asyncio.sleep(0.05 if self.fast else 0.35)
        self.done = True
        self.status = welcome
        if self.snd_ready:
            self.snd_ready.play()
        await asyncio.sleep(0.15 if self.fast or self.prefs.reduced_motion else 1.0)
        steps = 8 if self.prefs.reduced_motion or self.fast else 22
        for i in range(steps):
            self.fade = (i + 1) / steps
            self.setWindowOpacity(1.0 - self.fade)
            await asyncio.sleep(0.018)
        self._timer.stop()
        self.hide()  # hide, not close: closing the only window would quit the app
        self.deleteLater()

    def fail(self, message: str) -> None:
        self.status = message
        self.update()

    # --- timing -----------------------------------------------------------------------
    def elapsed(self) -> float:
        return time.monotonic() - self.started

    def _intro(self) -> float:
        return 0.2 if self.fast or self.prefs.reduced_motion else INTRO_S

    def _frame(self) -> None:
        now = self.elapsed()
        if self.fade == 0.0:
            self.setWindowOpacity(min(1.0, now / (0.12 if self.prefs.reduced_motion else 0.35)))
        interval = 0.05 if self.fast else REVEAL_S
        if self.queue and now >= self._intro() * 0.6 and now - self._last_reveal >= interval:
            key, text, ok = self.queue.pop(0)
            line = next((ln for ln in self.lines if ln.key == key), None)
            if line is None:
                line = StepLine(key, text)
                self.lines.append(line)
            line.text, line.ok, line.shown_at = text, ok, now
            self.status = text
            self._last_reveal = now
            if self.snd_tick:
                self.snd_tick.play()
        target = 1.0 if self.done else 0.92 * self.revealed / max(1, len(self.lines))
        self.shown_progress += (target - self.shown_progress) * 0.12
        if self.done and self.shown_progress > 0.995:
            self.shown_progress = 1.0
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.fast = True

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Space, Qt.Key.Key_Return):
            self.fast = True

    # --- painting ---------------------------------------------------------------------
    def paintEvent(self, event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        t = self.elapsed()
        calm = self.prefs.reduced_motion
        power = 1.0 if calm else ease(t / INTRO_S)

        # See-through: no panel, just a soft dark halo so text stays readable over any
        # wallpaper; it fades to fully transparent at the edges.
        cx, cy = w / 2, 205.0
        k = 1.0 - self.fade
        halo = QRadialGradient(QPointF(w / 2, h * 0.52), w * 0.5)
        halo.setColorAt(0.0, QColor(3, 8, 16, round(205 * k)))
        halo.setColorAt(0.62, QColor(3, 8, 16, round(150 * k)))
        halo.setColorAt(1.0, QColor(3, 8, 16, 0))
        p.fillRect(self.rect(), halo)
        glow = QRadialGradient(QPointF(cx, cy), 260)
        glow.setColorAt(0, QColor(31, 120, 240, round(80 * power * k)))
        glow.setColorAt(1, QColor(31, 120, 240, 0))
        p.fillRect(self.rect(), glow)
        self._reactor(p, cx, cy, t, power, calm)
        self._title(p, w, t, calm)
        self._checklist(p, w, t, calm)
        self._progress(p, w)
        self._footer(p, w, h)
        p.end()

    def _reactor(self, p: QPainter, cx: float, cy: float, t: float, power: float,
                 calm: bool) -> None:
        spin = 0.0 if calm else t
        accent = QColor(theme.ACCENT)

        def col(alpha: float) -> QColor:
            c = QColor(accent)
            c.setAlphaF(max(0.0, min(1.0, alpha * power)))
            return c

        # outer tick ring
        for i in range(90):
            a = math.radians(i * 4 + spin * 6)
            r1, r2 = (150, 160) if i % 5 == 0 else (153, 158)
            p.setPen(QPen(col(0.55 if i % 5 == 0 else 0.25), 1.3))
            p.drawLine(QPointF(cx + r1 * math.cos(a), cy + r1 * math.sin(a)),
                       QPointF(cx + r2 * math.cos(a), cy + r2 * math.sin(a)))
        # progress arc
        prog = QPen(col(0.95), 2.4)
        prog.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(prog)
        p.drawArc(QRectF(cx - 142, cy - 142, 284, 284), 90 * 16,
                  -round(self.shown_progress * 360 * 16))
        # segmented arcs, counter-rotating
        seg = QPen(col(0.85), 5)
        seg.setCapStyle(Qt.PenCapStyle.FlatCap)
        p.setPen(seg)
        for k in range(3):
            start = k * 120 - spin * 14
            p.drawArc(QRectF(cx - 124, cy - 124, 248, 248), round(start * 16), 62 * 16)
        # dashed ring
        dash = QPen(col(0.5), 1.2)
        dash.setDashPattern([4, 5])
        p.setPen(dash)
        p.drawEllipse(QPointF(cx, cy), 100, 100)
        # coils
        p.setPen(QPen(col(0.9), 1.6))
        for i in range(10):
            a = i * 36 + spin * 9
            p.save()
            p.translate(cx, cy)
            p.rotate(a)
            p.drawRoundedRect(QRectF(66, -7, 16, 14), 2, 2)
            p.restore()
        # core
        pulse = 1.0 if calm else 0.88 + 0.12 * math.sin(t * 2.4)
        core = QRadialGradient(QPointF(cx, cy), 46)
        core.setColorAt(0.0, QColor(255, 255, 255, round(235 * power)))
        core.setColorAt(0.35, QColor(140, 225, 255, round(200 * power * pulse)))
        core.setColorAt(1.0, QColor(31, 120, 240, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(core)
        p.drawEllipse(QPointF(cx, cy), 46, 46)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(col(0.9), 1.5))
        p.drawEllipse(QPointF(cx, cy), 30, 30)

    def _title(self, p: QPainter, w: int, t: float, calm: bool) -> None:
        k = 1.0 if calm else ease((t - 0.5) / 1.0)
        f = QFont(theme.heading_family())
        f.setPixelSize(50)
        f.setWeight(QFont.Weight.DemiBold)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 6 + 18 * (1 - k))
        p.setFont(f)
        c = QColor(theme.TEXT)
        c.setAlphaF(k)
        p.setPen(c)
        p.drawText(QRectF(0, 340, w, 64), Qt.AlignmentFlag.AlignCenter, "J.A.R.V.I.S.")
        f2 = QFont(theme.body_family())
        f2.setPixelSize(16)
        f2.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.5)
        p.setFont(f2)
        c2 = QColor(theme.TEXT_2)
        c2.setAlphaF(1.0 if calm else ease((t - 0.9) / 0.8))
        p.setPen(c2)
        p.drawText(QRectF(0, 400, w, 24), Qt.AlignmentFlag.AlignCenter,
                   "Just A Rather Very Intelligent System")

    def _checklist(self, p: QPainter, w: int, t: float, calm: bool) -> None:
        f = QFont(theme.body_family())
        f.setPixelSize(14)
        p.setFont(f)
        col_x = (w / 2 - 330, w / 2 + 40)
        for i, line in enumerate(self.lines):
            x = col_x[0 if i < 4 else 1]
            y = 452 + (i % 4) * 27
            shown = line.shown_at is not None
            k = 1.0 if calm or not shown else ease((t - (line.shown_at or 0)) / 0.25)
            cx, cy = x + 9, y + 9
            if shown:
                color = QColor(theme.ACCENT if line.ok else theme.WARN)
                p.setPen(Qt.PenStyle.NoPen)
                fill = QColor(color)
                fill.setAlphaF(0.9 * k)
                p.setBrush(fill)
                p.drawEllipse(QPointF(cx, cy), 8 * (0.6 + 0.4 * k), 8 * (0.6 + 0.4 * k))
                p.setBrush(Qt.BrushStyle.NoBrush)
                mark = QPen(QColor("#04101f"), 2)
                mark.setCapStyle(Qt.PenCapStyle.RoundCap)
                p.setPen(mark)
                if line.ok:
                    p.drawPolyline([QPointF(cx - 3.5, cy), QPointF(cx - 1, cy + 2.6),
                                    QPointF(cx + 3.8, cy - 2.8)])
                else:
                    p.drawLine(QPointF(cx, cy - 4), QPointF(cx, cy + 1))
                    p.drawPoint(QPointF(cx, cy + 3.6))
                tc = QColor(theme.TEXT if line.ok else theme.WARN)
            else:
                p.setPen(QPen(QColor(theme.BORDER_STRONG), 1.4))
                p.drawEllipse(QPointF(cx, cy), 7.5, 7.5)
                tc = QColor(theme.MUTED)
            tc.setAlphaF(0.45 + 0.55 * k if shown else 0.8)
            p.setPen(tc)
            p.drawText(QRectF(x + 28 - (1 - k) * 8, y - 2, 300, 22),
                       Qt.AlignmentFlag.AlignVCenter, line.text)

    def _progress(self, p: QPainter, w: int) -> None:
        bw, y = 540.0, 584.0
        x = (w - bw) / 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.SURFACE_2))
        p.drawRoundedRect(QRectF(x, y, bw, 6), 3, 3)
        grad = QLinearGradient(x, 0, x + bw, 0)
        grad.setColorAt(0, QColor(theme.ACCENT_2))
        grad.setColorAt(1, QColor(theme.ACCENT))
        p.setBrush(grad)
        p.drawRoundedRect(QRectF(x, y, bw * self.shown_progress, 6), 3, 3)
        f = QFont(theme.body_family())
        f.setPixelSize(13)
        p.setFont(f)
        p.setPen(QColor(theme.TEXT_2))
        p.drawText(QRectF(x + bw + 12, y - 8, 60, 22), Qt.AlignmentFlag.AlignVCenter,
                   f"{round(self.shown_progress * 100)}%")
        p.setPen(QColor(theme.TEXT if self.done else theme.TEXT_2))
        f.setPixelSize(14)
        p.setFont(f)
        p.drawText(QRectF(0, y + 16, w, 24), Qt.AlignmentFlag.AlignCenter, self.status)

    def _footer(self, p: QPainter, w: int, h: int) -> None:
        f = QFont(theme.body_family())
        f.setPixelSize(11)
        p.setFont(f)
        p.setPen(QColor(theme.MUTED))
        p.drawText(QRectF(w / 2 - 320, h - 40, 300, 20), Qt.AlignmentFlag.AlignVCenter,
                   f"v{__version__} · runs locally")
        p.drawText(QRectF(w / 2 + 20, h - 40, 300, 20),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                   f"{MAKER} · {WEBSITE.removeprefix('https://')}")
