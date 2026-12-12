"""JARVIS Live: a small live stream (bottom-right) while he works, the same as the Windows one.

Every real step is a scene on a 16:9 screen: the search typed into a search bar, the real
results, real screenshots of the pages he opens scrolling like video (live.shot) and any other
tool he uses. Captions show what he is saying. No events, no scenes: nothing is staged.
"""

from __future__ import annotations

import base64
import math
import re
import time
from typing import Any
from urllib.parse import quote_plus

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from jarvis.qtapp.chat import tool_label

PRE = "data:image/png;base64,"
SCREEN_W, SCREEN_H = 496, 279
ACCENT = QColor("#ff4d63")
INK = QColor(32, 33, 36)  # text on the white web pages
RESULT_RE = re.compile(r"^\s*(\d+)\.\s+(.+)\n\s+(\S+)\n\s+(.*)$", re.MULTILINE)


def parse_results(text: str, limit: int = 6) -> list[tuple[str, str, str]]:
    """(title, url, snippet) for each numbered web_search result."""
    return [(m[2], m[3], m[4]) for m in RESULT_RE.finditer(text.replace("\r\n", "\n"))][:limit]


def search_url(query: str) -> str:
    """The address the search really goes to (shown in the stream's address bar)."""
    return "https://html.duckduckgo.com/html/?q=" + quote_plus(query)


class Screen(QWidget):
    """The stream's screen: paints the current scene, animated at ~30 fps while visible."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(SCREEN_W, SCREEN_H)
        self.kind = "standby"
        self.text = ""          # query / tool label
        self.sub = ""           # tool argument
        self.result = ""        # tool result text
        self.results: list[tuple[str, str, str]] = []
        self.page = QPixmap()
        self.tag = ""
        self.t0 = time.monotonic()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.update)

    def set_scene(self, kind: str, **kw: Any) -> None:
        self.kind = kind
        self.text = str(kw.get("text", ""))
        self.sub = str(kw.get("sub", ""))
        self.result = str(kw.get("result", ""))
        self.results = list(kw.get("results", []))
        self.page = kw.get("page", QPixmap())
        self.tag = str(kw.get("tag", ""))
        self.t0 = time.monotonic()
        self._timer.start(33)
        self.update()

    def stop(self) -> None:
        self._timer.stop()

    def elapsed(self) -> float:
        return time.monotonic() - self.t0

    def paintEvent(self, _e: Any) -> None:  # noqa: N802 (Qt name)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(11, 16, 28))
        t = self.elapsed()
        getattr(self, "_paint_" + self.kind, self._paint_standby)(p, t)
        if t < 0.26:  # a quick flash, like a cut in a stream
            c = QColor(ACCENT)
            c.setAlphaF(0.3 * (1 - t / 0.26))
            p.fillRect(self.rect(), c)
        p.end()

    def _center(self, p: QPainter, y: float, text: str, size: float, color: QColor,
                bold: bool = False) -> None:
        f = QFont()
        f.setPointSizeF(size)
        f.setBold(bold)
        p.setFont(f)
        p.setPen(color)
        p.drawText(QRectF(10, y, SCREEN_W - 20, size * 2.2), Qt.AlignmentFlag.AlignCenter,
                   p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, SCREEN_W - 30))

    def _scan(self, p: QPainter, y: float, t: float) -> None:
        x0 = (SCREEN_W - 300) / 2
        dim = QColor(ACCENT)
        dim.setAlphaF(0.2)
        p.fillRect(QRectF(x0, y, 300, 3), dim)
        x = x0 - 70 + ((t / 1.1) % 1) * 370
        p.fillRect(QRectF(max(x0, x), y, max(0, min(x + 70, x0 + 300) - max(x0, x)), 3), ACCENT)

    def _paint_standby(self, p: QPainter, _t: float) -> None:
        self._center(p, SCREEN_H / 2 - 14, "Standing by", 11, QColor(138, 150, 170))

    def _paint_search(self, p: QPainter, t: float) -> None:
        p.fillRect(self.rect(), QColor("white"))  # a real-looking search page
        self._center(p, 62, "Search", 20, INK)
        box = QRectF(48, 108, SCREEN_W - 96, 42)
        p.setPen(QPen(QColor(223, 225, 229), 1))
        p.setBrush(QColor("white"))
        p.drawRoundedRect(box, 20, 20)
        typed = self.text[: int(t / 0.035)]
        f = QFont()
        f.setPointSizeF(11.5)
        p.setFont(f)
        p.setPen(ACCENT)
        p.drawText(QRectF(box.left() + 14, box.top(), 20, box.height()),
                   Qt.AlignmentFlag.AlignVCenter, "⌕")
        p.setPen(INK)
        shown = p.fontMetrics().elidedText(typed, Qt.TextElideMode.ElideLeft, int(box.width() - 60))
        p.drawText(QRectF(box.left() + 38, box.top(), box.width() - 50, box.height()),
                   Qt.AlignmentFlag.AlignVCenter, shown)
        if int(t * 2) % 2 == 0:  # caret
            cx = box.left() + 40 + p.fontMetrics().horizontalAdvance(shown)
            p.fillRect(QRectF(cx, box.top() + 12, 2, 18), ACCENT)
        self._scan(p, 168, t)

    def _paint_results(self, p: QPainter, t: float) -> None:
        p.fillRect(self.rect(), QColor("white"))  # a real-looking results page
        f = QFont()
        f.setPointSizeF(9)
        p.setFont(f)
        p.setPen(QPen(QColor(223, 225, 229), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(14, 6, 300, 24), 12, 12)
        p.setPen(INK)
        p.drawText(QRectF(26, 6, 280, 24), Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText("⌕  " + self.text, Qt.TextElideMode.ElideRight, 280))
        f.setPointSizeF(8)
        p.setFont(f)
        p.setPen(QColor(95, 99, 104))
        p.drawText(QRectF(18, 34, SCREEN_W, 14), Qt.AlignmentFlag.AlignLeft,
                   "All     News     Images     Videos")
        if not self.results:
            p.setPen(QColor(77, 81, 86))
            p.drawText(QRectF(14, 54, SCREEN_W - 28, SCREEN_H - 60),
                       Qt.TextFlag.TextWordWrap, self.result[:400])
            return
        y = 54.0
        for i, (title, url, snip) in enumerate(self.results):
            a = max(0.0, min(1.0, (t - 0.09 * i) / 0.26))  # cards fade in one after another
            if a <= 0:
                break
            p.setOpacity(a)
            dy = 8 * (1 - a)
            for text, size, color, bold, h in ((title, 10, QColor(26, 13, 171), False, 17),
                                               (url, 8, QColor(13, 101, 45), False, 14),
                                               (snip, 8.5, QColor(77, 81, 86), False, 15)):
                if not text:
                    continue
                f.setPointSizeF(size)
                f.setBold(bold)
                p.setFont(f)
                p.setPen(color)
                p.drawText(QRectF(14, y + dy, SCREEN_W - 28, h), Qt.AlignmentFlag.AlignLeft,
                           p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight,
                                                      SCREEN_W - 28))
                y += h
            y += 6
            if y > SCREEN_H - 20:
                break
        p.setOpacity(1)

    def _paint_shot(self, p: QPainter, t: float) -> None:
        if self.page.isNull():
            return
        travel = max(0, self.page.height() - SCREEN_H)
        dur = max(4.0, travel / 40)
        y = travel * max(0.0, min(1.0, (t - 0.9) / dur))
        p.drawPixmap(0, 0, self.page, 0, int(y), SCREEN_W, SCREEN_H)
        line = QColor(ACCENT)
        line.setAlphaF(0.13)
        p.fillRect(QRectF(0, SCREEN_H * 0.42, SCREEN_W, 22), line)
        # a cursor drifting across the lines he reads
        cx = SCREEN_W * (0.45 + 0.33 * math.sin(t * 1.65))
        cy = SCREEN_H * (0.44 + 0.06 * math.sin(t * 0.95))
        arrow = QPainterPath()
        for i, (x, yy) in enumerate(((0, 0), (0, 16), (4, 12), (7, 19), (9.5, 18), (6.5, 11),
                                     (12, 11))):
            (arrow.moveTo if i == 0 else arrow.lineTo)(cx + x, cy + yy)
        arrow.closeSubpath()
        p.setPen(QPen(QColor("black"), 1))
        p.setBrush(QColor("white"))
        p.drawPath(arrow)
        f = QFont()
        f.setPointSizeF(7.5)
        p.setFont(f)
        w = min(SCREEN_W - 16, p.fontMetrics().horizontalAdvance(self.tag) + 12)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 200))
        p.drawRoundedRect(QRectF(8, SCREEN_H - 26, w, 18), 4, 4)
        p.setPen(QColor("white"))
        p.drawText(QRectF(14, SCREEN_H - 26, w - 8, 18), Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(self.tag, Qt.TextElideMode.ElideRight, int(w - 10)))

    def _paint_tool(self, p: QPainter, t: float) -> None:
        cx, top = SCREEN_W / 2, 50 if self.result else 80
        pen = QPen(ACCENT, 3)
        pen.setDashPattern([2, 1.4])
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.save()
        p.translate(cx, top + 23)
        if not self.result:
            p.rotate((t * 180) % 360)
        p.drawEllipse(QRectF(-23, -23, 46, 46))
        p.restore()
        self._center(p, top + 54, self.text, 11.5, QColor("white"), bold=True)
        if self.sub:
            self._center(p, top + 80, self.sub, 8.5, QColor(138, 150, 170))
        if self.result:
            f = QFont("Menlo")
            f.setStyleHint(QFont.StyleHint.Monospace)
            f.setPointSizeF(8)
            p.setFont(f)
            p.setPen(QColor(184, 192, 204))
            text = self.result[:500] + ("…" if len(self.result) > 500 else "")
            p.drawText(QRectF(20, top + 104, SCREEN_W - 40, SCREEN_H - top - 110),
                       Qt.TextFlag.TextWordWrap, text)


class LivePopup(QWidget):
    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedWidth(SCREEN_W + 24)
        self.setObjectName("live")
        self.setWindowTitle("JARVIS Live")
        self.setStyleSheet("QWidget#live { background: rgba(6,9,18,244); border: 1px solid "
                           "#ff4d63; border-radius: 12px; } QLabel { background: transparent; "
                           "color: white; } QWidget#bar { background: #121826; "
                           "border-top-left-radius: 8px; border-top-right-radius: 8px; }")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 9, 12, 10)
        lay.setSpacing(6)
        head = QHBoxLayout()
        self.onair = QLabel("● LIVE")
        self.onair.setStyleSheet("background: #e8102c; color: white; font-weight: 700; "
                                 "font-size: 10px; padding: 1px 7px; border-radius: 4px;")
        self.now = QLabel()
        self.now.setStyleSheet("font-size: 13px; font-weight: 600;")
        self.clock = QLabel("REC 00:00")
        self.clock.setStyleSheet("color: #ff4d5e; font: bold 11px monospace;")
        close = QPushButton("×")
        close.setFixedSize(22, 22)
        close.setFlat(True)
        close.setStyleSheet("color: white; border: none; font-size: 15px;")
        close.setToolTip("Hide until JARVIS restarts")
        close.clicked.connect(self._snooze)
        head.addWidget(self.onair)
        head.addWidget(self.now, 1)
        head.addWidget(self.clock)
        head.addWidget(close)
        lay.addLayout(head)
        bar = QWidget()
        bar.setObjectName("bar")
        bar.setFixedHeight(24)
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(8, 3, 8, 3)
        dots = QLabel("<span style='color:#ff5f57'>●</span> <span style='color:#febc2e'>●"
                      "</span> <span style='color:#28c840'>●</span>")
        dots.setStyleSheet("font-size: 9px;")
        self.url = QLabel("jarvis://standby")
        self.url.setStyleSheet("background: #1c2436; border-radius: 9px; padding: 0 9px; "
                               "color: #c8d0dc; font-size: 11px;")
        bl.addWidget(dots)
        bl.addWidget(self.url, 1)
        frame = QVBoxLayout()
        frame.setSpacing(0)
        frame.addWidget(bar)
        self.stage = Screen()
        frame.addWidget(self.stage)
        lay.addLayout(frame)
        self.caption = QLabel()
        self.caption.setWordWrap(True)
        self.caption.setStyleSheet("background: rgba(0,0,0,176); border-radius: 6px; "
                                   "padding: 4px 8px; font-size: 12px;")
        self.caption.hide()
        self.steps = QLabel()
        self.steps.setStyleSheet("font-size: 11px; color: #b8c0cc;")
        lay.addWidget(self.caption)
        lay.addWidget(self.steps)
        self._lines: list[str] = []
        self._said = ""
        self._args: dict[str, Any] = {}
        self._snoozed = False
        self._rec = time.monotonic()
        self._tick = QTimer(self)
        self._tick.timeout.connect(self._clock)
        self._blink = QTimer(self)
        self._blink.timeout.connect(lambda: self.onair.setVisible(not self.onair.isVisible()))
        self._hide = QTimer(self)
        self._hide.setSingleShot(True)
        self._hide.timeout.connect(self._finish)

    def _clock(self) -> None:
        s = int(time.monotonic() - self._rec)
        self.clock.setText(f"REC {s // 60:02d}:{s % 60:02d}")

    def _finish(self) -> None:
        self._tick.stop()
        self._blink.stop()
        self.stage.stop()
        self.hide()

    def _snooze(self) -> None:
        self._snoozed = True
        self._finish()

    def _place(self) -> None:
        self.adjustSize()
        scr = QGuiApplication.primaryScreen()
        if scr is not None:
            g = scr.availableGeometry()
            self.move(g.right() - self.width() - 16, g.bottom() - self.height() - 16)

    def _step(self, text: str) -> None:
        self._lines.insert(0, f"{time.strftime('%H:%M:%S')}  {text}")
        del self._lines[4:]
        self.steps.setText("\n".join(line[:80] for line in self._lines))

    def _wake(self) -> None:
        self._hide.stop()
        if not self.isVisible():
            self._rec = time.monotonic()
            self._lines.clear()
            self._said = ""
            self.caption.hide()
            self.onair.show()
            self._tick.start(500)
            self._blink.start(800)
            self.show()
        self._place()

    def _scene(self, kind: str, url: str, **kw: Any) -> None:
        self.stage.set_scene(kind, **kw)
        self.url.setText(url[:90])

    def on_event(self, name: str, d: Any) -> None:
        if self._snoozed or not isinstance(d, dict):
            return
        if name in ("chat.tool", "voice.tool"):
            tool, label = d.get("tool"), tool_label(d.get("tool"))
            if d.get("state") == "running":
                raw = d.get("args")
                self._args = raw if isinstance(raw, dict) else {}
                a = self._args
                arg = str(a.get("query") or a.get("url") or next(iter(a.values()), ""))
                self.now.setText(label + "…")
                self._step(label + (": " + arg if arg else ""))
                if tool == "web_search":
                    self._scene("search", search_url(arg), text=arg)
                elif tool in ("read_webpage", "open_website"):
                    self._scene("tool", arg, text="Opening the page", sub=arg)
                else:
                    self._scene("tool", "tool: " + label, text=label, sub=arg)
                self._wake()
            elif d.get("state") == "done" and self.isVisible():
                a = self._args
                arg = str(a.get("query") or a.get("url") or next(iter(a.values()), ""))
                result = str(d.get("result") or "")
                if tool == "web_search":
                    self._scene("results", search_url(arg), text=arg, result=result,
                                results=parse_results(result))
                elif tool not in ("read_webpage", "open_website"):
                    self._scene("tool", "tool: " + label, text=label, sub=arg, result=result)
                self.now.setText("Thinking…")
        elif name == "live.shot" and self.isVisible():
            img = str(d.get("image") or "")
            if not img.startswith(PRE):
                return
            px = QPixmap()
            if not px.loadFromData(base64.b64decode(img[len(PRE):])):
                return
            page = px.scaledToWidth(SCREEN_W, Qt.TransformationMode.SmoothTransformation)
            url = str(d.get("url") or "")
            search = d.get("kind") == "search"
            self._scene("shot", url, page=page,
                        tag="LIVE · search results" if search else "LIVE · " + url)
            self._step("Looking at the results" if search else "Reading " + url)
        elif name in ("chat.chunk", "voice.chunk") and self.isVisible():
            self._said += str(d.get("text") or "")
            s = " ".join(self._said.split())
            self.caption.setText("…" + s[-150:] if len(s) > 150 else s)
            self.caption.setVisible(bool(s))
            self._place()
        elif name in ("chat.done", "chat.error", "voice.done") and self.isVisible():
            self.now.setText("Done")
            self._hide.start(8000)
