"""Cards JARVIS draws beside his reply (the draw tool), the same as the Windows app's.

The engine renders each card (timeline, chart, table, flow ...) to a picture and sends it as
`visual.card`. They stack in the top-right corner, newest on top, and fade once they've had time
to be read (not while the mouse is on them); a kept card stays until its × is clicked.
"""

from __future__ import annotations

import base64
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication, QPixmap
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

PRE = "data:image/png;base64,"
MAX_CARDS = 4


def decode(img: Any) -> QPixmap | None:
    if not isinstance(img, str) or not img.startswith(PRE):
        return None
    px = QPixmap()
    try:
        ok = px.loadFromData(base64.b64decode(img[len(PRE):]))
    except ValueError:
        return None
    if not ok:
        return None
    px.setDevicePixelRatio(2)  # drawn at 2x: sharp on any screen
    return px


class Card(QWidget):
    """One card: its picture, the line he said with it and a × in its corner."""

    def __init__(self, px: QPixmap, say: str, title: str, on_close: Any) -> None:
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 4)
        lay.setSpacing(0)
        pic = QLabel()
        pic.setPixmap(px)
        pic.setToolTip(title)
        pic.setStyleSheet("background: transparent;")
        lay.addWidget(pic)
        if say.strip():
            line = QLabel(say.strip())
            line.setWordWrap(True)
            line.setMaximumWidth(max(200, int(px.width() / 2) - 24))
            line.setStyleSheet("background: rgba(16,5,9,235); color: #f4eef0; font-size: 12px; "
                               "border: 1px solid rgba(255,64,88,115); border-radius: 8px; "
                               "padding: 5px 10px; margin: 0 12px 4px 12px;")
            lay.addWidget(line)
        close = QPushButton("×", self)
        close.setFixedSize(22, 22)
        close.setFlat(True)
        close.setToolTip("Close")
        close.setStyleSheet("color: #b39aa0; border: none; font-size: 15px; "
                            "background: transparent;")
        close.move(int(px.width() / 2) - 38, 14)
        close.clicked.connect(lambda: on_close(self))


class CardsPopup(QWidget):
    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("JARVIS cards")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(0)
        self.cards: list[Card] = []

    def on_event(self, name: str, d: Any) -> None:
        if name != "visual.card" or not isinstance(d, dict):
            return
        px = decode(d.get("image"))
        if px is None:
            return
        secs = 0 if d.get("keep") else int(d.get("secs") or 8)
        self.add(px, str(d.get("say") or ""), str(d.get("title") or "card"), secs)

    def add(self, px: QPixmap, say: str, title: str, secs: int) -> Card:
        card = Card(px, say, title, self.remove)
        self.lay.insertWidget(0, card)
        self.cards.insert(0, card)
        while len(self.cards) > MAX_CARDS:
            self.remove(self.cards[-1])
        if secs > 0:  # gone when it's had time to be read (plus a little), never under the mouse
            timer = QTimer(card)

            def fade() -> None:
                if card.underMouse():
                    return
                timer.stop()
                self.remove(card)

            timer.timeout.connect(fade)
            timer.start((secs + 6) * 1000)
        self.show()
        self._place()
        return card

    def remove(self, card: Card) -> None:
        if card in self.cards:
            self.cards.remove(card)
        self.lay.removeWidget(card)
        card.deleteLater()
        if not self.cards:
            self.hide()
        else:
            self._place()

    def _place(self) -> None:
        self.adjustSize()
        scr = QGuiApplication.primaryScreen()
        if scr is not None:
            g = scr.availableGeometry()
            self.move(g.right() - self.width() - 12, g.top() + 12)
