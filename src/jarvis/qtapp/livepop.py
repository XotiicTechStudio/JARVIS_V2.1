"""JARVIS Live: the small pop-up (bottom-right) that shows what he is doing while he works,
with a real picture of the page he is on (live.shot). Same as the Windows one."""

from __future__ import annotations

import base64
import time
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication, QPixmap
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from jarvis.qtapp.chat import tool_label

PRE = "data:image/png;base64,"


class LivePopup(QWidget):
    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedWidth(380)
        self.setObjectName("live")
        self.setStyleSheet("QWidget#live { background: rgba(8,12,22,240); border: 1px solid "
                           "#ff4d63; border-radius: 12px; } QLabel { background: transparent; "
                           "color: white; }")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 12)
        head = QLabel("<b style='color:#ff4d63'>● LIVE</b>&nbsp;&nbsp;JARVIS is working")
        close = QPushButton("×", self)
        close.setFixedSize(22, 22)
        close.setFlat(True)
        close.setToolTip("Hide until JARVIS restarts")
        close.clicked.connect(self._snooze)
        close.move(380 - 34, 8)
        self.what = QLabel()
        self.what.setStyleSheet("font-size: 14px; font-weight: 600;")
        self.arg = QLabel()
        self.arg.setStyleSheet("color: #c8d0dc; font-size: 12px;")
        self.shot = QLabel()
        self.shot.setFixedHeight(200)
        self.shot.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.shot.hide()
        self.steps = QLabel()
        self.steps.setStyleSheet("font-size: 11px; color: #aab;")
        for w in (head, self.what, self.arg, self.shot, self.steps):
            lay.addWidget(w)
        close.raise_()
        self._lines: list[str] = []
        self._snoozed = False
        self._page = QPixmap()
        self._y = 0.0
        self._pan = QTimer(self)
        self._pan.timeout.connect(self._scroll)
        self._hide = QTimer(self)
        self._hide.setSingleShot(True)
        self._hide.timeout.connect(self.hide)

    def _scroll(self) -> None:
        if self._page.isNull() or not self.isVisible():
            self._pan.stop()
            return
        self._y += 1.5
        top = int(min(max(0.0, self._y), max(0, self._page.height() - 200)))
        self.shot.setPixmap(self._page.copy(0, top, self._page.width(), 200))

    def _snooze(self) -> None:
        self._snoozed = True
        self.hide()

    def _place(self) -> None:
        self.adjustSize()
        scr = QGuiApplication.primaryScreen()
        if scr is not None:
            g = scr.availableGeometry()
            self.move(g.right() - self.width() - 16, g.bottom() - self.height() - 16)

    def on_event(self, name: str, d: Any) -> None:
        if self._snoozed or not isinstance(d, dict):
            return
        if name in ("chat.tool", "voice.tool") and d.get("state") == "running":
            raw = d.get("args")
            args: dict[str, Any] = raw if isinstance(raw, dict) else {}
            arg = str(args.get("query") or args.get("url") or next(iter(args.values()), ""))
            self.what.setText(tool_label(d.get("tool")) + "…")
            self.arg.setText(arg[:90])
            if d.get("tool") not in ("read_webpage", "open_website"):
                self.shot.hide()
            self._lines.insert(0, f"{time.strftime('%H:%M:%S')}  {tool_label(d.get('tool'))}")
            self.steps.setText("\n".join(self._lines[:6]))
            self._hide.stop()
            self.show()
            self._place()
        elif name == "live.shot" and self.isVisible():
            img = str(d.get("image") or "")
            if img.startswith(PRE):
                px = QPixmap()
                if px.loadFromData(base64.b64decode(img[len(PRE):])):
                    self._page = px.scaledToWidth(350, Qt.TransformationMode.SmoothTransformation)
                    self._y = -30.0  # a short look, then read down like live video
                    self._pan.start(33)
                    self.shot.show()
                    self._place()
        elif name in ("chat.done", "chat.error", "voice.done") and self.isVisible():
            self.what.setText("Done")
            self._hide.start(8000)
